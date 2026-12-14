from __future__ import annotations
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING
from attributes import Price

if TYPE_CHECKING:
    from orders import Order

class DeliveryStrategy(ABC):
    @property
    @abstractmethod
    def name(self) -> str:
        pass

    @property
    def tariff_version(self) -> str:
        return "v1.0"

    @abstractmethod
    def is_available(self, order: Order) -> bool:
        """Проверяет ограничения способа доставки, не изменяя заказ."""
        pass

    @abstractmethod
    def get_cost(self, order: Order) -> Price:
        """Возвращает стоимость доставки либо выбрасывает ValueError при недоступности."""
        pass

    @abstractmethod
    def get_estimated_time(self) -> str:
        pass

class CourierDelivery(DeliveryStrategy):
    """Курьерская доставка: 500 руб., 1-2 дня, максимум 20 кг."""

    MAX_WEIGHT_GRAMS = 20_000
    COST_KOPECKS = 50_000
    SUPPORTED_REGIONS = {"Москва", "Санкт-Петербург", "Казань", "Екатеринбург"}

    @property
    def name(self) -> str:
        return "Курьер"

    def is_available(self, order: Order) -> bool:
        if order.region not in self.SUPPORTED_REGIONS:
            return False
        return order.total_weight.grams <= self.MAX_WEIGHT_GRAMS

    def get_cost(self, order: Order) -> Price:
        if not self.is_available(order):
            raise ValueError(
                f"Курьерская доставка недоступна для заказа {order.order_id} "
                f"(вес: {order.total_weight}, регион: {order.region})"
            )
        return Price(self.COST_KOPECKS)

    def get_estimated_time(self) -> str:
        return "1-2 дня"

class PickupDelivery(DeliveryStrategy):
    """Самовывоз из ПВЗ: 0 руб., 1-3 дня, без ограничения массы."""

    SUPPORTED_REGIONS = {"Москва", "Санкт-Петербург", "Казань", "Екатеринбург", "Новосибирск"}

    @property
    def name(self) -> str:
        return "Самовывоз"

    def is_available(self, order: Order) -> bool:
        return order.region in self.SUPPORTED_REGIONS

    def get_cost(self, order: Order) -> Price:
        if not self.is_available(order):
            raise ValueError(f"Пункты самовывоза отсутствуют в регионе '{order.region}'")
        return Price(0)

    def get_estimated_time(self) -> str:
        return "1-3 дня"

class PostDelivery(DeliveryStrategy):
    """Почтовая доставка: 200 руб., 5-10 дней, максимум 10 кг."""

    MAX_WEIGHT_GRAMS = 10_000
    COST_KOPECKS = 20_000

    @property
    def name(self) -> str:
        return "Почта"

    def is_available(self, order: Order) -> bool:
        return order.total_weight.grams <= self.MAX_WEIGHT_GRAMS

    def get_cost(self, order: Order) -> Price:
        if not self.is_available(order):
            raise ValueError(
                f"Почтовая доставка недоступна: вес {order.total_weight} превышает лимит 10000 г"
            )
        return Price(self.COST_KOPECKS)

    def get_estimated_time(self) -> str:
        return "5-10 дней"

class DeliveryProxy(DeliveryStrategy):
    """
    Прокси доставки:
    1. Проверяет доступность ДО выдачи стоимости (включая cache hit).
    2. Кеширует расчёт по всем значимым входам тарифа.
    3. Пишет ровно одно логическое событие на каждый запрос get_cost.
    """

    def __init__(self, strategy: DeliveryStrategy) -> None:
        self._strategy = strategy
        self._cache: dict[tuple[str, str, int, str], int] = {}
        self._logs: list[str] = []

    @property
    def strategy(self) -> DeliveryStrategy:
        return self._strategy

    def set_strategy(self, strategy: DeliveryStrategy) -> None:
        self._strategy = strategy

    @property
    def name(self) -> str:
        return self._strategy.name

    @property
    def tariff_version(self) -> str:
        return self._strategy.tariff_version

    @property
    def logs(self) -> tuple[str, ...]:
        return tuple(self._logs)

    def _make_cache_key(self, order: Order) -> tuple[str, str, int, str]:
        return (
            self._strategy.name,
            self._strategy.tariff_version,
            order.total_weight.grams,
            order.region,
        )

    def is_available(self, order: Order) -> bool:
        return self._strategy.is_available(order)

    def get_estimated_time(self) -> str:
        return self._strategy.get_estimated_time()

    def get_cost(self, order: Order) -> Price:
        # 1. Обязательная проверка доступности до выдачи стоимости (даже при наличии записи в кеше)
        if not self._strategy.is_available(order):
            self._logs.append(
                f"DENIED | заказ={order.order_id} | способ={self._strategy.name} | "
                f"вес={order.total_weight} | регион={order.region}"
            )
            raise ValueError(
                f"Доставка '{self._strategy.name}' недоступна для заказа {order.order_id}"
            )

        # 2. Проверка кеша по полному ключу параметров
        key = self._make_cache_key(order)
        if key in self._cache:
            cached_kopecks = self._cache[key]
            self._logs.append(
                f"CACHE HIT | заказ={order.order_id} | ключ={key} | цена={Price(cached_kopecks)}"
            )
            return Price(cached_kopecks)

        # 3. Расчёт через реальную стратегию и сохранение в кеш
        calculated = self._strategy.get_cost(order)
        self._cache[key] = calculated.kopecks
        self._logs.append(
            f"CALCULATED | заказ={order.order_id} | ключ={key} | цена={calculated}"
        )
        return Price(calculated.kopecks)
