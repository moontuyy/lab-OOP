from __future__ import annotations
import hashlib
import json
from typing import TYPE_CHECKING, TextIO
from memento import ShopMemento

if TYPE_CHECKING:
    from mediator import ShopMediator


class FileValidator:
    SIGNATURE = "SHOP_SAVE_V1"
    SUPPORTED_VERSION = 1

    @staticmethod
    def compute_checksum(payload_bytes: bytes) -> str:
        return hashlib.sha256(payload_bytes).hexdigest()

    @staticmethod
    def validate_signature(file_obj: TextIO) -> bool:
        line = file_obj.readline().rstrip("\r\n")
        return line == FileValidator.SIGNATURE

    @staticmethod
    def validate_version(file_obj: TextIO) -> bool:
        line = file_obj.readline().rstrip("\r\n")
        try:
            ver = int(line)
        except ValueError:
            return False
        return ver == FileValidator.SUPPORTED_VERSION

    @staticmethod
    def validate_checksum(file_obj: TextIO) -> bool:
        expected_checksum = file_obj.readline().rstrip("\r\n")
        if not expected_checksum:
            return False
        payload_str = file_obj.read()
        actual_checksum = FileValidator.compute_checksum(payload_str.encode("utf-8"))
        return actual_checksum == expected_checksum

    @staticmethod
    def validate(filename: str) -> bool:
        try:
            with open(filename, "r", encoding="utf-8") as f:
                if not FileValidator.validate_signature(f):
                    return False
                if not FileValidator.validate_version(f):
                    return False
                if not FileValidator.validate_checksum(f):
                    return False
            return True
        except OSError:
            return False


class ShopSaver:
    @staticmethod
    def save(system: ShopMediator, filename: str) -> None:
        memento = system.create_memento()
        payload_str = json.dumps(memento.to_dict(), ensure_ascii=False, sort_keys=True, indent=2)
        checksum = FileValidator.compute_checksum(payload_str.encode("utf-8"))
        memento.checksum = checksum

        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"{FileValidator.SIGNATURE}\n")
            f.write(f"{memento.version}\n")
            f.write(f"{checksum}\n")
            f.write(payload_str)


class ShopLoader:
    @staticmethod
    def load(filename: str) -> ShopMemento:
        if not FileValidator.validate(filename):
            raise ValueError(
                f"Ошибка валидации файла '{filename}': неверная сигнатура, версия или контрольная сумма."
            )

        with open(filename, "r", encoding="utf-8") as f:
            _ = f.readline()  # signature
            version = int(f.readline().strip())
            checksum = f.readline().strip()
            payload_str = f.read()

        try:
            raw_data = json.loads(payload_str)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Файл '{filename}' содержит повреждённый JSON: {exc}") from exc

        return ShopMemento.from_dict(raw_data, version=version, checksum=checksum)
