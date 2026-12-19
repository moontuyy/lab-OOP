from __future__ import annotations
from facade import ShopFacade
from factories import ProductFactory
from handlers import build_command_chain, parse_and_execute
from mediator import ShopMediator
from warehouse import Warehouse


def create_app() -> tuple[ShopFacade, ShopMediator, object]:
    # Сбрасываем счётчик ID для воспроизводимости демонстрации
    ProductFactory.next_id = 1
    main_wh = Warehouse("Главный склад", 10)
    reserve_wh = Warehouse("Резервный склад", 5)
    mediator = ShopMediator(main_warehouse=main_wh, secondary_warehouse=reserve_wh)
    facade = ShopFacade(mediator)
    chain = build_command_chain()
    return facade, mediator, chain


def run_command(raw: str, chain, facade: ShopFacade) -> None:
    print(f"\n> {raw}")
    try:
        result = parse_and_execute(raw, chain, facade)
        if result:
            print(result)
    except Exception as exc:
        print(f"[ОШИБКА] {exc}")


def run_acceptance_scenarios() -> None:
    facade, mediator, chain = create_app()

    print("=================================================================")
    print("СЦЕНАРИЙ 1: Управление складом, фабриками и итератором (ЛР №1 + №3)")
    print("=================================================================")
    run_command('add product smartphone "iPhone 15" 89990.00 3 171', chain, facade)
    run_command('add product laptop "MacBook Air" 125000.00 5 1240', chain, facade)
    run_command('add product milk "Молоко" 95.00 20 1000', chain, facade)
    run_command("show products", chain, facade)

    # Перемещение между складами с сохранением контракта №1
    run_command("transfer product main reserve ID-3 5", chain, facade)
    run_command("show products main", chain, facade)
    run_command("show products reserve", chain, facade)

    # Проверка независимых итераторов и глубокого копирования из ЛР №1
    wh = mediator.main_warehouse
    it1, it2 = iter(wh), iter(wh)
    assert next(it1).id == next(it2).id == "ID-1"
    cloned_wh = wh.clone("Копия для проверки")
    assert len(cloned_wh) == len(wh)

    print("\n=================================================================")
    print("СЦЕНАРИЙ 2: Заказы, резерв остатков, фиксация цены и отмена")
    print("=================================================================")
    # На товаре ID-1 остаток 3 шт.: создаём первый заказ на 2 шт.
    run_command(
        'create order "Иван" ID-1:2 region:Москва delivery:courier promo:discount:10 promo:cashback:5',
        chain,
        facade,
    )
    # Второй заказ на оставшиеся 2 шт. должен отклониться (доступно только 1 шт.), не портя первый
    run_command('create order "Анна" ID-1:2 region:Москва delivery:courier', chain, facade)
    run_command("show products", chain, facade)

    # Подтверждаем оплату ORD-1 и повторяем оплату (обороты не удваиваются)
    run_command("confirm payment ORD-1", chain, facade)
    run_command("confirm payment ORD-1", chain, facade)

    # Меняем каталожную цену ID-1 -> оплаченная сумма в ORD-1 остаётся неизменной!
    run_command("set price ID-1 110000.00", chain, facade)
    run_command("show orders", chain, facade)

    # Создаём второй заказ ORD-2 на 1 шт. ID-1 и отменяем до отправки (однократный возврат резерва)
    run_command('create order "Анна" ID-1:1 region:Санкт-Петербург delivery:pickup', chain, facade)
    run_command("confirm payment ORD-2", chain, facade)
    run_command("cancel order ORD-2", chain, facade)
    run_command("cancel order ORD-2", chain, facade)  # повторная отмена не дублирует остаток

    # Отправляем ORD-1 -> физический остаток ID-1 уменьшается на 2 (3 - 2 = 1 шт.)
    run_command("ship order ORD-1", chain, facade)
    run_command("show products", chain, facade)
    run_command("show statistics", chain, facade)

    print("\n=================================================================")
    print("СЦЕНАРИЙ 3: Доставка (Proxy), многопозиционный отказ и ошибки ввода")
    print("=================================================================")
    # Недоступная доставка для региона Владивосток (курьер там не работает)
    run_command('create order "Пётр" ID-2:1 region:Владивосток delivery:courier', chain, facade)

    # Доступная почта (1.24 кг <= 10 кг)
    run_command('create order "Пётр" ID-2:1 region:Владивосток delivery:post', chain, facade)
    run_command("confirm payment ORD-3", chain, facade)
    run_command("ship order ORD-3", chain, facade)

    # Многопозиционный заказ, где вторая позиция превышает остаток:
    # первая позиция (ID-2:1) НЕ должна остаться зарезервированной!
    run_command('create order "Ольга" ID-2:1,ID-1:99 region:Москва delivery:pickup', chain, facade)
    run_command("show products", chain, facade)

    # Проверка Chain of Responsibility: неизвестная команда vs неверные аргументы vs несуществующий ID
    run_command("unknown command test", chain, facade)
    run_command("set price ID-2 not_a_number", chain, facade)
    run_command("confirm payment ORD-999", chain, facade)


def interactive_loop() -> None:
    facade, _, chain = create_app()
    print("\n=== Интерактивный режим управления магазином (введите 'help' или 'exit') ===")
    while True:
        try:
            raw = input("\nshop> ")
        except (EOFError, KeyboardInterrupt):
            print("\nВыход из программы.")
            break

        if raw.strip().lower() in {"exit", "quit"}:
            print("Выход из программы.")
            break

        run_command(raw, chain, facade)


if __name__ == "__main__":
    run_acceptance_scenarios()
    # Чтобы поработать вручную после демонстрации, раскомментируйте строку ниже:
    # interactive_loop()
