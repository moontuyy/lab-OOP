class Price:
    # Храним цену в целых копейках, чтобы не путаться с дробями (100 руб = 10000 коп)
    def __init__(self, kopecks):
        if kopecks < 0:
            raise ValueError("Цена не может быть меньше нуля!")
        self.kopecks = kopecks

    # Эта функция красиво печатает цену в рублях и копейках
    def __str__(self):
        rub = self.kopecks // 100
        kop = self.kopecks % 100
        return f"{rub}.{kop:02d} руб."


class Quantity:
    # Храним количество штук на складе
    def __init__(self, value):
        if value < 0:
            raise ValueError("Количество не может быть меньше нуля!")
        self.value = value

    # Метод для прибавления или списания товара
    def change(self, delta):
        if self.value + delta < 0:
            raise ValueError("Недостаточно товара на складе!")
        self.value += delta

    def __str__(self):
        return f"{self.value} шт."


class Weight:
    # Храним вес одной штуки в целых граммах
    def __init__(self, grams):
        if grams < 0:
            raise ValueError("Вес не может быть меньше нуля!")
        self.grams = grams

    def __str__(self):
        return f"{self.grams} г"
