from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from products import Product

@dataclass
class CalculationDraft:
    """Промежуточный контекст расчёта заказа. Позволяет пересчитывать заказ идемпотентно."""
    items_subtotal_kopecks: int
    discounted_items_kopecks: int
    delivery_kopecks: int
    cashback_kopecks: int = 0
    free_delivery: bool = False
    # Храним (товар, количество, зафиксированный_вес_единицы_в_граммах)
    gift_items: list[tuple[Product, int, int]] = field(default_factory=list)

class DiscountStrategy(ABC):
    @property
    @abstractmethod
    def priority(self) -> int:
        """Порядок применения акций (меньше число -> применяется раньше)."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        pass

    @abstractmethod
    def apply(self, draft: CalculationDraft) -> None:
        pass

class PercentageDiscount(DiscountStrategy):
    """1. Процентная скидка на стоимость товаров (не затрагивает доставку)."""

    def __init__(self, percent: int) -> None:
        if not (1 <= percent <= 100):
            raise ValueError("Процент скидки должен быть от 1 до 100")
        self._percent = percent

    @property
    def priority(self) -> int:
        return 10

    @property
    def description(self) -> str:
        return f"Скидка {self._percent}% на товары"

    def apply(self, draft: CalculationDraft) -> None:
        discount = (draft.discounted_items_kopecks * self._percent + 50) // 100
        draft.discounted_items_kopecks = max(0, draft.discounted_items_kopecks - discount)

class CashbackPromotion(DiscountStrategy):
    """2. Начисление бонусов на отдельный бонусный счёт (не уменьшает сумму оплаты)."""

    def __init__(self, percent: int) -> None:
        if not (1 <= percent <= 100):
            raise ValueError("Процент кешбэка должен быть от 1 до 100")
        self._percent = percent

    @property
    def priority(self) -> int:
        return 20

    @property
    def description(self) -> str:
        return f"Кешбэк {self._percent}% бонусами после скидок"

    def apply(self, draft: CalculationDraft) -> None:
        bonus = (draft.discounted_items_kopecks * self._percent + 50) // 100
        draft.cashback_kopecks += bonus

class FreeDeliveryPromotion(DiscountStrategy):
    """3. Обнуление только стоимости доставки."""

    @property
    def priority(self) -> int:
        return 30

    @property
    def description(self) -> str:
        return "Бесплатная доставка"

    def apply(self, draft: CalculationDraft) -> None:
        draft.free_delivery = True
        draft.delivery_kopecks = 0

class GiftPromotion(DiscountStrategy):
    """4. Добавление бесплатного подарка со снимком массы на момент создания акции."""

    def __init__(self, gift_product: Product, quantity: int = 1) -> None:
        if quantity <= 0:
            raise ValueError("Количество подарочного товара должно быть больше 0")
        self._gift_product = gift_product
        self._quantity = quantity
        self._snapshot_unit_weight_grams = gift_product.weight.grams

    @property
    def priority(self) -> int:
        return 40

    @property
    def description(self) -> str:
        return f"Подарок: {self._gift_product.name} ({self._quantity} шт.)"

    def apply(self, draft: CalculationDraft) -> None:
        draft.gift_items.append(
            (self._gift_product, self._quantity, self._snapshot_unit_weight_grams)
        )
