from __future__ import annotations
import os
from facade import ShopFacade
from factories import ProductFactory
from handlers import build_command_chain, parse_and_execute
from logger import LogEvent, LoggingProxy
from mediator import ShopMediator
from warehouse import Warehouse


def create_app(logger: LoggingProxy) -> tuple[ShopFacade, ShopMediator, object]:
    ProductFactory.next_id = 1
    main_wh = Warehouse("Main warehouse", 10)
    reserve_wh = Warehouse("Reserve warehouse", 5)
    mediator = ShopMediator(
        main_warehouse=main_wh,
        secondary_warehouse=reserve_wh,
        logger=logger,
    )
    facade = ShopFacade(mediator, logger=logger)
    chain = build_command_chain()
    return facade, mediator, chain


def run_command(
    raw: str,
    chain,
    facade: ShopFacade,
    logger: LoggingProxy,
    print_output: bool = False,
) -> None:
    print(f"\n> {raw}")
    try:
        result = parse_and_execute(raw, chain, facade)
        if result and print_output:
            print(result)
    except Exception as exc:
        logger.log(LogEvent("ERROR", "ORDER", str(exc)))


def run_lab4_scenarios() -> None:
    log_filename = "logs.json"
    if os.path.exists(log_filename):
        os.remove(log_filename)

    # Контекстный менеджер (RAII) гарантирует закрытие открытых файлов при завершении или ошибке
    with LoggingProxy() as logger:
        facade, _, chain = create_app(logger)

        print("=================================================================")
        print("ПРИМЕР 1. Логирование в консоль в текстовом формате")
        print("=================================================================")
        run_command("set_logger console", chain, facade, logger)
        run_command("set_format text", chain, facade, logger)
        run_command('add product smartphone "Smartphone" 100.00 2 180', chain, facade, logger)
        run_command('create order "Client_1" ID-1:1', chain, facade, logger)

        print("\n=================================================================")
        print("ПРИМЕР 2. Логирование в файл в формате JSON")
        print("=================================================================")
        run_command('add product laptop "Laptop" 999.99 5 1500', chain, facade, logger)
        run_command(f"set_logger file {log_filename}", chain, facade, logger)
        run_command("set_format json", chain, facade, logger)
        run_command("set price ID-2 850.00", chain, facade, logger)

        # Возвращаем консольный вывод, чтобы показать содержимое файла logs.json
        run_command("set_logger console", chain, facade, logger)
        run_command("set_format text", chain, facade, logger)
        print(f"\n--- Содержимое файла {log_filename} ---")
        with open(log_filename, "r", encoding="utf-8") as f:
            print(f.read().strip())

        print("\n=================================================================")
        print("ПРИМЕР 3. Логирование ошибки и отключение логирования (NullLogger)")
        print("=================================================================")
        run_command("ship order ORD-1", chain, facade, logger)
        run_command("set_logger null", chain, facade, logger)
        run_command("cancel order ORD-1", chain, facade, logger)
        run_command("set_logger console", chain, facade, logger)
        run_command("show statistics", chain, facade, logger)

        print("\n=================================================================")
        print("ПРИМЕР 4. Переключение форматов на лету через прокси (CSV -> Text)")
        print("=================================================================")
        run_command('add product milk "Milk" 90.00 10 1000', chain, facade, logger)
        run_command('add product tshirt "TShirt" 1500.00 25 200', chain, facade, logger)

        run_command("set_format csv", chain, facade, logger)
        run_command("show products", chain, facade, logger)

        run_command("set_format text", chain, facade, logger)
        run_command("show products", chain, facade, logger)


def interactive_loop() -> None:
    with LoggingProxy() as logger:
        facade, _, chain = create_app(logger)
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

            run_command(raw, chain, facade, logger, print_output=True)


if __name__ == "__main__":
    run_lab4_scenarios()
    # interactive_loop()
