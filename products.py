import copy
from attributes import Price, Quantity, Weight


# Общий базовый класс для всех товаров
class Product:
    def __init__(self, product_id, name, price, quantity, weight):
        self.id = product_id
        self.name = name
        self.price = price          # Объект класса Price
        self.quantity = quantity    # Объект класса Quantity
        self.weight = weight        # Объект класса Weight
        self.category = "Общая"

    # Создаём независимую копию товара
    def clone(self):
        return copy.deepcopy(self)

    # Как товар будет выглядеть при выводе через print()
    def __str__(self):
        return f"[{self.id}] {self.name} ({self.category}) | Цена: {self.price} | Остаток: {self.quantity} | Вес: {self.weight}"


# --- 1. Электроника ---
class Smartphone(Product):
    def __init__(self, product_id, name, price, quantity, weight):
        super().__init__(product_id, name, price, quantity, weight)
        self.category = "Электроника"


class Laptop(Product):
    def __init__(self, product_id, name, price, quantity, weight):
        super().__init__(product_id, name, price, quantity, weight)
        self.category = "Электроника"


# --- 2. Одежда ---
class TShirt(Product):
    def __init__(self, product_id, name, price, quantity, weight):
        super().__init__(product_id, name, price, quantity, weight)
        self.category = "Одежда"


class Jacket(Product):
    def __init__(self, product_id, name, price, quantity, weight):
        super().__init__(product_id, name, price, quantity, weight)
        self.category = "Одежда"


# --- 3. Еда ---
class Milk(Product):
    def __init__(self, product_id, name, price, quantity, weight):
        super().__init__(product_id, name, price, quantity, weight)
        self.category = "Еда"


class Bread(Product):
    def __init__(self, product_id, name, price, quantity, weight):
        super().__init__(product_id, name, price, quantity, weight)
        self.category = "Еда"
