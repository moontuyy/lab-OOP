from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
import json
from typing import TextIO


@dataclass(frozen=True)
class LogEvent:
    level: str      # INFO, WARNING, ERROR, ALERT
    source: str     # USER, ORDER, PRICE, WAREHOUSE, ERROR
    message: str
    timestamp: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))


# === Паттерн «Адаптер» (форматтеры) ===

class ILogFormatter(ABC):
    @abstractmethod
    def format(self, event: LogEvent) -> str:
        pass


class TextFormatter(ILogFormatter):
    def format(self, event: LogEvent) -> str:
        return f"[{event.timestamp}] [{event.level}] [{event.source}] {event.message}"


class JsonFormatter(ILogFormatter):
    def format(self, event: LogEvent) -> str:
        iso_ts = event.timestamp.replace(" ", "T")
        payload = {
            "timestamp": iso_ts,
            "level": event.level,
            "source": event.source,
            "message": event.message,
        }
        return json.dumps(payload, ensure_ascii=False)


class CsvFormatter(ILogFormatter):
    def format(self, event: LogEvent) -> str:
        clean_source = event.source.replace(";", " ").replace("\n", " ")
        clean_msg = event.message.replace(";", " ").replace("\n", " ")
        return f"{event.timestamp};{event.level};{clean_source};{clean_msg}"


def create_formatter(fmt_type: str) -> ILogFormatter:
    fmt = fmt_type.lower().strip()
    if fmt == "text":
        return TextFormatter()
    if fmt == "json":
        return JsonFormatter()
    if fmt == "csv":
        return CsvFormatter()
    raise ValueError(f"Неизвестный формат логов: '{fmt_type}'. Доступные: text, json, csv")


# === Интерфейс и реализации логгеров ===

class ILogger(ABC):
    @abstractmethod
    def log(self, event: LogEvent) -> None:
        pass

    @abstractmethod
    def set_formatter(self, formatter: ILogFormatter) -> None:
        pass

    def close(self) -> None:
        pass


class NullLogger(ILogger):
    def log(self, event: LogEvent) -> None:
        pass

    def set_formatter(self, formatter: ILogFormatter) -> None:
        pass


class ConsoleLogger(ILogger):
    def __init__(self, formatter: ILogFormatter | None = None) -> None:
        self._formatter = formatter or TextFormatter()

    def set_formatter(self, formatter: ILogFormatter) -> None:
        self._formatter = formatter

    def log(self, event: LogEvent) -> None:
        print(self._formatter.format(event))


class FileLogger(ILogger):
    """Логгер в файл с поддержкой контекстного менеджера (RAII)."""

    def __init__(self, filepath: str, formatter: ILogFormatter | None = None) -> None:
        self._filepath = filepath
        self._formatter = formatter or TextFormatter()
        self._file: TextIO | None = open(self._filepath, mode="a", encoding="utf-8")

    def set_formatter(self, formatter: ILogFormatter) -> None:
        self._formatter = formatter

    def log(self, event: LogEvent) -> None:
        if self._file is None or self._file.closed:
            raise IOError(f"Файл логов '{self._filepath}' закрыт для записи")
        self._file.write(self._formatter.format(event) + "\n")
        self._file.flush()

    def close(self) -> None:
        if self._file is not None and not self._file.closed:
            self._file.close()

    def __enter__(self) -> FileLogger:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()


# === Паттерн «Прокси» ===

class LoggingProxy(ILogger):
    def __init__(
        self,
        logger: ILogger | None = None,
        formatter: ILogFormatter | None = None,
    ) -> None:
        self._formatter: ILogFormatter = formatter or TextFormatter()
        self._logger: ILogger = logger or ConsoleLogger(self._formatter)
        self._logger.set_formatter(self._formatter)

    def set_logger(self, new_logger: ILogger) -> None:
        self._logger.close()
        self._logger = new_logger
        self._logger.set_formatter(self._formatter)

    def set_formatter(self, formatter: ILogFormatter) -> None:
        self._formatter = formatter
        self._logger.set_formatter(self._formatter)

    def set_logger_from_string(self, logger_type: str, filepath: str | None = None) -> None:
        kind = logger_type.lower().strip()
        if kind == "console":
            self.set_logger(ConsoleLogger(self._formatter))
        elif kind == "file":
            if not filepath:
                raise ValueError("Для файлового логгера нужно указать путь к файлу")
            self.set_logger(FileLogger(filepath, self._formatter))
        elif kind == "null":
            self.set_logger(NullLogger())
        else:
            raise ValueError(f"Неизвестный тип логгера: '{logger_type}'. Доступные: console, file, null")

    def set_formatter_from_string(self, fmt_type: str) -> None:
        self.set_formatter(create_formatter(fmt_type))

    def log(self, event: LogEvent) -> None:
        self._logger.log(event)

    def close(self) -> None:
        self._logger.close()

    def __enter__(self) -> LoggingProxy:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
