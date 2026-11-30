from attributes import Price
from factories import (
    SmartphoneFactory, LaptopFactory,
    TShirtFactory, JacketFactory,
    MilkFactory, BreadFactory
)
from warehouse import Warehouse


# Вспомогательная функция для красивой печати склада
def print_warehouse(wh):
    print(f"\n=== Склад: {wh.name} (занято {len(wh)} из {wh.capacity}) ===")
    if len(wh) == 0:
        print("  [Пусто]")
        return
    for item in wh:
        print(" ", item)


# 1. Создаём 6 товаров через фабрики (цены в копейках, вес в граммах)
phone = SmartphoneFactory().create_product("iPhone 15", 8999000, 10, 171)
laptop = LaptopFactory().create_product("MacBook Air", 12500000, 5, 1240)
tshirt = TShirtFactory().create_product("Футболка", 150000, 30, 200)
jacket = JacketFactory().create_product("Куртка", 1200000, 8, 1100)
milk = MilkFactory().create_product("Молоко", 9500, 50, 1000)
bread = BreadFactory().create_product("Хлеб", 5500, 40, 400)

# 2. Заполняем склад и выводим через итератор
main_wh = Warehouse("Главный склад", 6)
for p in [phone, laptop, tshirt, jacket, milk, bread]:
    main_wh.add_product(p)

print_warehouse(main_wh)

# 3. Проверяем пустой склад и два независимых обхода одновременно
empty_wh = Warehouse("Пустой склад", 3)
print_warehouse(empty_wh)

print("\n=== Проверка двух независимых итераторов ===")
it1 = iter(main_wh)
it2 = iter(main_wh)
print("Первый итератор взял:", next(it1).name)
print("Второй итератор взял:", next(it2).name)
print("Первый итератор взял дальше:", next(it1).name)

# 4. Проверяем поиск (успешный и когда товара нет)
print("\n=== Проверка поиска по ID ===")
found = main_wh.find_by_id(laptop.id)
print("Найден товар:", found.name if found else "Не найден")
not_found = main_wh.find_by_id("ID-9999")
print("Поиск несуществующего ID-9999:", not_found)

# 5. Копируем склад, проверяем ссылку и независимое изменение
print("\n=== Проверка присваивания ссылки и глубокого копирования ===")
ref_wh = main_wh  # Просто копирование ссылки (указывает на тот же склад)
copy_wh = main_wh.clone("Копия склада")  # Полная независимая копия

copy_phone = copy_wh.find_by_id(phone.id)
copy_phone.price = Price(5000000)  # Ставим 50 000 руб. только в копии

print("Цена телефона в оригинале:", main_wh.find_by_id(phone.id).price)
print("Цена через ссылку ref_wh: ", ref_wh.find_by_id(phone.id).price)
print("Цена в глубокой копии:    ", copy_wh.find_by_id(phone.id).price)

# 6. Переносим товар на другой склад (успех и отказ при переполнении)
small_wh = Warehouse("Маленький склад", 1)
main_wh.transfer_product(small_wh, milk.id, 15)  # Переносим 15 пачек молока
print_warehouse(small_wh)

print("\n=== Проверка ошибки при переполнении целевого склада ===")
try:
    main_wh.transfer_product(small_wh, bread.id, 5)
except OverflowError as e:
    print("Сработала защита:", e)

# 7. Проверяем безопасное удаление (из копии склада, чтобы не трогать оригинал)
print("\n=== Проверка удаления товара ===")
removed = copy_wh.remove_product(bread.id)
print("Успешно удалён из копии:", removed.name)
try:
    copy_wh.remove_product("ID-9999")
except KeyError as e:
    print("Ошибка при удалении несуществующего товара:", e)

# 8. Проверяем остальные защиты (лимит, дубликат ID, минус в цене/весе/остатке)
print("\n=== Проверка защит от некорректных данных ===")
try:
    Price(-100)
except ValueError as e:
    print("Ошибка отрицательной цены:", e)

try:
    main_wh.add_product(phone)
except ValueError as e:
    print("Ошибка дубликата или лимита:", e)

try:
    phone.quantity.change(-999)
except ValueError as e:
    print("Ошибка отрицательного остатка:", e)
