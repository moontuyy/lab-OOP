from __future__ import annotations
import copy
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ProductData:
    id: str
    kind: str
    name: str
    category: str
    price_kopecks: int
    weight_grams: int
    manufacturer: str = "Generic"
    base_characteristics: dict[str, Any] = field(default_factory=dict)


@dataclass
class WarehouseStockData:
    warehouse_key: str
    warehouse_name: str
    warehouse_capacity: int
    product_id: str
    quantity: int


@dataclass
class OrderItemData:
    product_id: str
    product_name: str
    quantity: int
    price_at_order_kopecks: int
    weight_at_order_grams: int
    is_gift: bool = False


@dataclass
class OrderData:
    id: str
    customer: str
    region: str
    items: list[OrderItemData]
    status: str
    delivery_type: str | None
    applied_discounts: list[dict[str, Any]]
    created_at: str
    was_paid: bool = False
    paid_amount_kopecks: int | None = None
    earned_cashback_kopecks: int = 0


@dataclass
class DiscountData:
    type: str
    percent: int
    cashback_rate: int
    is_active: bool
    valid_until: str
    gift_product_id: str | None = None
    gift_quantity: int = 1


@dataclass
class ShopSettingsData:
    max_active_orders: int
    warehouse_load_limit: int
    default_delivery_type: str
    region: str
    vat_rate: float
    next_product_id: int = 1
    order_counter: int = 0
    gross_revenue_kopecks: int = 0
    refunds_kopecks: int = 0
    unique_clients: list[str] = field(default_factory=list)
    client_bonuses_kopecks: dict[str, int] = field(default_factory=dict)
    reserved_by_order: dict[str, dict[str, int]] = field(default_factory=dict)
    shipped_orders: list[str] = field(default_factory=list)


class ShopMemento:
    """Хранитель (Memento) полного состояния интернет-магазина."""

    def __init__(
        self,
        products_data: list[ProductData],
        warehouse_stock: list[WarehouseStockData],
        orders_data: list[OrderData],
        active_discounts: list[DiscountData],
        shop_settings: ShopSettingsData,
        version: int = 1,
        checksum: str = "",
    ) -> None:
        self._products_data = copy.deepcopy(products_data)
        self._warehouse_stock = copy.deepcopy(warehouse_stock)
        self._orders_data = copy.deepcopy(orders_data)
        self._active_discounts = copy.deepcopy(active_discounts)
        self._shop_settings = copy.deepcopy(shop_settings)
        self._version = version
        self._checksum = checksum

    @property
    def products_data(self) -> list[ProductData]:
        return copy.deepcopy(self._products_data)

    @property
    def warehouse_stock(self) -> list[WarehouseStockData]:
        return copy.deepcopy(self._warehouse_stock)

    @property
    def orders_data(self) -> list[OrderData]:
        return copy.deepcopy(self._orders_data)

    @property
    def active_discounts(self) -> list[DiscountData]:
        return copy.deepcopy(self._active_discounts)

    @property
    def shop_settings(self) -> ShopSettingsData:
        return copy.deepcopy(self._shop_settings)

    @property
    def version(self) -> int:
        return self._version

    @property
    def checksum(self) -> str:
        return self._checksum

    @checksum.setter
    def checksum(self, value: str) -> None:
        self._checksum = value

    def to_dict(self) -> dict[str, Any]:
        return {
            "products_data": [asdict(p) for p in self._products_data],
            "warehouse_stock": [asdict(w) for w in self._warehouse_stock],
            "orders_data": [asdict(o) for o in self._orders_data],
            "active_discounts": [asdict(d) for d in self._active_discounts],
            "shop_settings": asdict(self._shop_settings),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], version: int, checksum: str) -> ShopMemento:
        if not isinstance(data, dict):
            raise ValueError("Корневой элемент снимка должен быть словарём")

        required_keys = {
            "products_data",
            "warehouse_stock",
            "orders_data",
            "active_discounts",
            "shop_settings",
        }
        if not required_keys.issubset(data.keys()):
            missing = required_keys - set(data.keys())
            raise ValueError(f"Отсутствуют обязательные секции снимка: {missing}")

        try:
            products = [ProductData(**p) for p in data["products_data"]]
            stock = [WarehouseStockData(**w) for w in data["warehouse_stock"]]

            orders: list[OrderData] = []
            for raw_order in data["orders_data"]:
                items = [OrderItemData(**item) for item in raw_order["items"]]
                order_copy = dict(raw_order)
                order_copy["items"] = items
                orders.append(OrderData(**order_copy))

            discounts = [DiscountData(**d) for d in data["active_discounts"]]
            settings = ShopSettingsData(**data["shop_settings"])

            for p in products:
                if not isinstance(p.price_kopecks, int) or not isinstance(p.weight_grams, int):
                    raise ValueError(f"Некорректные числовые поля товара {p.id}")
            for w in stock:
                if not isinstance(w.quantity, int) or w.quantity < 0:
                    raise ValueError(f"Некорректный остаток товара {w.product_id}")

            return cls(
                products_data=products,
                warehouse_stock=stock,
                orders_data=orders,
                active_discounts=discounts,
                shop_settings=settings,
                version=version,
                checksum=checksum,
            )
        except (TypeError, KeyError) as exc:
            raise ValueError(f"Ошибка структуры или типов данных при чтении снимка: {exc}") from exc
