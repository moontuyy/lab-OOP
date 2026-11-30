from attributes import Price, Quantity, Weight
from products import Smartphone, Laptop, TShirt, Jacket, Milk, Bread


# Базовая фабрика. Умеет только придумывать уникальный номер (ID)
class ProductFactory:
    next_id = 1

    def generate_id(self):
        new_id = f"ID-{ProductFactory.next_id}"
        ProductFactory.next_id += 1
        return new_id

    def create_product(self, name, price_kopecks, quantity, weight_grams):
        raise NotImplementedError("Этот метод нужно переопределить в конкретной фабрике")


# Конкретные фабрики под каждый из 6 товаров
class SmartphoneFactory(ProductFactory):
    def create_product(self, name, price_kopecks, quantity, weight_grams):
        return Smartphone(self.generate_id(), name, Price(price_kopecks), Quantity(quantity), Weight(weight_grams))


class LaptopFactory(ProductFactory):
    def create_product(self, name, price_kopecks, quantity, weight_grams):
        return Laptop(self.generate_id(), name, Price(price_kopecks), Quantity(quantity), Weight(weight_grams))


class TShirtFactory(ProductFactory):
    def create_product(self, name, price_kopecks, quantity, weight_grams):
        return TShirt(self.generate_id(), name, Price(price_kopecks), Quantity(quantity), Weight(weight_grams))


class JacketFactory(ProductFactory):
    def create_product(self, name, price_kopecks, quantity, weight_grams):
        return Jacket(self.generate_id(), name, Price(price_kopecks), Quantity(quantity), Weight(weight_grams))


class MilkFactory(ProductFactory):
    def create_product(self, name, price_kopecks, quantity, weight_grams):
        return Milk(self.generate_id(), name, Price(price_kopecks), Quantity(quantity), Weight(weight_grams))


class BreadFactory(ProductFactory):
    def create_product(self, name, price_kopecks, quantity, weight_grams):
        return Bread(self.generate_id(), name, Price(price_kopecks), Quantity(quantity), Weight(weight_grams))
