from __future__ import annotations
from attributes import Price, Weight
from delivery import CourierDelivery, DeliveryProxy, PickupDelivery, PostDelivery
from factories import (
    BreadFactory,
    JacketFactory,
    LaptopFactory,
    MilkFactory,
    SmartphoneFactory,
    TShirtFactory,
)
from observer import CustomerNotificationObserver
from orders import OrderManager
from promotions import (
    CashbackPromotion,
    FreeDeliveryPromotion,
    GiftPromotion,
    PercentageDiscount,
)
from warehouse import Warehouse


def run_targeted_checks() -> None:
    print("\n=== 6. Целевые проверки инвариантов (снимки, идемпотентность, смена стратегии) ===")
    manager = OrderManager()

    # Проверка 1: Снимок цены и массы строки заказа при изменении товара в каталоге
    test_milk = MilkFactory().create_product("Тест-молоко", 10_000, 20, 1000)
    ord_snap = manager.create_order(client_id="test_client_1", region="Москва")
    ord_snap.add_item(test_milk, 2)

    item_before = ord_snap.items[0]
    assert item_before.total_price.kopecks == 20_000
    assert item_before.total_weight.grams == 2000

    # Меняем цену и вес в каталоге уже после добавления товара в заказ
    test_milk.price = Price(15_000)
    test_milk.weight = Weight(1500)

    item_after = ord_snap.items[0]
    assert item_after.total_price.kopecks == 20_000, "Цена строки не должна зависеть от изменения каталога"
    assert item_after.total_weight.grams == 2000, "Масса строки не должна зависеть от изменения каталога"
    print("  [OK] Проверка 1: снимок цены (200.00 руб.) и массы (2000 г) в строке заказа неизменен.")

    # Проверка 2: Идемпотентность акций и подарков при многократном calculate_total()
    gift_bread = BreadFactory().create_product("Тест-хлеб", 5_000, 10, 400)
    ord_idem = manager.create_order(client_id="test_client_2", region="Москва")
    ord_idem + (test_milk, 1) + PercentageDiscount(10) + GiftPromotion(gift_bread, quantity=1)

    items_first = ord_idem.items
    total_first = ord_idem.calculate_total()

    # Повторный пересчёт
    items_second = ord_idem.items
    total_second = ord_idem.calculate_total()

    assert items_first == items_second, "Состав заказа (включая подарок) не должен дублироваться"
    assert total_first.kopecks == total_second.kopecks, "Итоговая сумма не должна меняться при пересчёте"
    print(f"  [OK] Проверка 2: идемпотентность подтверждена (позиций: {len(items_second)}, сумма: {total_second}).")

    # Проверка 3: Смена стратегии в DeliveryProxy на том же заказе не возвращает старый кеш
    ord_proxy = manager.create_order(client_id="test_client_3", region="Москва")
    ord_proxy.add_item(test_milk, 1)  # вес 1500 г (подходит и для Курьера, и для Почты)

    proxy = DeliveryProxy(CourierDelivery())
    courier_cost = proxy.get_cost(ord_proxy)
    assert courier_cost.kopecks == 50_000, "Ожидалась стоимость курьера 500.00 руб."

    # Меняем стратегию на Почту при том же самом заказе
    proxy.set_strategy(PostDelivery())
    post_cost = proxy.get_cost(ord_proxy)
    assert post_cost.kopecks == 20_000, "После смены стратегии должна вернуться цена Почты (200.00 руб.), а не кеш Курьера"
    print(f"  [OK] Проверка 3: смена стратегии в DeliveryProxy корректно обновила цену ({courier_cost} -> {post_cost}).")


def run_lab2_demo() -> None:
    print("=== 1. Совместимость со складом из Лабораторной работы №1 ===")
    wh = Warehouse("Главный склад", 10)
    phone = SmartphoneFactory().create_product("iPhone 15", 8_999_000, 10, 171)
    laptop = LaptopFactory().create_product("MacBook Air", 12_500_000, 5, 1240)
    tshirt = TShirtFactory().create_product("Футболка", 150_000, 30, 200)
    jacket = JacketFactory().create_product("Куртка", 1_200_000, 8, 1100)
    milk = MilkFactory().create_product("Молоко", 9_500, 50, 1000)
    bread = BreadFactory().create_product("Хлеб", 5_500, 40, 400)

    for p in (phone, laptop, tshirt, jacket, milk, bread):
        wh.add_product(p)
    print(f"Товаров на складе: {len(wh)} позиций. Остаток телефонов: {phone.quantity}")

    print("\n=== 2. Создание заказа, операции (+, <<) и 4 акции ===")
    manager = OrderManager(max_active_per_client=5)
    notifier = CustomerNotificationObserver()

    order1 = manager.create_order(client_id="client_ivan", region="Москва")
    order1.attach(notifier)

    # Перегрузка операторов: + добавляет позиции и акции, << назначает доставку
    order1 + (phone, 1) + (tshirt, 2)
    order1 + PercentageDiscount(10)           # 1) -10% на товары
    order1 + CashbackPromotion(5)             # 2) +5% бонусами (не снижает оплату)
    order1 + FreeDeliveryPromotion()          # 3) обнуляет доставку
    order1 + GiftPromotion(bread, quantity=1) # 4) подарок без повторного добавления при пересчёте

    delivery_proxy = DeliveryProxy(CourierDelivery())
    order1 << delivery_proxy

    # Проверка идемпотентности пересчёта (повторный вызов не дублирует подарки/бонусы)
    _ = order1.calculate_total()
    _ = order1.calculate_total()
    print(order1)
    print("Остаток телефонов на складе не затронут заказом:", phone.quantity)

    print("\n=== 3. Оплата, повторная оплата, жизненный цикл и фиксация цены ===")
    order1.pay()
    order1.pay()  # Повторная оплата игнорируется (не удваивает оборот и уведомления)

    # Изменение цены товара в каталоге после оплаты не меняет оплаченную сумму заказа
    phone.price = Price(12_000_000)
    print(f"Новая цена телефона в каталоге: {phone.price}, оплачено в заказе: {order1.calculate_total()}")
    print(f"Валовый оборот: {manager.gross_revenue} | Бонусы Ивана: {manager.get_client_bonus_balance('client_ivan')}")

    order1.ship()
    order1.deliver()

    print("\n=== 4. Тест DeliveryProxy: 3 доставки, кеш, инвалидация ключа и отказ ===")
    order2 = manager.create_order(client_id="client_anna", region="Санкт-Петербург")
    order2.add_item(laptop, 2)  # вес 2480 г

    # 1) Курьер: первый расчёт + повторный запрос (cache hit)
    print("Курьер 1-й запрос:", delivery_proxy.get_cost(order2))
    print("Курьер 2-й запрос (кеш):", delivery_proxy.get_cost(order2))

    # Изменение значимого входа (добавили вес) -> кеш инвалидируется, идёт новый расчёт
    order2.add_item(milk, 1)  # вес стал 3480 г
    print("Курьер после изменения веса:", delivery_proxy.get_cost(order2))

    # 2) Самовывоз
    delivery_proxy.set_strategy(PickupDelivery())
    print("Самовывоз:", delivery_proxy.get_cost(order2))

    # 3) Почта: сначала доступно (3.48 кг <= 10 кг), затем отказ при превышении 10 кг
    delivery_proxy.set_strategy(PostDelivery())
    print("Почта (до 10 кг):", delivery_proxy.get_cost(order2))

    order2.add_item(milk, 8)  # +8000 г -> общий вес 11480 г > 10000 г
    try:
        delivery_proxy.get_cost(order2)
    except ValueError as err:
        print("Ожидаемый отказ Почты при перевесе:", err)

    print("\nЖурнал обращений DeliveryProxy:")
    for entry in delivery_proxy.logs:
        print(" ", entry)

    print("\n=== 5. Отмена оплаченного заказа, возврат, отписка Observer и лимит 5 заказов ===")
    order2.pay()
    print(f"До отмены order2 -> Валовый: {manager.gross_revenue}, Возвраты: {manager.total_refunds}, Чистый: {manager.net_revenue}")
    order2.cancel()
    print(f"После отмены order2 -> Валовый: {manager.gross_revenue}, Возвраты: {manager.total_refunds}, Чистый: {manager.net_revenue}")

    # Проверка отписки Observer
    order3 = manager.create_order(client_id="client_anna", region="Москва")
    order3.attach(notifier)
    order3.detach(notifier)
    order3.add_item(jacket, 1)
    order3.pay()
    print("Уведомлений у notifier после отписки не прибавилось:", len(notifier.notifications))

    # Проверка лимита 5 активных заказов на клиента (order3 активен -> создаём ещё 4, 6-й отклоняется)
    for _ in range(4):
        manager.create_order(client_id="client_anna", region="Москва")
    try:
        manager.create_order(client_id="client_anna", region="Москва")
    except ValueError as err:
        print("Ожидаемая блокировка 6-го активного заказа:", err)

    # Запуск целевых проверок инвариантов
    run_targeted_checks()


if __name__ == "__main__":
    run_lab2_demo()
