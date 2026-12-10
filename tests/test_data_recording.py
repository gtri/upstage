"""Test custom data recording and actor data reporting."""

from dataclasses import dataclass

import pytest

import upstage_des.api as UP
from upstage_des.data_utils import (
    create_location_table,
    create_table,
    get_recorded_data,
    record_data,
)
from upstage_des.data_types import CartesianLocation, GeodeticLocation
from upstage_des.resources import SelfMonitoringStore


@dataclass
class Information:
    """A dataclass used to verify nested state reporting."""

    value: int
    amount: float


class RecordedActor(UP.Actor):
    """Actor containing the state types supported by the data utilities."""

    value: int = UP.State(recording=True).create()
    unrecorded: str = UP.State(recording=False).create()
    details: Information = UP.State(recording=True).create()
    measurements: dict[str, float] = UP.State(recording=True).create()
    static_value: float = UP.State(default=3.5, recording=False).create()
    store: SelfMonitoringStore = UP.ResourceState(default=SelfMonitoringStore).create()


class LocationActor(UP.Actor):
    """Actor with recorded Cartesian and geodetic location states."""

    position: CartesianLocation = UP.State(recording=True).create()


class GeodeticActor(UP.Actor):
    """Actor with a recorded geodetic location state."""

    position: GeodeticLocation = UP.State(recording=True).create()


def test_data_recorder_copy_behavior() -> None:
    """Recorded values retain the requested copy or reference semantics."""
    with UP.EnvironmentContext() as env:
        value = Information(1, 2.0)
        record_data(value, copy=True)
        record_data(value)

        value.value = 4
        env.run(until=2.0)

        data = get_recorded_data()

    assert data[0] == (0.0, Information(1, 2.0))
    assert data[0][1] is not value
    assert data[1] == (0.0, value)
    assert data[1][1] is value


def test_create_table_reports_actor_states() -> None:
    """The data utility reports recorded and optionally static actor states."""
    with UP.EnvironmentContext() as env:
        actor = RecordedActor(
            name="recorder",
            value=1,
            unrecorded="initial",
            details=Information(2, 2.5),
            measurements={"first": 1.0},
        )
        a_store = UP.SelfMonitoringContainer(env, init=3)

        actor.store.put("first")
        a_store.put(1.2)
        env.run(until=0.5)
        a_store.put(2.1)
        actor.store.put("second")
        env.run(until=1.0)
        actor.value = 2
        actor.details = Information(3, 4.5)
        actor.measurements = {"second": 2.0}

        table, columns = create_table()
        static_table, _ = create_table(save_static=True)

    assert columns == [
        "Entity Name",
        "Entity Type",
        "State Name",
        "Time",
        "Value",
        "Activation Status",
    ]

    assert ("recorder", "RecordedActor", "value", 0.0, 1, None) in table
    assert ("recorder", "RecordedActor", "value", 1.0, 2, None) in table
    assert ("recorder", "RecordedActor", "details.value", 0.0, 2, None) in table
    assert ("recorder", "RecordedActor", "details.amount", 1.0, 4.5, None) in table
    assert ("recorder", "RecordedActor", "measurements.first", 0.0, 1.0, None) in table
    assert ("recorder", "RecordedActor", "measurements.second", 1.0, 2.0, None) in table
    assert ("recorder", "RecordedActor", "store", 0.0, 0, None) in table
    assert ("recorder", "RecordedActor", "store", 0.0, 1, None) in table
    assert ("recorder", "RecordedActor", "store", 0.5, 2, None) in table

    assert not any(row[2] == "static_value" for row in table)
    assert ("recorder", "RecordedActor", "static_value", 0.0, 3.5, "Last Seen") in static_table


def test_location_table_reports_cartesian_locations() -> None:
    with UP.EnvironmentContext() as env:
        actor = LocationActor(name="mover", position=CartesianLocation(1.0, 2.0, 3.0))
        env.run(until=1.0)
        actor.position = CartesianLocation(4.0, 5.0, 6.0)

        table, columns = create_location_table()
        state_table, _ = create_table()

    assert columns == [
        "Entity Name",
        "Entity Type",
        "State Name",
        "Time",
        "X",
        "Y",
        "Z",
        "Activation Status",
    ]
    assert ("mover", "LocationActor", "position", 0.0, 1.0, 2.0, 3.0, None) in table
    assert ("mover", "LocationActor", "position", 1.0, 4.0, 5.0, 6.0, None) in table
    assert not any(row[2] == "position" for row in state_table)


def test_location_table_reports_geodetic_locations_in_degrees() -> None:
    with UP.EnvironmentContext() as env:
        actor = GeodeticActor(
            name="aircraft",
            position=GeodeticLocation(0.1, 0.2, 100.0, in_radians=True),
        )
        env.run(until=1.0)
        actor.position = GeodeticLocation(10.0, 20.0, 200.0)
        table, columns = create_location_table()

    assert columns[-4:] == ["Lat", "Lon", "Alt", "Activation Status"]
    assert table[0][4:7] == pytest.approx((5.729577951, 11.4591559, 100.0))
    assert table[1][4:7] == (10.0, 20.0, 200.0)


test_create_table_reports_actor_states()
