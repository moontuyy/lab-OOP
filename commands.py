from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from facade import ShopFacade


class Command(ABC):
    @abstractmethod
    def execute(self, facade: ShopFacade) -> str:
        pass


@dataclass
class AddProductCommand(Command):
    kind: str
    name: str
    price_kopecks: int
    quantity: int
    weight_grams: int
    warehouse_key: str = "main"

    def execute(self, facade: ShopFacade) -> str:
        return facade.add_product(
            kind=self.kind,
            name=self.name,
            price_kopecks=self.price_kopecks,
            quantity=self.quantity,
            weight_grams=self.weight_grams,
            warehouse_key=self.warehouse_key,
        )


@dataclass
class SetPriceCommand(Command):
    product_id: str
    new_price_kopecks: int

    def execute(self, facade: ShopFacade) -> str:
        return facade.set_price(self.product_id, self.new_price_kopecks)


@dataclass
class ChangeStockCommand(Command):
    product_id: str
    delta: int

    def execute(self, facade: ShopFacade) -> str:
        return facade.change_stock(self.product_id, self.delta)


@dataclass
class TransferProductCommand(Command):
    source_key: str
    target_key: str
    product_id: str
    quantity: int

    def execute(self, facade: ShopFacade) -> str:
        return facade.transfer_product(
            self.source_key, self.target_key, self.product_id, self.quantity
        )


@dataclass
class RemoveProductCommand(Command):
    product_id: str
    warehouse_key: str = "main"

    def execute(self, facade: ShopFacade) -> str:
        return facade.remove_product(self.product_id, self.warehouse_key)


@dataclass
class CreateOrderCommand(Command):
    client_id: str
    items_spec: list[tuple[str, int]]
    region: str = "Москва"
    delivery_type: str | None = None
    promo_specs: list[tuple[str, str]] = field(default_factory=list)

    def execute(self, facade: ShopFacade) -> str:
        return facade.create_order(
            client_id=self.client_id,
            items_spec=self.items_spec,
            region=self.region,
            delivery_type=self.delivery_type,
            promo_specs=self.promo_specs,
        )


@dataclass
class ConfirmPaymentCommand(Command):
    order_id: str

    def execute(self, facade: ShopFacade) -> str:
        return facade.confirm_payment(self.order_id)


@dataclass
class ShipOrderCommand(Command):
    order_id: str

    def execute(self, facade: ShopFacade) -> str:
        return facade.ship_order(self.order_id)


@dataclass
class CancelOrderCommand(Command):
    order_id: str

    def execute(self, facade: ShopFacade) -> str:
        return facade.cancel_order(self.order_id)


@dataclass
class ShowInfoCommand(Command):
    target: str
    warehouse_key: str = "main"

    def execute(self, facade: ShopFacade) -> str:
        if self.target == "products":
            return facade.show_products(self.warehouse_key)
        if self.target == "orders":
            return facade.show_orders()
        if self.target == "statistics":
            return facade.show_statistics()
        if self.target == "help":
            return facade.show_help()
        raise ValueError(f"Неизвестный раздел просмотра: {self.target}")


@dataclass
class SetLoggerCommand(Command):
    logger_type: str
    filepath: str | None = None

    def execute(self, facade: ShopFacade) -> str:
        return facade.set_logger(self.logger_type, self.filepath)


@dataclass
class SetFormatCommand(Command):
    fmt_type: str

    def execute(self, facade: ShopFacade) -> str:
        return facade.set_format(self.fmt_type)


@dataclass
class SaveShopCommand(Command):
    filename: str

    def execute(self, facade: ShopFacade) -> str:
        return facade.save_shop(self.filename)


@dataclass
class LoadShopCommand(Command):
    filename: str

    def execute(self, facade: ShopFacade) -> str:
        return facade.load_shop(self.filename)
