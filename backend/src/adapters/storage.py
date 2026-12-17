"""Storage interface plus local in-memory implementation.

The AWS adapters added on Day 4 must implement `PlanStore` so domain code does
not change when persistence moves to DynamoDB and S3.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import replace
from typing import Iterable

from domain.models import Guest, Plan, Table


class StorageError(RuntimeError):
    """Raised when a requested record does not exist."""


class PlanStore(ABC):
    @abstractmethod
    def save_csv(self, plan_id: str, filename: str, content: str) -> str: ...

    @abstractmethod
    def get_csv(self, plan_id: str, filename: str) -> str: ...

    @abstractmethod
    def save_guests(self, plan_id: str, guests: Iterable[Guest]) -> None: ...

    @abstractmethod
    def get_guests(self, plan_id: str) -> tuple[Guest, ...]: ...

    @abstractmethod
    def save_venue(self, venue_id: str, tables: Iterable[Table]) -> None: ...

    @abstractmethod
    def get_venue(self, venue_id: str) -> tuple[Table, ...]: ...

    @abstractmethod
    def save_plan(self, plan: Plan) -> None: ...

    @abstractmethod
    def get_plan(self, plan_id: str, version: int | None = None) -> Plan: ...

    @abstractmethod
    def list_plan_versions(self, plan_id: str) -> tuple[int, ...]: ...


class InMemoryPlanStore(PlanStore):
    """Deterministic local adapter for tests and pre-AWS development."""

    def __init__(self) -> None:
        self._csv: dict[tuple[str, str], str] = {}
        self._guests: dict[str, tuple[Guest, ...]] = {}
        self._venues: dict[str, tuple[Table, ...]] = {}
        self._plans: dict[tuple[str, int], Plan] = {}
        self._latest: dict[str, int] = {}

    def save_csv(self, plan_id: str, filename: str, content: str) -> str:
        key = (plan_id, filename)
        self._csv[key] = content
        return f"memory://uploads/{plan_id}/{filename}"

    def get_csv(self, plan_id: str, filename: str) -> str:
        try:
            return self._csv[(plan_id, filename)]
        except KeyError as exc:
            raise StorageError(f"No CSV stored for plan '{plan_id}' and file '{filename}'") from exc

    def save_guests(self, plan_id: str, guests: Iterable[Guest]) -> None:
        self._guests[plan_id] = tuple(guests)

    def get_guests(self, plan_id: str) -> tuple[Guest, ...]:
        if plan_id not in self._guests:
            raise StorageError(f"No guests stored for plan '{plan_id}'")
        return self._guests[plan_id]

    def save_venue(self, venue_id: str, tables: Iterable[Table]) -> None:
        self._venues[venue_id] = tuple(tables)

    def get_venue(self, venue_id: str) -> tuple[Table, ...]:
        if venue_id not in self._venues:
            raise StorageError(f"No venue stored with id '{venue_id}'")
        return self._venues[venue_id]

    def save_plan(self, plan: Plan) -> None:
        stored = replace(
            plan,
            guests=tuple(plan.guests),
            tables=tuple(plan.tables),
            assignments=dict(plan.assignments),
            explanations=dict(plan.explanations),
        )
        self._plans[(plan.plan_id, plan.version)] = stored
        current = self._latest.get(plan.plan_id, 0)
        if plan.version >= current:
            self._latest[plan.plan_id] = plan.version

    def get_plan(self, plan_id: str, version: int | None = None) -> Plan:
        if version is None:
            version = self._latest.get(plan_id)
            if version is None:
                raise StorageError(f"No plan stored with id '{plan_id}'")
        key = (plan_id, version)
        if key not in self._plans:
            raise StorageError(f"No plan stored for '{plan_id}' version {version}")
        stored = self._plans[key]
        return replace(
            stored,
            assignments=dict(stored.assignments),
            explanations=dict(stored.explanations),
        )

    def list_plan_versions(self, plan_id: str) -> tuple[int, ...]:
        versions = tuple(
            sorted(version for stored_plan_id, version in self._plans if stored_plan_id == plan_id)
        )
        if not versions:
            raise StorageError(f"No plan stored with id '{plan_id}'")
        return versions
