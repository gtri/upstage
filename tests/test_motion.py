# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.

"""Tests for event-driven motion detection."""

from dataclasses import dataclass

import pytest

from upstage_des.actor import Actor
from upstage_des.base import EnvironmentContext, add_stage_variable
from upstage_des.data_types import CartesianLocation, GeodeticLocation
from upstage_des.geography import Spherical
from upstage_des.motion import (
    MotionManager,
    SensorProtocol,
)
from upstage_des.states import (
    CartesianLocationChangingState,
    GeodeticLocationChangingState,
    Trajectory,
)
from upstage_des.tasks import Task


@dataclass
class FakeDetectionModel:
    entry: float
    exit: float | None

    def trajectory_crossing_times(
        self,
        trajectory: Trajectory[CartesianLocation],
        target: object,
        radius: float,
        *,
        units: str,
        earth: object | None = None,
    ) -> tuple[float, float | None]:
        return self.entry, self.exit


class Sensor:
    def __init__(self) -> None:
        self.detections: list[tuple[Actor, float | None]] = []

    def on_detection(self, moving_actor: Actor, exit_time: float | None) -> None:
        self.detections.append((moving_actor, exit_time))


class InvalidSensor:
    pass


def test_sensor_protocol_is_runtime_checkable() -> None:
    assert isinstance(Sensor(), SensorProtocol)
    assert not isinstance(InvalidSensor(), SensorProtocol)


def test_motion_manager_rejects_invalid_sensor() -> None:
    with EnvironmentContext():
        add_stage_variable("stage_model", Spherical)
        manager = MotionManager.from_cartesian()
        try:
            manager.add_sensor(InvalidSensor(), target=CartesianLocation(0, 0), radius=1.0)
        except TypeError as error:
            assert str(error) == "sensor must implement SensorProtocol"
        else:
            raise AssertionError("Invalid sensor was accepted")


def test_motion_manager_schedules_entry_and_provides_exit_time() -> None:
    class Mover(Actor):
        position: CartesianLocation = CartesianLocationChangingState().create()

    with EnvironmentContext() as env:
        mover = Mover(name="mover", position=CartesianLocation(0, 0))
        sensor = Sensor()
        manager = MotionManager(model=FakeDetectionModel(2.0, 5.0))
        mover.activate_state(
            "position", task=Task(), speed=1.0, waypoints=[CartesianLocation(10, 0)]
        )
        manager._track(mover, sensor, target=CartesianLocation(10, 0), radius=1.0)
        env.run(until=1.0)
        assert sensor.detections == []
        env.run(until=2.001)
        assert sensor.detections == [(mover, 5.0)]


def test_motion_manager_supports_multiple_subscriptions_and_start_inside() -> None:
    class Mover(Actor):
        position: CartesianLocation = CartesianLocationChangingState().create()

    with EnvironmentContext() as env:
        mover = Mover(name="mover", position=CartesianLocation(0, 0))
        first = Sensor()
        second = Sensor()
        manager = MotionManager(model=FakeDetectionModel(0.0, None))
        mover.activate_state(
            "position", task=Task(), speed=1.0, waypoints=[CartesianLocation(10, 0)]
        )
        manager._track(mover, first, target=CartesianLocation(1, 0), radius=1.0)
        manager._track(mover, second, target=CartesianLocation(2, 0), radius=1.0)
        env.run(until=0.001)
        assert first.detections == [(mover, None)]
        assert second.detections == [(mover, None)]


def test_motion_manager_recomputes_after_new_activation() -> None:
    class Mover(Actor):
        position: CartesianLocation = CartesianLocationChangingState().create()

    with EnvironmentContext() as env:
        mover = Mover(name="mover", position=CartesianLocation(0, 0))
        sensor = Sensor()
        manager = MotionManager(model=FakeDetectionModel(1.0, 3.0))
        mover.activate_state(
            "position", task=Task(), speed=1.0, waypoints=[CartesianLocation(10, 0)]
        )
        manager._track(mover, sensor, target=CartesianLocation(1, 0), radius=1.0)
        env.run(until=1.001)
        assert sensor.detections == [(mover, 3.0)]


def test_registered_sensor_is_checked_when_motion_starts() -> None:
    class Mover(Actor):
        position: CartesianLocation = CartesianLocationChangingState().create()

    with EnvironmentContext() as env:
        mover = Mover(name="mover", position=CartesianLocation(0, 0))
        sensor = Sensor()
        manager = MotionManager(model=FakeDetectionModel(1.0, 4.0))
        manager.add_sensor(sensor, target=CartesianLocation(5, 0), radius=1.0)
        mover.activate_state(
            "position", task=Task(), speed=1.0, waypoints=[CartesianLocation(10, 0)]
        )
        env.run(until=1.001)
        assert sensor.detections == [(mover, 4.0)]


def test_sensor_added_after_motion_starts_is_checked() -> None:
    class Mover(Actor):
        position: CartesianLocation = CartesianLocationChangingState().create()

    with EnvironmentContext() as env:
        mover = Mover(name="mover", position=CartesianLocation(0, 0))
        sensor = Sensor()
        manager = MotionManager(model=FakeDetectionModel(1.0, 4.0))
        mover.activate_state(
            "position", task=Task(), speed=1.0, waypoints=[CartesianLocation(10, 0)]
        )
        manager.add_sensor(sensor, target=CartesianLocation(5, 0), radius=1.0)
        env.run(until=1.001)
        assert sensor.detections == [(mover, 4.0)]


def test_motion_manager_uses_stage_earth_model_for_geodetic_motion() -> None:
    class Mover(Actor):
        position: GeodeticLocation = GeodeticLocationChangingState().create()

    with EnvironmentContext() as env:
        add_stage_variable("stage_model", Spherical)
        start = GeodeticLocation(0.0, 0.0)
        destination = GeodeticLocation(0.0, 10.0)
        target = GeodeticLocation(0.0, 5.0)
        distance = Spherical.distance(start.latlon(), destination.latlon(), units="nmi")
        mover = Mover(name="mover", position=start)
        sensor = Sensor()
        manager = MotionManager.from_geodetic()
        manager.add_sensor(sensor, target=target, radius=60.0)

        mover.activate_state(
            "position",
            task=Task(),
            speed=distance / 10.0,
            waypoints=[destination],
        )
        env.run(until=4.1)

        assert len(sensor.detections) == 1
        assert sensor.detections[0][0] is mover
        assert sensor.detections[0][1] == pytest.approx(6.0, abs=0.05)
