from __future__ import annotations
from mediator import ShopMediator


class ShopFacade:
    """
    Фасад: единый прикладной интерфейс управления магазином и складом.
    Делегирует выполнение операций посреднику и существующим подсистемам.
    """

    def __init__(self, mediator: ShopMediator) -> None:
        self._mediator = mediator

    # --- Операции с товарами и складами ---

    def add_product(
        self,
        kind: str,
        name: str,
        price_kopecks: int,
        quantity: int,
        weight_grams: int,
        warehouse_key: str = "main",
    ) -> str:
        product = self._mediator.create_and_add_product(
            kind=kind,
            name=name,
            price_kopecks=price_kopecks,
            quantity=quantity,
            weight_grams=weight_grams,
            warehouse_key=warehouse_key,
        )
        return f"Товар добавлен на склад '{warehouse_key}': {product}"

    def set_price(self, product_id: str, new_price_kopecks: int) -> str:
        product = self._mediator.update_product_price(product_id, new_price_kopecks)
        return f"Цена товара {product.id} ({product.name}) обновлена: {product.price}"

    def change_stock(self, product_id: str, delta: int) -> str:
        product = self._mediator.update_product_stock(product_id, delta)
        avail = self._mediator.get_available_quantity(product.id)
        return (
            f"Остаток товара {product.id} ({product.name}) изменён: "
            f"физический = {product.quantity}, доступно для заказа = {avail} шт."
        )

    def transfer_product(
        self, source_key: str, target_key: str, product_id: str, quantity: int
    ) -> str:
        self._mediator.transfer_product(source_key, target_key, product_id, quantity)
        return f"Перенесено {quantity} шт. товара {product_id} со склада '{source_key}' на '{target_key}'"

    def remove_product(self, product_id: str, warehouse_key: str = "main") -> str:
        removed = self._mediator.remove_product(product_id, warehouse_key)
        return f"Товар {removed.id} ({removed.name}) удалён со склада '{warehouse_key}'"

    def show_products(self, warehouse_key: str = "main") -> str:
        wh = self._mediator.get_warehouse(warehouse_key)
        lines = [f"=== Склад '{wh.name}' [{warehouse_key}] ({len(wh)}/{wh.capacity}) ==="]
        if len(wh) == 0:
            lines.append("  [Склад пуст]")
            return "\n".join(lines)

        for product in wh:
            if warehouse_key == "main":
                avail = self._mediator.get_available_quantity(product.id, "main")
                lines.append(f"  {product} | Доступно к заказу: {avail} шт.")
            else:
                lines.append(f"  {product}")
        return "\n".join(lines)

    # --- Операции с заказами и статистикой ---

    def create_order(
        self,
        client_id: str,
        items_spec: list[tuple[str, int]],
        region: str = "Москва",
        delivery_type: str | None = None,
        promo_specs: list[tuple[str, str]] | None = None,
    ) -> str:
        order = self._mediator.create_order(
            client_id=client_id,
            items_spec=items_spec,
            region=region,
            delivery_type=delivery_type,
            promo_specs=promo_specs,
        )
        return f"Заказ успешно создан (ожидает оплаты):\n{order}"

    def confirm_payment(self, order_id: str) -> str:
        order, changed = self._mediator.pay_order(order_id)
        if not changed:
            return f"Заказ {order.order_id} уже был оплачен ранее (сумма: {order.calculate_total()})."
        return f"Оплата заказа {order.order_id} подтверждена. Оплачено: {order.calculate_total()}"

    def ship_order(self, order_id: str) -> str:
        order = self._mediator.ship_order(order_id)
        return f"Заказ {order.order_id} отправлен. Остатки списаны со склада."

    def cancel_order(self, order_id: str) -> str:
        order, changed = self._mediator.cancel_order(order_id)
        if not changed:
            return f"Заказ {order.order_id} уже был отменён ранее."
        return f"Заказ {order.order_id} отменён. Резерв товаров возвращён в доступный остаток."

    def show_orders(self) -> str:
        orders = list(self._mediator.order_manager._orders.values())
        if not orders:
            return "=== Список заказов пуст ==="
        lines = ["=== Заказы магазина ==="]
        for order in orders:
            lines.append(str(order))
        return "\n".join(lines)

    def show_statistics(self) -> str:
        mgr = self._mediator.order_manager
        return (
            "=== Статистика магазина ===\n"
            f"  Уникальных клиентов: {mgr.unique_clients_count}\n"
            f"  Всего заказов:       {len(mgr._orders)}\n"
            f"  Валовый оборот:      {mgr.gross_revenue}\n"
            f"  Возвраты:            {mgr.total_refunds}\n"
            f"  Чистая выручка:      {mgr.net_revenue}"
        )

    def show_help(self) -> str:
        return (
            "=== Доступные команды ===\n"
            "  add product <type> \"<name>\" <price_rub> <qty> <weight_g> [warehouse]\n"
            "      Типы: smartphone, laptop, tshirt, jacket, milk, bread\n"
            "  set price <productId> <new_price_rub>\n"
            "  change stock <productId> <delta>\n"
            "  transfer product <from_wh> <to_wh> <productId> <qty>\n"
            "  remove product <productId> [warehouse]\n"
            "  show products [warehouse]\n"
            "  create order \"<clientId>\" <productId>:<qty>[,<productId>:<qty>...] "
            "[region:<Город>] [delivery:courier|pickup|post] [promo:discount:<%>|cashback:<%>|freedelivery|gift:<id>]\n"
            "  confirm payment <orderId>\n"
            "  ship order <orderId>\n"
            "  cancel order <orderId>\n"
            "  show orders\n"
            "  show statistics\n"
            "  help"
        )
