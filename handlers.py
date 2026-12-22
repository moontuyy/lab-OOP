from __future__ import annotations
from abc import ABC, abstractmethod
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import shlex
from commands import (
    AddProductCommand,
    CancelOrderCommand,
    ChangeStockCommand,
    Command,
    ConfirmPaymentCommand,
    CreateOrderCommand,
    LoadShopCommand,
    RemoveProductCommand,
    SaveShopCommand,
    SetFormatCommand,
    SetLoggerCommand,
    SetPriceCommand,
    ShipOrderCommand,
    ShowInfoCommand,
    TransferProductCommand,
)


def parse_rubles_to_kopecks(raw: str) -> int:
    try:
        dec = Decimal(raw.replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"Некорректная денежная сумма: '{raw}'") from exc
    if dec < 0:
        raise ValueError("Денежная сумма не может быть отрицательной")
    return int((dec * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def parse_int(raw: str, field_name: str) -> int:
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"Параметр '{field_name}' должен быть целым числом, получено: '{raw}'") from exc


class CommandHandler(ABC):
    def __init__(self) -> None:
        self._next: CommandHandler | None = None

    def set_next(self, handler: CommandHandler) -> CommandHandler:
        self._next = handler
        return handler

    def handle(self, tokens: list[str]) -> Command:
        command = self._try_parse(tokens)
        if command is not None:
            return command
        if self._next is not None:
            return self._next.handle(tokens)
        raise ValueError(
            f"Неизвестная команда: '{' '.join(tokens)}'. Введите 'help' для списка команд."
        )

    @abstractmethod
    def _try_parse(self, tokens: list[str]) -> Command | None:
        pass


class ProductCommandHandler(CommandHandler):
    def _try_parse(self, tokens: list[str]) -> Command | None:
        if len(tokens) < 2:
            return None
        prefix = (tokens[0].lower(), tokens[1].lower())

        if prefix == ("add", "product"):
            if len(tokens) not in {7, 8}:
                raise ValueError(
                    "Неверные аргументы 'add product'. Формат: "
                    "add product <type> \"<name>\" <price_rub> <qty> <weight_g> [warehouse]"
                )
            return AddProductCommand(
                kind=tokens[2],
                name=tokens[3],
                price_kopecks=parse_rubles_to_kopecks(tokens[4]),
                quantity=parse_int(tokens[5], "qty"),
                weight_grams=parse_int(tokens[6], "weight_g"),
                warehouse_key=tokens[7] if len(tokens) == 8 else "main",
            )

        if prefix == ("set", "price"):
            if len(tokens) != 4:
                raise ValueError("Неверные аргументы 'set price'. Формат: set price <productId> <price_rub>")
            return SetPriceCommand(tokens[2], parse_rubles_to_kopecks(tokens[3]))

        if prefix == ("change", "stock"):
            if len(tokens) != 4:
                raise ValueError("Неверные аргументы 'change stock'. Формат: change stock <productId> <delta>")
            return ChangeStockCommand(tokens[2], parse_int(tokens[3], "delta"))

        if prefix == ("transfer", "product"):
            if len(tokens) != 6:
                raise ValueError(
                    "Неверные аргументы 'transfer product'. Формат: "
                    "transfer product <from_wh> <to_wh> <productId> <qty>"
                )
            return TransferProductCommand(
                tokens[2], tokens[3], tokens[4], parse_int(tokens[5], "qty")
            )

        if prefix == ("remove", "product"):
            if len(tokens) not in {3, 4}:
                raise ValueError(
                    "Неверные аргументы 'remove product'. Формат: remove product <productId> [warehouse]"
                )
            return RemoveProductCommand(tokens[2], tokens[3] if len(tokens) == 4 else "main")

        return None


class OrderCommandHandler(CommandHandler):
    def _try_parse(self, tokens: list[str]) -> Command | None:
        if len(tokens) < 2:
            return None
        prefix = (tokens[0].lower(), tokens[1].lower())

        if prefix == ("create", "order"):
            if len(tokens) < 4:
                raise ValueError(
                    "Неверные аргументы 'create order'. Формат: "
                    "create order \"<clientId>\" <productId>:<qty> [region:<Город>] [delivery:<type>] [promo:...]"
                )
            client_id = tokens[2]
            raw_items = tokens[3].split(",")
            items_spec: list[tuple[str, int]] = []
            for pair in raw_items:
                if ":" not in pair:
                    raise ValueError(f"Неверный формат позиции '{pair}'. Ожидается <productId>:<qty>")
                prod_id, raw_qty = pair.split(":", 1)
                if not prod_id:
                    raise ValueError("ID товара в позиции заказа не может быть пустым")
                items_spec.append((prod_id, parse_int(raw_qty, "qty")))

            region = "Москва"
            delivery_type: str | None = None
            promo_specs: list[tuple[str, str]] = []

            for opt in tokens[4:]:
                if opt.startswith("region:"):
                    region = opt.split(":", 1)[1]
                elif opt.startswith("delivery:"):
                    delivery_type = opt.split(":", 1)[1]
                elif opt.startswith("promo:"):
                    promo_body = opt.split(":", 1)[1]
                    if ":" in promo_body:
                        p_kind, p_arg = promo_body.split(":", 1)
                        promo_specs.append((p_kind, p_arg))
                    else:
                        promo_specs.append((promo_body, ""))
                else:
                    if delivery_type is None and ":" not in opt:
                        delivery_type = opt
                    else:
                        raise ValueError(f"Неизвестный параметр команды 'create order': '{opt}'")

            return CreateOrderCommand(
                client_id=client_id,
                items_spec=items_spec,
                region=region,
                delivery_type=delivery_type,
                promo_specs=promo_specs,
            )

        if prefix == ("confirm", "payment"):
            if len(tokens) != 3:
                raise ValueError("Неверные аргументы 'confirm payment'. Формат: confirm payment <orderId>")
            return ConfirmPaymentCommand(tokens[2])

        if prefix == ("ship", "order"):
            if len(tokens) != 3:
                raise ValueError("Неверные аргументы 'ship order'. Формат: ship order <orderId>")
            return ShipOrderCommand(tokens[2])

        if prefix == ("cancel", "order"):
            if len(tokens) != 3:
                raise ValueError("Неверные аргументы 'cancel order'. Формат: cancel order <orderId>")
            return CancelOrderCommand(tokens[2])

        return None


class InfoCommandHandler(CommandHandler):
    def _try_parse(self, tokens: list[str]) -> Command | None:
        first = tokens[0].lower()

        if first == "help":
            if len(tokens) != 1:
                raise ValueError("Команда 'help' не принимает аргументов")
            return ShowInfoCommand("help")

        if first == "show":
            if len(tokens) < 2:
                raise ValueError(
                    "Неверные аргументы 'show'. Используйте: show products | show orders | show statistics"
                )
            subject = tokens[1].lower()
            if subject == "products":
                if len(tokens) not in {2, 3}:
                    raise ValueError("Формат: show products [warehouse]")
                return ShowInfoCommand("products", tokens[2] if len(tokens) == 3 else "main")
            if subject == "orders":
                if len(tokens) != 2:
                    raise ValueError("Команда 'show orders' не принимает аргументов")
                return ShowInfoCommand("orders")
            if subject == "statistics":
                if len(tokens) != 2:
                    raise ValueError("Команда 'show statistics' не принимает аргументов")
                return ShowInfoCommand("statistics")

        return None


class LoggingCommandHandler(CommandHandler):
    """Обработчик команд управления логгером и форматом вывода."""

    def _try_parse(self, tokens: list[str]) -> Command | None:
        first = tokens[0].lower()

        if first == "set_logger":
            if len(tokens) == 2:
                return SetLoggerCommand(tokens[1])
            if len(tokens) == 3:
                return SetLoggerCommand(tokens[1], tokens[2])
            raise ValueError("Формат: set_logger <console|null> или set_logger file <filepath>")

        if first == "set_format":
            if len(tokens) != 2:
                raise ValueError("Формат: set_format <text|json|csv>")
            return SetFormatCommand(tokens[1])

        if len(tokens) >= 2:
            prefix = (first, tokens[1].lower())
            if prefix == ("set", "logger"):
                if len(tokens) == 3:
                    return SetLoggerCommand(tokens[2])
                if len(tokens) == 4:
                    return SetLoggerCommand(tokens[2], tokens[3])
                raise ValueError("Формат: set logger <console|null> или set logger file <filepath>")
            if prefix == ("set", "format"):
                if len(tokens) != 3:
                    raise ValueError("Формат: set format <text|json|csv>")
                return SetFormatCommand(tokens[2])

        return None


class SaveShopHandler(CommandHandler):
    def _try_parse(self, tokens: list[str]) -> Command | None:
        if tokens[0].lower() != "save":
            return None
        if len(tokens) != 2:
            raise ValueError("Неверные аргументы 'save'. Формат: save <filename>")
        return SaveShopCommand(tokens[1])


class LoadShopHandler(CommandHandler):
    def _try_parse(self, tokens: list[str]) -> Command | None:
        if tokens[0].lower() != "load":
            return None
        if len(tokens) != 2:
            raise ValueError("Неверные аргументы 'load'. Формат: load <filename>")
        return LoadShopCommand(tokens[1])


def build_command_chain() -> CommandHandler:
    product_handler = ProductCommandHandler()
    order_handler = OrderCommandHandler()
    info_handler = InfoCommandHandler()
    logging_handler = LoggingCommandHandler()
    save_handler = SaveShopHandler()
    load_handler = LoadShopHandler()

    (
        product_handler
        .set_next(order_handler)
        .set_next(info_handler)
        .set_next(logging_handler)
        .set_next(save_handler)
        .set_next(load_handler)
    )
    return product_handler


def parse_and_execute(raw_line: str, chain: CommandHandler, facade) -> str:
    stripped = raw_line.strip()
    if not stripped:
        return ""
    tokens = shlex.split(stripped)
    command = chain.handle(tokens)
    return command.execute(facade)
