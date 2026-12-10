# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.

"""Tests for event-driven motion detection."""

from dataclasses import dataclass

from upstage_des.actor import Actor
from upstage_des.base import EnvironmentContext
from upstage_des.data_types import CartesianLocation
from upstage_des.motion import MotionManager, SensorProtocol
from upstage_des.states import CartesianLocationChangingState, Trajectory
from upstage_des.tasks import Task


@dataclass
class FakeDetectionModel:
    entry: float
    exit: float | None

    def crossing_times(
        self,
        trajectory: Trajectory[CartesianLocation],
        target: object,
        radius: float,
        *,
        stage: object,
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
        manager = MotionManager()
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
