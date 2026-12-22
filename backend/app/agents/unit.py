"""Firefighting unit model with explicit state machine including depot refill."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple


class UnitStatus(str, Enum):
    AVAILABLE = "AVAILABLE"
    ASSIGNED = "ASSIGNED"
    MOVING = "MOVING"
    OPERATING = "OPERATING"
    COOLDOWN = "COOLDOWN"
    RETURNING_TO_DEPOT = "RETURNING_TO_DEPOT"
    REFILLING = "REFILLING"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass
class FirefightingUnit:
    unit_id: str
    position: Tuple[int, int]
    speed_m_per_step: float
    capacity: float
    cooldown_duration: int = 1
    refill_duration: int = 2
    remaining_resource: float = field(init=False)
    target: Optional[Tuple[int, int]] = None
    depot_target: Optional[Tuple[int, int]] = None
    action_mode: str = "suppress"  # "suppress" or "firebreak"
    path: List[Tuple[int, int]] = field(default_factory=list)
    status: UnitStatus = UnitStatus.AVAILABLE
    cooldown_remaining: int = 0
    refill_remaining: int = 0
    refill_count: int = 0
    firebreaks_built: int = 0
    total_distance_m: float = 0.0
    resource_consumed: float = 0.0
    cells_contained: int = 0
    steps_available: int = 0
    steps_moving: int = 0
    steps_operating: int = 0
    steps_cooldown: int = 0
    steps_refilling: int = 0
    steps_unavailable: int = 0

    def __post_init__(self) -> None:
        if self.speed_m_per_step <= 0:
            raise ValueError("Unit speed must be positive")
        if self.capacity < 0:
            raise ValueError("Unit capacity cannot be negative")
        self.remaining_resource = float(self.capacity)

    @property
    def is_available(self) -> bool:
        return (
            self.status == UnitStatus.AVAILABLE
            and self.remaining_resource > 0.0
        )

    @property
    def can_be_reassigned(self) -> bool:
        return (
            self.status in {UnitStatus.AVAILABLE, UnitStatus.ASSIGNED, UnitStatus.MOVING}
            and self.remaining_resource > 0.0
        )

    def needs_refill(self, threshold_ratio: float = 0.10) -> bool:
        if self.capacity <= 0.0:
            return False
        return (self.remaining_resource / self.capacity) <= threshold_ratio

    def assign(
        self,
        target: Tuple[int, int],
        path: List[Tuple[int, int]] | None = None,
        action_mode: str = "suppress",
    ) -> None:
        if self.status == UnitStatus.UNAVAILABLE:
            raise ValueError(f"Cannot assign unavailable unit {self.unit_id}")
        if self.remaining_resource <= 0.0:
            raise ValueError(f"Cannot assign depleted unit {self.unit_id}")
        self.target = (int(target[0]), int(target[1]))
        self.depot_target = None
        self.action_mode = action_mode
        self.path = list(path) if path is not None else []
        self.status = UnitStatus.ASSIGNED

    def send_to_depot(self, depot: Tuple[int, int], path: List[Tuple[int, int]]) -> None:
        if self.status == UnitStatus.UNAVAILABLE:
            return
        self.target = (int(depot[0]), int(depot[1]))
        self.depot_target = (int(depot[0]), int(depot[1]))
        self.action_mode = "refill"
        self.path = list(path)
        self.status = UnitStatus.RETURNING_TO_DEPOT

    def begin_refill(self) -> None:
        self.path = []
        self.target = self.depot_target
        self.status = UnitStatus.REFILLING
        self.refill_remaining = self.refill_duration

    def tick_refill(self) -> bool:
        """Advance refill timer. Returns True when refill completes."""
        if self.status != UnitStatus.REFILLING:
            return False
        self.refill_remaining -= 1
        if self.refill_remaining <= 0:
            self.refill_remaining = 0
            self.remaining_resource = float(self.capacity)
            self.refill_count += 1
            self.target = None
            self.depot_target = None
            self.action_mode = "suppress"
            self.status = UnitStatus.AVAILABLE
            return True
        return False

    def release(self, enter_cooldown: bool = False) -> None:
        self.target = None
        self.depot_target = None
        self.action_mode = "suppress"
        self.path = []
        if self.status == UnitStatus.UNAVAILABLE:
            return
        if enter_cooldown and self.cooldown_duration > 0:
            self.status = UnitStatus.COOLDOWN
            self.cooldown_remaining = self.cooldown_duration
        else:
            self.status = UnitStatus.AVAILABLE

    def consume_resource(self, amount: float) -> float:
        used = min(self.remaining_resource, max(0.0, float(amount)))
        self.remaining_resource = max(0.0, self.remaining_resource - used)
        self.resource_consumed += used
        return used

    def record_step_status(self) -> None:
        if self.status == UnitStatus.AVAILABLE:
            self.steps_available += 1
        elif self.status in {UnitStatus.ASSIGNED, UnitStatus.MOVING, UnitStatus.RETURNING_TO_DEPOT}:
            self.steps_moving += 1
        elif self.status == UnitStatus.OPERATING:
            self.steps_operating += 1
        elif self.status == UnitStatus.COOLDOWN:
            self.steps_cooldown += 1
        elif self.status == UnitStatus.REFILLING:
            self.steps_refilling += 1
        elif self.status == UnitStatus.UNAVAILABLE:
            self.steps_unavailable += 1

    def tick_cooldown(self) -> None:
        if self.status == UnitStatus.COOLDOWN:
            self.cooldown_remaining -= 1
            if self.cooldown_remaining <= 0:
                self.cooldown_remaining = 0
                self.status = UnitStatus.AVAILABLE

    def mark_unavailable(self) -> None:
        self.target = None
        self.depot_target = None
        self.path = []
        self.status = UnitStatus.UNAVAILABLE

    def to_dict(self) -> Dict[str, object]:
        return {
            "id": self.unit_id,
            "position": [self.position[0], self.position[1]],
            "status": self.status.value,
            "action_mode": self.action_mode,
            "target": [self.target[0], self.target[1]] if self.target else None,
            "path": [[p[0], p[1]] for p in self.path],
            "remaining_resource": round(self.remaining_resource, 2),
            "capacity": round(self.capacity, 2),
            "resource_consumed": round(self.resource_consumed, 2),
            "total_distance_m": round(self.total_distance_m, 1),
            "cells_contained": self.cells_contained,
            "firebreaks_built": self.firebreaks_built,
            "refill_count": self.refill_count,
            "cooldown_remaining": self.cooldown_remaining,
            "refill_remaining": self.refill_remaining,
        }
