from __future__ import annotations
from typing import Iterator
from products import Product


class Warehouse:
    def __init__(self, name: str, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("Вместимость склада должна быть больше 0")
        self.name = name
        self.capacity = capacity
        self._products: dict[str, Product] = {}

    def __len__(self) -> int:
        return len(self._products)

    def __iter__(self) -> Iterator[Product]:
        return iter(list(self._products.values()))

    def add_product(self, product: Product) -> None:
        if product.id in self._products:
            raise ValueError(f"Товар с ID '{product.id}' уже есть на складе '{self.name}'")
        if len(self._products) >= self.capacity:
            raise OverflowError(f"Склад '{self.name}' заполнен (максимум {self.capacity} позиций)")
        self._products[product.id] = product

    def find_by_id(self, product_id: str) -> Product | None:
        return self._products.get(product_id)

    def remove_product(self, product_id: str) -> Product:
        if product_id not in self._products:
            raise KeyError(f"Товар '{product_id}' не найден на складе '{self.name}'")
        return self._products.pop(product_id)

    def transfer_product(self, target: Warehouse, product_id: str, quantity: int) -> None:
        if quantity <= 0:
            raise ValueError("Количество для переноса должно быть больше 0")
        source_product = self.find_by_id(product_id)
        if source_product is None:
            raise KeyError(f"Товар '{product_id}' не найден на складе '{self.name}'")
        if source_product.quantity.value < quantity:
            raise ValueError(
                f"Недостаточно товара '{source_product.name}' для переноса "
                f"(доступно: {source_product.quantity.value}, запрошено: {quantity})"
            )

        target_product = target.find_by_id(product_id)
        if target_product is None:
            if len(target) >= target.capacity:
                raise OverflowError(f"Целевой склад '{target.name}' переполнен")
            cloned = source_product.clone()
            cloned.quantity.value = quantity
            target.add_product(cloned)
        else:
            target_product.quantity.change(quantity)

        source_product.quantity.change(-quantity)
        if source_product.quantity.value == 0:
            self.remove_product(product_id)

    def clone(self, new_name: str) -> Warehouse:
        copied = Warehouse(new_name, self.capacity)
        for product in self._products.values():
            copied.add_product(product.clone())
        return copied
