from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class OrderStatusEvent:
    order_id: str
    client_id: str
    old_status: str
    new_status: str
    total_kopecks: int
    timestamp: str


class OrderObserver(ABC):
    @abstractmethod
    def update(self, event: OrderStatusEvent) -> None:
        pass


class CustomerNotificationObserver(OrderObserver):
    """Приёмник уведомлений для клиента (имитация отправки SMS/Email)."""

    def __init__(self) -> None:
        self.notifications: list[str] = []

    def update(self, event: OrderStatusEvent) -> None:
        msg = (
            f"[{event.timestamp}] Уведомление клиенту {event.client_id}: "
            f"заказ {event.order_id} перешёл из '{event.old_status}' в '{event.new_status}'."
        )
        self.notifications.append(msg)
        print("  [Observer]", msg)
