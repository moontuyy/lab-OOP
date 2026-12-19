from __future__ import annotations
from attributes import Price
from delivery import (
    CourierDelivery,
    DeliveryProxy,
    DeliveryStrategy,
    PickupDelivery,
    PostDelivery,
)
from factories import (
    BreadFactory,
    JacketFactory,
    LaptopFactory,
    MilkFactory,
    ProductFactory,
    SmartphoneFactory,
    TShirtFactory,
)
from logger import ILogger, LogEvent, NullLogger
from observer import CustomerNotificationObserver
from orders import Order, OrderManager, OrderStatus
from products import Product
from promotions import (
    CashbackPromotion,
    DiscountStrategy,
    FreeDeliveryPromotion,
    GiftPromotion,
    PercentageDiscount,
)
from warehouse import Warehouse


class ShopMediator:
    def __init__(
        self,
        main_warehouse: Warehouse,
        secondary_warehouse: Warehouse | None = None,
        order_manager: OrderManager | None = None,
        notifier: CustomerNotificationObserver | None = None,
        logger: ILogger | None = None,
    ) -> None:
        self.warehouses: dict[str, Warehouse] = {"main": main_warehouse}
        if secondary_warehouse is not None:
            self.warehouses["reserve"] = secondary_warehouse

        self.order_manager = order_manager or OrderManager()
        self.notifier = notifier or CustomerNotificationObserver()
        self.logger: ILogger = logger or NullLogger()

        self._factories: dict[str, ProductFactory] = {
            "smartphone": SmartphoneFactory(),
            "laptop": LaptopFactory(),
            "tshirt": TShirtFactory(),
            "jacket": JacketFactory(),
            "milk": MilkFactory(),
            "bread": BreadFactory(),
        }

        self._delivery_strategies: dict[str, DeliveryStrategy] = {
            "courier": CourierDelivery(),
            "pickup": PickupDelivery(),
            "post": PostDelivery(),
        }

        self.delivery_proxy = DeliveryProxy(CourierDelivery())
        self._reserved_by_order: dict[str, dict[str, int]] = {}
        self._shipped_orders: set[str] = set()

    @property
    def main_warehouse(self) -> Warehouse:
        return self.warehouses["main"]

    def get_warehouse(self, key: str = "main") -> Warehouse:
        if key not in self.warehouses:
            raise KeyError(f"Склад '{key}' не найден. Доступные: {', '.join(self.warehouses)}")
        return self.warehouses[key]

    # --- Управление товарами и складом ---

    def create_and_add_product(
        self,
        kind: str,
        name: str,
        price_kopecks: int,
        quantity: int,
        weight_grams: int,
        warehouse_key: str = "main",
    ) -> Product:
        factory = self._factories.get(kind.lower())
        if factory is None:
            available = ", ".join(self._factories.keys())
            raise ValueError(f"Неизвестный тип товара '{kind}'. Доступные: {available}")

        wh = self.get_warehouse(warehouse_key)
        product = factory.create_product(name, price_kopecks, quantity, weight_grams)
        wh.add_product(product)

        self.logger.log(
            LogEvent(
                "INFO",
                "WAREHOUSE",
                f"Product {product.name} ({product.id}) added to {wh.name}, stock={product.quantity.value}",
            )
        )
        return product

    def update_product_price(self, product_id: str, new_price_kopecks: int) -> Product:
        product = self._find_product_required(product_id)
        old_price = product.price
        product.price = Price(new_price_kopecks)

        self.logger.log(
            LogEvent(
                "INFO",
                "PRICE",
                f"{product.name} ({product.id}): {old_price} -> {product.price}",
            )
        )
        return product

    def update_product_stock(self, product_id: str, delta: int) -> Product:
        product = self._find_product_required(product_id)
        if delta < 0:
            active_reserved = self._get_total_reserved_for_product(product_id)
            if product.quantity.value + delta < active_reserved:
                raise ValueError(
                    f"Нельзя уменьшить остаток товара {product_id} на {abs(delta)}: "
                    f"в активных заказах зарезервировано {active_reserved} шт."
                )
        product.quantity.change(delta)

        self.logger.log(
            LogEvent(
                "INFO",
                "WAREHOUSE",
                f"Stock updated for {product.name} ({product.id}): delta={delta}, stock={product.quantity.value}",
            )
        )
        return product

    def transfer_product(
        self, source_key: str, target_key: str, product_id: str, quantity: int
    ) -> None:
        if source_key == target_key:
            raise ValueError("Исходный и целевой склады совпадают")
        source_wh = self.get_warehouse(source_key)
        target_wh = self.get_warehouse(target_key)

        if source_key == "main":
            reserved = self._get_total_reserved_for_product(product_id)
            product = self._find_product_required(product_id, "main")
            if product.quantity.value - quantity < reserved:
                raise ValueError(
                    f"Нельзя перенести {quantity} шт. товара {product_id}: "
                    f"{reserved} шт. зарезервировано в активных заказах"
                )

        source_wh.transfer_product(target_wh, product_id, quantity)
        self.logger.log(
            LogEvent(
                "INFO",
                "WAREHOUSE",
                f"Transferred {quantity} units of {product_id} from '{source_key}' to '{target_key}'",
            )
        )

    def remove_product(self, product_id: str, warehouse_key: str = "main") -> Product:
        if warehouse_key == "main" and self._get_total_reserved_for_product(product_id) > 0:
            raise ValueError(
                f"Нельзя удалить товар {product_id}: он присутствует в активных заказах"
            )
        wh = self.get_warehouse(warehouse_key)
        removed = wh.remove_product(product_id)

        self.logger.log(
            LogEvent(
                "INFO",
                "WAREHOUSE",
                f"Product {removed.name} ({removed.id}) removed from '{warehouse_key}'",
            )
        )
        return removed

    # --- Координация заказов ---

    def create_order(
        self,
        client_id: str,
        items_spec: list[tuple[str, int]],
        region: str = "Москва",
        delivery_type: str | None = None,
        promo_specs: list[tuple[str, str]] | None = None,
    ) -> Order:
        if not items_spec:
            raise ValueError("Нельзя создать пустой заказ")

        aggregated_qty: dict[str, int] = {}
        for product_id, qty in items_spec:
            if qty <= 0:
                raise ValueError(f"Количество для товара {product_id} должно быть > 0")
            aggregated_qty[product_id] = aggregated_qty.get(product_id, 0) + qty

        resolved_products: dict[str, Product] = {}
        for product_id, total_qty in aggregated_qty.items():
            product = self._find_product_required(product_id, "main")
            available = self.get_available_quantity(product_id)
            if available < total_qty:
                raise ValueError(
                    f"Недостаточно доступного остатка для '{product.name}' ({product_id}): "
                    f"доступно {available} шт., запрошено {total_qty} шт."
                )
            resolved_products[product_id] = product

        order = self.order_manager.create_order(client_id=client_id, region=region)
        order.attach(self.notifier)

        try:
            for product_id, qty in items_spec:
                order.add_item(resolved_products[product_id], qty)

            for promo_kind, promo_arg in promo_specs or []:
                discount = self._build_promotion(promo_kind, promo_arg)
                order.apply_discount(discount)

            if delivery_type is not None:
                self._assign_delivery(order, delivery_type)

            self._reserved_by_order[order.order_id] = dict(aggregated_qty)
            self.logger.log(
                LogEvent(
                    "INFO",
                    "ORDER",
                    f"Order #{order.order_id} created, status {order.status.value.upper()}",
                )
            )
            return order
        except Exception:
            self.order_manager._orders.pop(order.order_id, None)
            self.order_manager._order_counter -= 1
            raise

    def pay_order(self, order_id: str) -> tuple[Order, bool]:
        order = self._find_order_required(order_id)
        if order.status == OrderStatus.PAID:
            return order, False
        order.pay()
        self.logger.log(
            LogEvent("INFO", "ORDER", f"Order #{order.order_id} status changed to PAID")
        )
        return order, True

    def ship_order(self, order_id: str) -> Order:
        order = self._find_order_required(order_id)
        if order.status != OrderStatus.PAID:
            raise ValueError(
                f"Order #{order_id} cannot be shipped: payment not confirmed (status: '{order.status.value}')"
            )

        if order._delivery is not None:
            order._delivery.get_cost(order)

        reserved = self._reserved_by_order.get(order_id, {})
        for product_id, qty in reserved.items():
            product = self._find_product_required(product_id, "main")
            if product.quantity.value < qty:
                raise ValueError(f"Критическая нехватка физического остатка для {product_id}")

        for product_id, qty in reserved.items():
            product = self._find_product_required(product_id, "main")
            product.quantity.change(-qty)

        self._reserved_by_order.pop(order_id, None)
        self._shipped_orders.add(order_id)
        order.ship()

        self.logger.log(
            LogEvent("INFO", "ORDER", f"Order #{order.order_id} shipped")
        )
        return order

    def cancel_order(self, order_id: str) -> tuple[Order, bool]:
        order = self._find_order_required(order_id)
        if order.status == OrderStatus.CANCELLED:
            return order, False
        if order.status in {OrderStatus.SHIPPED, OrderStatus.DELIVERED}:
            raise ValueError(
                f"Нельзя отменить заказ {order_id}: он уже передан в доставку ('{order.status.value}')"
            )

        order.cancel()
        self._reserved_by_order.pop(order_id, None)
        self.logger.log(
            LogEvent("INFO", "ORDER", f"Order #{order.order_id} cancelled by user")
        )
        return order, True

    # --- Вспомогательные методы ---

    def get_available_quantity(self, product_id: str, warehouse_key: str = "main") -> int:
        product = self._find_product_required(product_id, warehouse_key)
        reserved = self._get_total_reserved_for_product(product_id) if warehouse_key == "main" else 0
        return max(0, product.quantity.value - reserved)

    def _get_total_reserved_for_product(self, product_id: str) -> int:
        return sum(items.get(product_id, 0) for items in self._reserved_by_order.values())

    def _find_product_required(self, product_id: str, warehouse_key: str = "main") -> Product:
        wh = self.get_warehouse(warehouse_key)
        product = wh.find_by_id(product_id)
        if product is None:
            raise KeyError(f"Товар '{product_id}' не найден на складе '{wh.name}'")
        return product

    def _find_order_required(self, order_id: str) -> Order:
        order = self.order_manager.find_by_id(order_id)
        if order is None:
            raise KeyError(f"Заказ '{order_id}' не найден")
        return order

    def _assign_delivery(self, order: Order, delivery_type: str) -> None:
        strategy = self._delivery_strategies.get(delivery_type.lower())
        if strategy is None:
            available = ", ".join(self._delivery_strategies.keys())
            raise ValueError(f"Неизвестный способ доставки '{delivery_type}'. Доступные: {available}")
        self.delivery_proxy.set_strategy(strategy)
        order << self.delivery_proxy

    def _build_promotion(self, kind: str, arg: str) -> DiscountStrategy:
        k = kind.lower()
        if k == "discount":
            return PercentageDiscount(int(arg))
        if k == "cashback":
            return CashbackPromotion(int(arg))
        if k == "freedelivery":
            return FreeDeliveryPromotion()
        if k == "gift":
            gift_product = self._find_product_required(arg, "main")
            return GiftPromotion(gift_product, quantity=1)
        raise ValueError(
            f"Неизвестная акция '{kind}'. Доступные: discount:<%>, cashback:<%>, freedelivery, gift:<productId>"
        )
