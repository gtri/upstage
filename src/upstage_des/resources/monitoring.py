# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.
"""Stores that monitor/record their items over time."""

from collections import deque
from collections.abc import Callable
from typing import Any

from simpy import Container, Environment, Event, FilterStore, Store
from simpy.resources.container import ContainerGet, ContainerPut
from simpy.resources.store import FilterStoreGet, StoreGet, StorePut

from upstage_des.base import SPECIAL_CONTEXT_VAR, UpstageBase

from .sorted import SortedFilterStore, SortedFilterStoreGet

__all__ = (
    "SelfMonitoringStore",
    "SelfMonitoringFilterStore",
    "SelfMonitoringContainer",
    "SelfMonitoringSortedFilterStore",
)

RECORDER_FUNC = Callable[[list[Any]], int]


class MonitoringMixin(UpstageBase):
    """Base class for matching Monitored types."""

    name: str | None
    _quantities: deque[tuple[float, Any]]

    def _add_special_group(self) -> None:
        """Add self the the monitored context group.

        Called by the UpstageBase on group inits.
        """
        ans = SPECIAL_CONTEXT_VAR.get().monitored
        if self in ans:
            return
        ans.append(self)


class SelfMonitoringStore(
    Store,
    MonitoringMixin,
):
    """A self-monitoring version of the SimPy Store."""

    def __init__(
        self,
        env: Environment,
        capacity: float | int = float("inf"),
        item_func: RECORDER_FUNC | None = None,
        name: str | None = None,
    ) -> None:
        """A monitoring version of the SimPy Store.

        Since Stores contain a list of objects, recording the mutable list is replaced
        by recording the length of the list by default. Otherwise, input the item_func
        to take the store items and return a recordable value.

        Args:
            env (Environment): SimpyEnvironment.
            capacity (float | int, optional): Capacity of the store. Defaults to float("inf").
            item_func (RECORDER_FUNC | None, optional): Function to create recorded values.
                Defaults to None.
            name (str, optional): The name of the store, if it doesn't exist as a state.
                Defaults to None.
        """
        super().__init__(env=env, capacity=capacity)
        self.name = name
        self.item_func = item_func if item_func is not None else len
        self._quantities = deque([(self._env.now, self.item_func(self.items))])
        self._add_special_group()

    def _record(self, call: str) -> None:
        v = self.item_func(self.items)
        if v != self._quantities[-1][1] or call == "environment":
            self._quantities.append((self._env.now, v))

    def _trigger_put(self, event: Event) -> None:  # type: ignore [override]
        super()._trigger_put(event)
        self._record("put")

    def _trigger_get(self, event: Event) -> None:  # type: ignore [override]
        super()._trigger_get(event)
        self._record("get")

    def _do_put(self, event: StorePut) -> None:
        super()._do_put(event)
        if event.triggered:
            self._record("put")
        return None

    def _do_get(self, event: StoreGet) -> None:
        super()._do_get(event)
        if event.triggered:
            self._record("get")
        return None


class SelfMonitoringFilterStore(
    FilterStore,
    MonitoringMixin,
):
    """A self-monitoring version of the SimPy FilterStore."""

    def __init__(
        self,
        env: Environment,
        capacity: float | int = float("inf"),
        item_func: RECORDER_FUNC | None = None,
        name: str | None = None,
    ) -> None:
        """A monitoring version of the SimPy FilterStore.

        Since Stores contain a list of objects, recording the mutable list is replaced
        by recording the length of the list by default. Otherwise, input the item_func
        to take the store items and return a recordable value.

        Args:
            env (Environment): SimpyEnvironment.
            capacity (float | int, optional): Capacity of the store. Defaults to float("inf").
            item_func (RECORDER_FUNC | None, optional): Function to create recorded values.
                Defaults to None.
            name (str, optional): The name of the store, if it doesn't exist as a state.
                Defaults to None.
        """
        super().__init__(env=env, capacity=capacity)
        self.name = name
        self.item_func = item_func if item_func is not None else len
        self._quantities = deque([(self._env.now, self.item_func(self.items))])
        self._add_special_group()

    def _record(self, call: str) -> None:
        v = self.item_func(self.items)
        if v != self._quantities[-1][1] or call == "environment":
            self._quantities.append((self._env.now, v))

    def _trigger_put(self, event: Event) -> None:  # type: ignore [override]
        super()._trigger_put(event)
        self._record("put")

    def _trigger_get(self, event: Event) -> None:  # type: ignore [override]
        super()._trigger_get(event)
        self._record("get")

    def _do_put(self, event: StorePut) -> None:
        super()._do_put(event)
        if event.triggered:
            self._record("put")

    def _do_get(self, event: FilterStoreGet) -> bool | None:  # type: ignore [override]
        ans = super()._do_get(event)
        if event.triggered:
            self._record("get")
        return ans


class SelfMonitoringContainer(Container, MonitoringMixin):
    """A self-monitoring version of the SimPy Container."""

    def __init__(
        self,
        env: Environment,
        capacity: float = float("inf"),
        init: float = 0.0,
        name: str | None = None,
    ) -> None:
        """A monitoring version of a SimPy container.

        Args:
            env (Environment): SimPy environment.
            capacity (float, optional): Capacity of the container. Defaults to float("inf").
            init (float, optional): Initial amount. Defaults to 0.0.
            name (str, optional): The name of the store, if it doesn't exist as a state.
                Defaults to None.
        """
        super().__init__(env=env, capacity=capacity, init=init)
        self.name = name
        self._quantities: deque[tuple[float, float]] = deque([(self._env.now, self._level)])
        self._add_special_group()

    def _record(self) -> None:
        reading = (self._env.now, self._level)
        if reading != self._quantities[-1]:
            self._quantities.append(reading)

    def _trigger_put(self, event: Event) -> None:  # type: ignore [override]
        super()._trigger_put(event)
        self._record()

    def _trigger_get(self, event: Event) -> None:  # type: ignore [override]
        super()._trigger_get(event)
        self._record()

    def _do_put(self, event: ContainerPut) -> bool | None:
        ans = super()._do_put(event)
        if event.triggered:
            self._record()
        return ans

    def _do_get(self, event: ContainerGet) -> bool | None:
        ans = super()._do_get(event)
        if event.triggered:
            self._record()
        return ans


class SelfMonitoringSortedFilterStore(SortedFilterStore, SelfMonitoringStore):
    """A self-monitoring version of the SortedFilterStore."""

    def _do_get(self, event: SortedFilterStoreGet) -> bool:  # type: ignore [override]
        ans = super()._do_get(event)
        if event.triggered:
            self._record("get")
        return ans
