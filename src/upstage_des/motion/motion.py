# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.

"""Event-driven detection of moving actors around static locations."""

from dataclasses import dataclass
from typing import Any, Protocol, cast, runtime_checkable

import simpy as SIM

from upstage_des.base import get_env, get_stage, get_stage_variable
from upstage_des.states import Trajectory


class DetectionModel(Protocol):
    """Calculate entry and exit times for a trajectory and static target."""

    def crossing_times(
        self,
        trajectory: Trajectory[Any],
        target: Any,
        radius: float,
        *,
        stage: Any,
    ) -> tuple[float, float | None]:
        """Return absolute entry and optional exit times."""


@runtime_checkable
class SensorProtocol(Protocol):
    """Interface required by sensors registered with the motion manager."""

    def on_detection(self, moving_actor: Any, exit_time: float | None) -> None:
        """Handle a moving actor entering detection range.

        Args:
            moving_actor: The actor that entered the sensor's range.
            exit_time: The predicted absolute simulation time when the actor
                will leave range, or ``None`` if it is not expected to leave.
        """


class EarthDetectionModel:
    """Delegate crossing calculations to the configured stage Earth model."""

    def crossing_times(
        self,
        trajectory: Trajectory[Any],
        target: Any,
        radius: float,
        *,
        stage: Any,
    ) -> tuple[float, float | None]:
        """Return crossing times from the configured Earth model."""
        earth = get_stage_variable("stage_model")
        method = getattr(earth, "trajectory_crossing_times", None)
        if method is None:
            raise NotImplementedError(
                "The stage Earth model must implement trajectory_crossing_times()."
            )
        return cast(
            tuple[float, float | None],
            method(trajectory, target, radius, units=stage.distance_units),
        )


@dataclass
class _Subscription:
    sensor: Any
    target: Any
    radius: float
    model: DetectionModel
    process: SIM.Process | None = None
    generation: int = 0


@dataclass
class _Sensor:
    """A registered sensor and its static detection geometry."""

    sensor: Any
    target: Any
    radius: float
    model: DetectionModel


class MotionManager:
    """Notify sensors when moving actors enter their detection ranges.

    Register sensors with ``add_sensor(sensor, target, radius)``. Each sensor
    must implement ``on_detection(moving_actor, exit_time)``.
    """

    def __init__(self, *, model: DetectionModel | None = None) -> None:
        """Create a manager using the stage Earth detection model by default."""
        self.env = get_env()
        self.stage = get_stage()
        self.model = model or EarthDetectionModel()
        self._subscriptions: dict[Any, list[_Subscription]] = {}
        self._sensors: list[_Sensor] = []
        self._moving_actors: set[Any] = set()
        self.stage.managers["motion_manager"] = self

    def _cancel(self, subscription: _Subscription) -> None:
        subscription.generation += 1
        if subscription.process is not None and subscription.process.is_alive:
            subscription.process.interrupt("trajectory changed")
        subscription.process = None

    def _notify_at_entry(
        self,
        moving_actor: Any,
        subscription: _Subscription,
        entry: float,
        exit_time: float | None,
        generation: int,
    ) -> Any:
        try:
            yield self.env.timeout(max(0.0, entry - self.env.now))
            if generation == subscription.generation:
                subscription.sensor.on_detection(moving_actor, exit_time)
                subscription.process = None
        except SIM.Interrupt:
            return

    def _schedule(self, moving_actor: Any, subscription: _Subscription) -> None:
        self._cancel(subscription)
        trajectory = moving_actor.get_trajectory()
        if trajectory is None:
            return
        entry, exit_time = subscription.model.crossing_times(
            trajectory, subscription.target, subscription.radius, stage=self.stage
        )
        generation = subscription.generation
        subscription.process = self.env.process(
            self._notify_at_entry(moving_actor, subscription, entry, exit_time, generation)
        )

    def _add_subscription(self, moving_actor: Any, sensor: _Sensor) -> None:
        subscriptions = self._subscriptions.setdefault(moving_actor, [])
        for subscription in subscriptions:
            if subscription.sensor is sensor.sensor:
                return
        subscription = _Subscription(sensor.sensor, sensor.target, sensor.radius, sensor.model)
        subscriptions.append(subscription)
        self._schedule(moving_actor, subscription)

    def add_sensor(
        self,
        sensor: Any,
        target: Any,
        radius: float,
        *,
        model: DetectionModel | None = None,
    ) -> None:
        """Register a sensor for comparison with every moving actor.

        ``target`` is the sensor's static location and ``radius`` is expressed
        in the stage distance units. The sensor must implement
        ``on_detection(moving_actor, exit_time)``.
        """
        if not isinstance(sensor, SensorProtocol):
            raise TypeError("sensor must implement SensorProtocol")
        if any(item.sensor is sensor for item in self._sensors):
            raise ValueError("sensor is already registered")
        registered = _Sensor(sensor, target, radius, model or self.model)
        self._sensors.append(registered)
        for moving_actor in self._moving_actors:
            self._add_subscription(moving_actor, registered)

    def _untrack(self, moving_actor: Any, sensor: Any | None = None) -> None:
        """Remove subscriptions for an actor, optionally limited to a sensor."""
        subscriptions = self._subscriptions.get(moving_actor, [])
        kept = []
        for subscription in subscriptions:
            if sensor is None or subscription.sensor is sensor:
                self._cancel(subscription)
            else:
                kept.append(subscription)
        if kept:
            self._subscriptions[moving_actor] = kept
        else:
            self._subscriptions.pop(moving_actor, None)

    def remove_sensor(self, sensor: Any) -> None:
        """Remove a sensor and cancel its pending detection notifications."""
        self._sensors = [item for item in self._sensors if item.sensor is not sensor]
        for moving_actor in list(self._subscriptions):
            self._untrack(moving_actor, sensor)

    def _track(
        self,
        moving_actor: Any,
        sensor: Any,
        target: Any,
        radius: float,
        *,
        model: DetectionModel | None = None,
    ) -> None:
        """Track one moving actor against one static target."""
        if not isinstance(sensor, SensorProtocol):
            raise TypeError("sensor must implement SensorProtocol")
        registered = _Sensor(sensor, target, radius, model or self.model)
        self._moving_actors.add(moving_actor)
        self._add_subscription(moving_actor, registered)

    def trajectory_changed(self, moving_actor: Any) -> None:
        """Recompute pending entry notifications after a trajectory change."""
        self._moving_actors.add(moving_actor)
        for sensor in self._sensors:
            self._add_subscription(moving_actor, sensor)
        for subscription in self._subscriptions.get(moving_actor, []):
            self._schedule(moving_actor, subscription)


__all__ = ("DetectionModel", "SensorProtocol", "EarthDetectionModel", "MotionManager")
