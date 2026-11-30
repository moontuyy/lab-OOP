class Warehouse:
    def __init__(self, name, capacity):
        if capacity <= 0:
            raise ValueError("Вместимость склада должна быть больше нуля!")
        self.name = name
        self.capacity = capacity
        self.items = {}  # Словарь: ключ = ID товара, значение = сам товар

    # Сколько сейчас позиций на складе
    def __len__(self):
        return len(self.items)

    # Добавить товар
    def add_product(self, product):
        if product.id in self.items:
            raise ValueError(f"Товар {product.id} уже есть на складе!")
        if len(self.items) >= self.capacity:
            raise OverflowError(f"Склад '{self.name}' переполнен!")
        self.items[product.id] = product

    # Удалить товар
    def remove_product(self, product_id):
        if product_id not in self.items:
            raise KeyError(f"Товар {product_id} не найден!")
        return self.items.pop(product_id)

    # Найти товар по ID
    def find_by_id(self, product_id):
        return self.items.get(product_id)

    # Перенести часть товара на другой склад
    def transfer_product(self, target_warehouse, product_id, amount):
        if amount <= 0:
            raise ValueError("Количество для переноса должно быть больше нуля!")

        source_product = self.find_by_id(product_id)
        if source_product is None:
            raise KeyError("Такого товара нет на исходном складе!")

        if source_product.quantity.value < amount:
            raise ValueError("Не хватает товара для переноса!")

        target_product = target_warehouse.find_by_id(product_id)

        # Проверяем, влезет ли товар на новый склад ДО того, как что-то менять
        if target_product is None and len(target_warehouse) >= target_warehouse.capacity:
            raise OverflowError("Целевой склад переполнен! Перенос отменён.")

        # Если такой товар уже есть на новом складе — просто прибавляем количество
        if target_product is not None:
            target_product.quantity.change(amount)
        # Если нет — копируем товар и ставим нужное количество
        else:
            new_item = source_product.clone()
            new_item.quantity.value = amount
            target_warehouse.add_product(new_item)

        # Списываем со старого склада. Если стало 0 — убираем позицию совсем
        source_product.quantity.change(-amount)
        if source_product.quantity.value == 0:
            self.remove_product(product_id)

    # Полная независимая копия склада
    def clone(self, new_name):
        copied_wh = Warehouse(new_name, self.capacity)
        for product in self.items.values():
            copied_wh.add_product(product.clone())
        return copied_wh

    # Итератор: позволяет делать "for item in warehouse:"
    def __iter__(self):
        for product in list(self.items.values()):
            yield product
