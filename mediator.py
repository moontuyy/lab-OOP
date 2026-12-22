from __future__ import annotations
from datetime import datetime
from typing import Callable
from attributes import Price, Quantity, Weight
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
from memento import (
    DiscountData,
    OrderData,
    OrderItemData,
    ProductData,
    ShopMemento,
    ShopSettingsData,
    WarehouseStockData,
)
from observer import CustomerNotificationObserver
from orders import Order, OrderItem, OrderManager, OrderStatus
from products import Bread, Jacket, Laptop, Milk, Product, Smartphone, TShirt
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
        self._state_observers: list[Callable[[], None]] = []

    @property
    def main_warehouse(self) -> Warehouse:
        return self.warehouses["main"]

    def get_warehouse(self, key: str = "main") -> Warehouse:
        if key not in self.warehouses:
            raise KeyError(f"Склад '{key}' не найден. Доступные: {', '.join(self.warehouses)}")
        return self.warehouses[key]

    # --- Подписчики на восстановление состояния ---

    def subscribe_state(self, callback: Callable[[], None]) -> None:
        if callback not in self._state_observers:
            self._state_observers.append(callback)

    def notify_observers(self) -> None:
        for callback in self._state_observers:
            callback()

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

    # --- Паттерн «Снимок» (Memento) ---

    @staticmethod
    def _detect_product_kind(product: Product) -> str:
        mapping = {
            Smartphone: "smartphone",
            Laptop: "laptop",
            TShirt: "tshirt",
            Jacket: "jacket",
            Milk: "milk",
            Bread: "bread",
        }
        return mapping.get(type(product), "smartphone")

    @staticmethod
    def _detect_delivery_key(delivery: DeliveryStrategy | None) -> str | None:
        if delivery is None:
            return None
        name_map = {"Курьер": "courier", "Самовывоз": "pickup", "Почта": "post"}
        return name_map.get(delivery.name)

    @staticmethod
    def _serialize_discount(discount: DiscountStrategy) -> dict[str, object]:
        if isinstance(discount, PercentageDiscount):
            return {"type": "discount", "percent": discount._percent}
        if isinstance(discount, CashbackPromotion):
            return {"type": "cashback", "percent": discount._percent}
        if isinstance(discount, FreeDeliveryPromotion):
            return {"type": "freedelivery"}
        if isinstance(discount, GiftPromotion):
            return {
                "type": "gift",
                "gift_product_id": discount._gift_product.id,
                "gift_quantity": discount._quantity,
                "snapshot_weight": discount._snapshot_unit_weight_grams,
            }
        raise ValueError(f"Неподдерживаемый тип акции для сериализации: {type(discount)}")

    def create_memento(self) -> ShopMemento:
        products_map: dict[str, ProductData] = {}
        warehouse_stock: list[WarehouseStockData] = []

        for wh_key, wh in self.warehouses.items():
            for product in wh:
                if product.id not in products_map:
                    products_map[product.id] = ProductData(
                        id=product.id,
                        kind=self._detect_product_kind(product),
                        name=product.name,
                        category=product.category,
                        price_kopecks=product.price.kopecks,
                        weight_grams=product.weight.grams,
                    )
                warehouse_stock.append(
                    WarehouseStockData(
                        warehouse_key=wh_key,
                        warehouse_name=wh.name,
                        warehouse_capacity=wh.capacity,
                        product_id=product.id,
                        quantity=product.quantity.value,
                    )
                )

        orders_data: list[OrderData] = []
        active_discounts: list[DiscountData] = []

        for order in self.order_manager._orders.values():
            items_dto = [
                OrderItemData(
                    product_id=item.product_id,
                    product_name=item.product_name,
                    quantity=item.quantity.value,
                    price_at_order_kopecks=item.unit_price.kopecks,
                    weight_at_order_grams=item.unit_weight.grams,
                    is_gift=item.is_gift,
                )
                for item in order._items
            ]
            discounts_raw = [self._serialize_discount(d) for d in order._discounts]
            for d_raw in discounts_raw:
                active_discounts.append(
                    DiscountData(
                        type=str(d_raw["type"]),
                        percent=int(d_raw.get("percent", 0)) if d_raw["type"] == "discount" else 0,
                        cashback_rate=int(d_raw.get("percent", 0)) if d_raw["type"] == "cashback" else 0,
                        is_active=(order.status in OrderManager.ACTIVE_STATUSES),
                        valid_until="2099-12-31",
                        gift_product_id=str(d_raw["gift_product_id"]) if "gift_product_id" in d_raw else None,
                        gift_quantity=int(d_raw.get("gift_quantity", 1)),
                    )
                )

            orders_data.append(
                OrderData(
                    id=order.order_id,
                    customer=order.client_id,
                    region=order.region,
                    items=items_dto,
                    status=order.status.value,
                    delivery_type=self._detect_delivery_key(order._delivery),
                    applied_discounts=discounts_raw,
                    created_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    was_paid=order.was_paid,
                    paid_amount_kopecks=order.paid_amount.kopecks if order.paid_amount else None,
                    earned_cashback_kopecks=order.earned_cashback.kopecks,
                )
            )

        settings = ShopSettingsData(
            max_active_orders=self.order_manager._max_active_per_client,
            warehouse_load_limit=self.main_warehouse.capacity,
            default_delivery_type="courier",
            region="Москва",
            vat_rate=20.0,
            next_product_id=ProductFactory.next_id,
            order_counter=self.order_manager._order_counter,
            gross_revenue_kopecks=self.order_manager._gross_revenue_kopecks,
            refunds_kopecks=self.order_manager._refunds_kopecks,
            unique_clients=sorted(self.order_manager._unique_clients),
            client_bonuses_kopecks=dict(self.order_manager._client_bonuses_kopecks),
            reserved_by_order={k: dict(v) for k, v in self._reserved_by_order.items()},
            shipped_orders=sorted(self._shipped_orders),
        )

        return ShopMemento(
            products_data=list(products_map.values()),
            warehouse_stock=warehouse_stock,
            orders_data=orders_data,
            active_discounts=active_discounts,
            shop_settings=settings,
        )

    def restore(self, memento: ShopMemento) -> None:
        products_catalog: dict[str, ProductData] = {
            p.id: p for p in memento.products_data
        }
        new_warehouses: dict[str, Warehouse] = {}
        for key, existing_wh in self.warehouses.items():
            new_warehouses[key] = Warehouse(existing_wh.name, existing_wh.capacity)

        for stock_entry in memento.warehouse_stock:
            if stock_entry.warehouse_key not in new_warehouses:
                new_warehouses[stock_entry.warehouse_key] = Warehouse(
                    stock_entry.warehouse_name, stock_entry.warehouse_capacity
                )
            p_dto = products_catalog.get(stock_entry.product_id)
            if p_dto is None:
                raise ValueError(f"В снимке отсутствует описание товара '{stock_entry.product_id}'")

            factory = self._factories.get(p_dto.kind.lower())
            if factory is None:
                raise ValueError(f"Неизвестный тип товара '{p_dto.kind}' в снимке")

            product = factory.create_product(
                name=p_dto.name,
                price_kopecks=p_dto.price_kopecks,
                quantity=stock_entry.quantity,
                weight_grams=p_dto.weight_grams,
            )
            product.id = p_dto.id
            product.category = p_dto.category
            new_warehouses[stock_entry.warehouse_key].add_product(product)

        settings = memento.shop_settings
        new_order_manager = OrderManager(max_active_per_client=settings.max_active_orders)
        new_order_manager._order_counter = settings.order_counter
        new_order_manager._gross_revenue_kopecks = settings.gross_revenue_kopecks
        new_order_manager._refunds_kopecks = settings.refunds_kopecks
        new_order_manager._unique_clients = set(settings.unique_clients)
        new_order_manager._client_bonuses_kopecks = dict(settings.client_bonuses_kopecks)

        for o_dto in memento.orders_data:
            order = Order(order_id=o_dto.id, client_id=o_dto.customer, region=o_dto.region)
            order.attach(new_order_manager)
            order.attach(self.notifier)

            for item_dto in o_dto.items:
                dummy_product = Product(
                    product_id=item_dto.product_id,
                    name=item_dto.product_name,
                    price=Price(item_dto.price_at_order_kopecks),
                    quantity=Quantity(item_dto.quantity),
                    weight=Weight(item_dto.weight_at_order_grams),
                )
                order._items.append(
                    OrderItem(
                        product=dummy_product,
                        quantity=item_dto.quantity,
                        unit_price=Price(item_dto.price_at_order_kopecks),
                        unit_weight=Weight(item_dto.weight_at_order_grams),
                        is_gift=item_dto.is_gift,
                    )
                )

            for d_raw in o_dto.applied_discounts:
                d_type = d_raw["type"]
                if d_type == "discount":
                    order._discounts.append(PercentageDiscount(int(d_raw["percent"])))
                elif d_type == "cashback":
                    order._discounts.append(CashbackPromotion(int(d_raw["percent"])))
                elif d_type == "freedelivery":
                    order._discounts.append(FreeDeliveryPromotion())
                elif d_type == "gift":
                    gift_id = str(d_raw["gift_product_id"])
                    gift_prod = new_warehouses["main"].find_by_id(gift_id)
                    if gift_prod is None and gift_id in products_catalog:
                        gp_dto = products_catalog[gift_id]
                        gift_prod = Product(
                            gp_dto.id,
                            gp_dto.name,
                            Price(gp_dto.price_kopecks),
                            Quantity(1),
                            Weight(int(d_raw.get("snapshot_weight", gp_dto.weight_grams))),
                        )
                    if gift_prod is not None:
                        promo = GiftPromotion(gift_prod, quantity=int(d_raw.get("gift_quantity", 1)))
                        if "snapshot_weight" in d_raw:
                            promo._snapshot_unit_weight_grams = int(d_raw["snapshot_weight"])
                        order._discounts.append(promo)

            if o_dto.delivery_type is not None:
                strategy = self._delivery_strategies.get(o_dto.delivery_type)
                if strategy is not None:
                    proxy = DeliveryProxy(strategy)
                    order._delivery = proxy

            order._status = OrderStatus(o_dto.status)
            order._was_paid = o_dto.was_paid
            order._paid_amount = (
                Price(o_dto.paid_amount_kopecks) if o_dto.paid_amount_kopecks is not None else None
            )
            order._earned_cashback = Price(o_dto.earned_cashback_kopecks)

            new_order_manager._orders[order.order_id] = order

        self.warehouses = new_warehouses
        self.order_manager = new_order_manager
        self._reserved_by_order = {k: dict(v) for k, v in settings.reserved_by_order.items()}
        self._shipped_orders = set(settings.shipped_orders)
        ProductFactory.next_id = settings.next_product_id

        self.notify_observers()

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
