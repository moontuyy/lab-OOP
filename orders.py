from __future__ import annotations
from datetime import datetime
from enum import Enum
from attributes import Price, Quantity, Weight
from delivery import DeliveryStrategy
from observer import OrderObserver, OrderStatusEvent
from products import Product
from promotions import CalculationDraft, DiscountStrategy

class OrderStatus(str, Enum):
    PENDING = "pending"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"

ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PAID, OrderStatus.CANCELLED},
    OrderStatus.PAID: {OrderStatus.SHIPPED, OrderStatus.CANCELLED},
    OrderStatus.SHIPPED: {OrderStatus.DELIVERED},
    OrderStatus.DELIVERED: set(),
    OrderStatus.CANCELLED: set(),
}

class OrderItem:
    """
    Строка заказа: связывает товар с заказанным количеством и фиксирует снимок цены.
    Не изменяет складской остаток Product.quantity.
    """

    def __init__(
        self,
        product: Product,
        quantity: int,
        unit_price: Price | None = None,
        is_gift: bool = False,
    ) -> None:
        if quantity <= 0:
            raise ValueError("Количество в строке заказа должно быть больше 0")
        self._product_id = product.id
        self._product_name = product.name
        self._quantity = Quantity(quantity)
        # Снимок цены и массы на момент добавления в заказ
        self._unit_price = Price(0) if is_gift else Price(
            unit_price.kopecks if unit_price is not None else product.price.kopecks
        )
        self._unit_weight = Weight(product.weight.grams)
        self._is_gift = is_gift

    @property
    def product_id(self) -> str:
        return self._product_id

    @property
    def product_name(self) -> str:
        return self._product_name

    @property
    def quantity(self) -> Quantity:
        return Quantity(self._quantity.value)

    @property
    def unit_price(self) -> Price:
        return Price(self._unit_price.kopecks)

    @property
    def unit_weight(self) -> Weight:
        return Weight(self._unit_weight.grams)

    @property
    def is_gift(self) -> bool:
        return self._is_gift

    @property
    def total_price(self) -> Price:
        if self._is_gift:
            return Price(0)
        return Price(self._unit_price.kopecks * self._quantity.value)

    @property
    def total_weight(self) -> Weight:
        return Weight(self._unit_weight.grams * self._quantity.value)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OrderItem):
            return NotImplemented
        return (
            self._product_id == other._product_id
            and self._quantity.value == other._quantity.value
            and self._unit_price.kopecks == other._unit_price.kopecks
            and self._is_gift == other._is_gift
        )

    def __str__(self) -> str:
        tag = " [ПОДАРОК]" if self._is_gift else ""
        return (
            f"{self._product_name} ({self._product_id}){tag}: "
            f"{self._quantity} x {self._unit_price} = {self.total_price} (вес: {self.total_weight})"
        )

class Order:
    """Заказ клиента с поддержкой акций, доставки, наблюдателей и перегруженных операторов."""

    def __init__(self, order_id: str, client_id: str, region: str = "Москва") -> None:
        if not order_id or not client_id:
            raise ValueError("ID заказа и ID клиента должны быть непустыми")
        self._order_id = order_id
        self._client_id = client_id
        self._region = region
        self._status = OrderStatus.PENDING
        self._items: list[OrderItem] = []
        self._discounts: list[DiscountStrategy] = []
        self._delivery: DeliveryStrategy | None = None
        self._observers: list[OrderObserver] = []

        # Зафиксированные значения после оплаты
        self._paid_amount: Price | None = None
        self._earned_cashback: Price = Price(0)
        self._was_paid: bool = False

    @property
    def order_id(self) -> str:
        return self._order_id

    @property
    def client_id(self) -> str:
        return self._client_id

    @property
    def region(self) -> str:
        return self._region

    @region.setter
    def region(self, new_region: str) -> None:
        self._ensure_editable()
        if not new_region:
            raise ValueError("Регион не может быть пустым")
        self._region = new_region

    @property
    def status(self) -> OrderStatus:
        return self._status

    @property
    def was_paid(self) -> bool:
        return self._was_paid

    @property
    def paid_amount(self) -> Price | None:
        return Price(self._paid_amount.kopecks) if self._paid_amount is not None else None

    @property
    def earned_cashback(self) -> Price:
        return Price(self._earned_cashback.kopecks)

    @property
    def items(self) -> tuple[OrderItem, ...]:
        """Безопасный просмотр состава (включая подарочные позиции) без доступа к внутреннему списку."""
        draft = self._build_calculation_draft(include_delivery=False)
        gifts = [OrderItem(prod, qty, is_gift=True) for prod, qty in draft.gift_items]
        return tuple(self._items + gifts)

    @property
    def total_weight(self) -> Weight:
        base_weight = sum(item.total_weight.grams for item in self._items)
        draft = self._build_calculation_draft(include_delivery=False)
        gift_weight = sum(prod.weight.grams * qty for prod, qty in draft.gift_items)
        return Weight(base_weight + gift_weight)

    def _ensure_editable(self) -> None:
        if self._status != OrderStatus.PENDING:
            raise RuntimeError(
                f"Нельзя изменять состав, акции или доставку заказа в статусе '{self._status.value}'"
            )

    # --- Подписка и уведомления (Observer) ---
    def attach(self, observer: OrderObserver) -> None:
        if observer not in self._observers:
            self._observers.append(observer)

    def detach(self, observer: OrderObserver) -> None:
        if observer in self._observers:
            self._observers.remove(observer)

    def _notify(self, old_status: OrderStatus, new_status: OrderStatus, total_kopecks: int) -> None:
        event = OrderStatusEvent(
            order_id=self._order_id,
            client_id=self._client_id,
            old_status=old_status.value,
            new_status=new_status.value,
            total_kopecks=total_kopecks,
            timestamp=datetime.now().strftime("%H:%M:%S"),
        )
        for observer in list(self._observers):
            observer.update(event)

    # --- Операции взаимодействия ---
    def add_item(self, product: Product, quantity: int = 1) -> Order:
        self._ensure_editable()
        if quantity <= 0:
            raise ValueError("Количество добавляемого товара должно быть положительным")
        for idx, existing in enumerate(self._items):
            if existing.product_id == product.id and not existing.is_gift:
                new_qty = existing.quantity.value + quantity
                self._items[idx] = OrderItem(product, new_qty, unit_price=existing.unit_price)
                return self
        self._items.append(OrderItem(product, quantity))
        return self

    def remove_item(self, product_id: str) -> Order:
        self._ensure_editable()
        for idx, existing in enumerate(self._items):
            if existing.product_id == product_id:
                self._items.pop(idx)
                return self
        raise KeyError(f"Товар {product_id} не найден в заказе {self._order_id}")

    def apply_discount(self, discount: DiscountStrategy) -> Order:
        self._ensure_editable()
        self._discounts.append(discount)
        return self

    def set_delivery(self, delivery: DeliveryStrategy) -> Order:
        self._ensure_editable()
        # Проверяем доступность и расчёт сразу, чтобы не привязывать заведомо недоступную доставку
        delivery.get_cost(self)
        self._delivery = delivery
        return self

    # --- Осмысленная перегрузка операторов ---
    def __add__(self, other: Product | tuple[Product, int] | DiscountStrategy) -> Order:
        if isinstance(other, Product):
            return self.add_item(other, 1)
        if (
            isinstance(other, tuple)
            and len(other) == 2
            and isinstance(other[0], Product)
            and isinstance(other[1], int)
        ):
            return self.add_item(other[0], other[1])
        if isinstance(other, DiscountStrategy):
            return self.apply_discount(other)
        return NotImplemented

    def __lshift__(self, delivery: DeliveryStrategy) -> Order:
        """Оператор << назначает способ доставки заказу (order << delivery)."""
        if isinstance(delivery, DeliveryStrategy):
            return self.set_delivery(delivery)
        return NotImplemented

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Order):
            return NotImplemented
        return self._order_id == other._order_id

    # --- Расчёт стоимости и жизненный цикл ---
    def _build_calculation_draft(self, include_delivery: bool = True) -> CalculationDraft:
        items_subtotal = sum(item.total_price.kopecks for item in self._items)
        delivery_cost = 0
        if include_delivery and self._delivery is not None:
            delivery_cost = self._delivery.get_cost(self).kopecks

        draft = CalculationDraft(
            items_subtotal_kopecks=items_subtotal,
            discounted_items_kopecks=items_subtotal,
            delivery_kopecks=delivery_cost,
        )
        for discount in sorted(self._discounts, key=lambda d: d.priority):
            discount.apply(draft)
        return draft

    def calculate_total(self) -> Price:
        """Возвращает зафиксированную оплаченную сумму после оплаты или актуальный расчёт до оплаты."""
        if self._paid_amount is not None:
            return Price(self._paid_amount.kopecks)
        draft = self._build_calculation_draft(include_delivery=True)
        return Price(draft.discounted_items_kopecks + draft.delivery_kopecks)

    def calculate_cashback(self) -> Price:
        if self._was_paid:
            return Price(self._earned_cashback.kopecks)
        draft = self._build_calculation_draft(include_delivery=False)
        return Price(draft.cashback_kopecks)

    def change_status(self, new_status: OrderStatus) -> None:
        if new_status == self._status:
            return
        if new_status not in ALLOWED_TRANSITIONS[self._status]:
            raise ValueError(
                f"Недопустимый переход статуса: '{self._status.value}' -> '{new_status.value}'"
            )

        old_status = self._status
        if new_status == OrderStatus.PAID:
            if not self._items:
                raise ValueError("Нельзя оплатить пустой заказ")
            draft = self._build_calculation_draft(include_delivery=True)
            self._paid_amount = Price(draft.discounted_items_kopecks + draft.delivery_kopecks)
            self._earned_cashback = Price(draft.cashback_kopecks)
            self._was_paid = True

        self._status = new_status
        total_for_event = (
            self._paid_amount.kopecks
            if self._paid_amount is not None
            else self.calculate_total().kopecks
        )
        self._notify(old_status, new_status, total_for_event)

    def pay(self) -> None:
        self.change_status(OrderStatus.PAID)

    def ship(self) -> None:
        self.change_status(OrderStatus.SHIPPED)

    def deliver(self) -> None:
        self.change_status(OrderStatus.DELIVERED)

    def cancel(self) -> None:
        self.change_status(OrderStatus.CANCELLED)

    def __str__(self) -> str:
        delivery_info = (
            f"{self._delivery.name} ({self._delivery.get_estimated_time()})"
            if self._delivery
            else "не выбрана"
        )
        lines = [
            f"Заказ {self._order_id} | Клиент: {self._client_id} | Регион: {self._region} | "
            f"Статус: {self._status.value} | Доставка: {delivery_info}",
        ]
        for item in self.items:
            lines.append(f"  - {item}")
        lines.append(
            f"  Общий вес: {self.total_weight} | Итого к оплате: {self.calculate_total()} | "
            f"Бонусы (cashback): {self.calculate_cashback()}"
        )
        return "\n".join(lines)

class OrderManager(OrderObserver):
    """
    Менеджер заказов:
    - Создаёт и находит заказы
    - Ограничивает число активных заказов на клиента (по умолчанию до 5)
    - Выступает Observer для учёта уникальных клиентов, валового оборота, возвратов и бонусов
    """

    ACTIVE_STATUSES = {OrderStatus.PENDING, OrderStatus.PAID, OrderStatus.SHIPPED}

    def __init__(self, max_active_per_client: int = 5) -> None:
        if max_active_per_client <= 0:
            raise ValueError("Лимит активных заказов должен быть больше 0")
        self._max_active_per_client = max_active_per_client
        self._orders: dict[str, Order] = {}
        self._order_counter = 0

        self._unique_clients: set[str] = set()
        self._gross_revenue_kopecks: int = 0
        self._refunds_kopecks: int = 0
        self._client_bonuses_kopecks: dict[str, int] = {}

    @property
    def unique_clients_count(self) -> int:
        return len(self._unique_clients)

    @property
    def gross_revenue(self) -> Price:
        """Валовый оборот (сумма всех оплаченных заказов)."""
        return Price(self._gross_revenue_kopecks)

    @property
    def total_refunds(self) -> Price:
        """Сумма оформленных возвратов при отмене оплаченных заказов."""
        return Price(self._refunds_kopecks)

    @property
    def net_revenue(self) -> Price:
        """Чистый оборот (валовый оборот минус возвраты)."""
        return Price(max(0, self._gross_revenue_kopecks - self._refunds_kopecks))

    def get_client_bonus_balance(self, client_id: str) -> Price:
        return Price(self._client_bonuses_kopecks.get(client_id, 0))

    def get_active_orders_count(self, client_id: str) -> int:
        return sum(
            1
            for order in self._orders.values()
            if order.client_id == client_id and order.status in self.ACTIVE_STATUSES
        )

    def create_order(self, client_id: str, region: str = "Москва") -> Order:
        if not client_id or not isinstance(client_id, str):
            raise ValueError("ID клиента должен быть непустой строкой")
        if self.get_active_orders_count(client_id) >= self._max_active_per_client:
            raise ValueError(
                f"Превышен лимит активных заказов ({self._max_active_per_client}) для клиента {client_id}"
            )

        self._order_counter += 1
        order_id = f"ORD-{self._order_counter}"
        order = Order(order_id=order_id, client_id=client_id, region=region)
        order.attach(self)
        self._orders[order_id] = order
        self._unique_clients.add(client_id)
        return order

    def find_by_id(self, order_id: str) -> Order | None:
        return self._orders.get(order_id)

    def update(self, event: OrderStatusEvent) -> None:
        order = self._orders.get(event.order_id)
        if order is None:
            return

        if event.new_status == OrderStatus.PAID.value:
            self._gross_revenue_kopecks += event.total_kopecks
            cashback = order.earned_cashback.kopecks
            if cashback > 0:
                self._client_bonuses_kopecks[event.client_id] = (
                    self._client_bonuses_kopecks.get(event.client_id, 0) + cashback
                )
        elif (
            event.new_status == OrderStatus.CANCELLED.value
            and event.old_status == OrderStatus.PAID.value
        ):
            self._refunds_kopecks += event.total_kopecks
            cashback = order.earned_cashback.kopecks
            if cashback > 0:
                current_bonus = self._client_bonuses_kopecks.get(event.client_id, 0)
                self._client_bonuses_kopecks[event.client_id] = max(0, current_bonus - cashback)
