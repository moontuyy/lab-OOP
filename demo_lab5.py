from facade import ShopFacade
from handlers import build_command_chain, parse_and_execute
from logger import LoggingProxy
from mediator import ShopMediator
from warehouse import Warehouse


def run_demo() -> None:
    with LoggingProxy() as logger:
        main_wh = Warehouse("Главный склад", 20)
        reserve_wh = Warehouse("Резервный склад", 10)
        mediator = ShopMediator(main_wh, reserve_wh, logger=logger)
        facade = ShopFacade(mediator, logger)
        chain = build_command_chain()

        def exec_cmd(cmd_text: str) -> None:
            print(f"\n> {cmd_text}")
            try:
                res = parse_and_execute(cmd_text, chain, facade)
                if res:
                    print(res)
            except Exception as exc:
                print(f"[ОШИБКА] {exc}")

        print("=== Сценарий 1: Наполнение магазина и сохранение (shop1.sav) ===")
        exec_cmd('add product smartphone "iPhone 15" 100000 5 171')
        exec_cmd('create order "Иван" ID-1:1 region:Москва delivery:courier')
        exec_cmd("save shop1.sav")

        snap = mediator.create_memento()
        mediator.main_warehouse.find_by_id("ID-1").name = "ВРЕМЕННОЕ ИМЯ"
        assert snap.products_data[0].name == "iPhone 15", "Ошибка глубокого копирования!"

        print("\n=== Сценарий 2: Изменение состояния и загрузка из shop1.sav ===")
        exec_cmd('add product laptop "MacBook Air" 150000 3 1240')
        exec_cmd("load shop1.sav")
        exec_cmd("show products")
        exec_cmd("show orders")

        print("\n=== Сценарий 3: Попытка загрузки повреждённого файла ===")
        with open("shop1.sav", "r", encoding="utf-8") as f:
            corrupted = f.read().replace("iPhone 15", "iPhone 99")
        with open("corrupted.sav", "w", encoding="utf-8") as f:
            f.write(corrupted)
        exec_cmd("load corrupted.sav")
        exec_cmd("show products")

        print("\n=== Сценарий 4: Сохранение в середине работы и откат цены ===")
        exec_cmd("save mid.sav")
        exec_cmd("set price ID-1 90000")
        exec_cmd("show products")
        exec_cmd("load mid.sav")
        exec_cmd("show products")

        print("\n=== Сценарий 5: Сохранение и восстановление активных акций и статистики ===")
        exec_cmd('create order "Анна" ID-1:1 region:Москва delivery:courier promo:discount:10 promo:cashback:5')
        exec_cmd("confirm payment ORD-2")
        exec_cmd("save promo.sav")
        exec_cmd("cancel order ORD-2")
        exec_cmd("show statistics")
        exec_cmd("load promo.sav")
        exec_cmd("show orders")
        exec_cmd("show statistics")


if __name__ == "__main__":
    run_demo()
