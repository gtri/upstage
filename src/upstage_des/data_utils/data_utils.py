# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.

"""Utilities for gathering all recorded simulation data."""

from collections.abc import Iterable
from dataclasses import asdict, is_dataclass
from typing import Any, cast

from upstage_des.actor import Actor
from upstage_des.base import UpstageBase
from upstage_des.data_types import CartesianLocation, GeodeticLocation
from upstage_des.states import _ActiveState

STATIC_STATE = "Last Seen"

STATE_DATA_ROW = tuple[str, str, str, float, Any, str | None]
LOCATION_DATA_ROW = tuple[str, str, str, float, float, float, float, str | None]
COLUMN_NAMES = ["Entity Name", "Entity Type", "State Name", "Time"]
ACTIVATION_STATUS_COL = "Activation Status"


def _state_history_to_table(
    actor_name: str,
    actor_kind: str,
    state_name: str,
    is_active: bool,
    hist: Iterable[tuple[float, Any] | tuple[float, Any, Any]],
) -> list[STATE_DATA_ROW]:
    """Create a state history table from an actor.

    The final entry is a way to flag if a variable is becoming active or not.

    Args:
        actor_name (str): Actor name
        actor_kind (str): Actor kind
        state_name (str): State name
        is_active (bool): If the state is an active type
        hist (list[tuple[float, Any]]): History from _quantities or _state_histories

    Returns:
        list[STATE_DATA_ROW]: A long-form data table of state data.
    """
    data: list[STATE_DATA_ROW] = []
    active_value = "inactive" if is_active else None
    for time, value, *_ in hist:
        if isinstance(value, _ActiveState):
            row = data.pop(-1)
            rows = [tuple(list(row[:-1]) + [value.name])]
            active_value = "active" if value.name == "activating" else "inactive"
        elif is_dataclass(value) and not isinstance(value, type):
            rows = [
                (actor_name, actor_kind, f"{state_name}.{k}", time, v, active_value)
                for k, v in asdict(value).items()
            ]
        elif isinstance(value, dict):
            rows = [
                (actor_name, actor_kind, f"{state_name}.{k}", time, v, active_value)
                for k, v in value.items()
            ]
        else:
            rows = [(actor_name, actor_kind, state_name, time, value, active_value)]
        data.extend(rows)
    return data


def _actor_state_data(
    actor: Actor,
    skip_locations: bool = True,
    save_static: bool = False,
) -> tuple[list[STATE_DATA_ROW], list[Any]]:
    """Gather actor recorded data.

    Args:
        actor (Actor): The actor.
        skip_locations (bool, optional): If location states should be ignored.
            Defaults to True.
        save_static (bool, optional): If non-recording states are saved.
            Defaults to False.

    Returns:
        list[STATE_INFO]: List of state information
        list[Any]: List of monitoring objects to ignore in a global search.
    """
    data: list[STATE_DATA_ROW] = []
    resources: list[Any] = []
    name, kind = actor.name, actor.__class__.__name__

    for state_name, state in actor.__model_fields__.items():
        _value = getattr(actor, state_name)
        if skip_locations and isinstance(_value, (CartesianLocation, GeodeticLocation)):
            continue
        is_active = isinstance(state, _ActiveState)
        if state_name in actor._state_histories:
            data.extend(
                _state_history_to_table(
                    name, kind, state_name, is_active, actor._state_histories[state_name]
                )
            )
        elif hasattr(_value, "_quantities"):
            resources.append(_value)
            data.extend(_state_history_to_table(name, kind, state_name, False, _value._quantities))
        elif save_static:
            the_value = getattr(actor, state_name)
            data.append((name, kind, state_name, 0.0, the_value, STATIC_STATE))

    return data, resources


def _actor_location_data(actor: Actor) -> tuple[list[LOCATION_DATA_ROW], list[str]]:
    """Return recorded Cartesian or geodetic location values for an actor."""
    data: list[LOCATION_DATA_ROW] = []
    coordinate_kinds: set[str] = set()
    for state_name, history in actor._state_histories.items():
        active_value: str | None = (
            "inactive" if isinstance(actor.__model_fields__.get(state_name), _ActiveState) else None
        )
        for entry in history:
            time, value, *extra = entry
            if isinstance(value, str) and value.upper() in {"ACTIVATING", "DEACTIVATING"}:
                active_value = "active" if value.upper() == "ACTIVATING" else "inactive"
                continue
            if extra and isinstance(extra[0], str):
                marker = extra[0].upper()
                if marker in {"ACTIVATING", "DEACTIVATING"}:
                    active_value = "active" if marker == "ACTIVATING" else "inactive"
            if isinstance(value, GeodeticLocation):
                coordinate_kinds.add("geodetic")
                row = (
                    actor.name,
                    actor.__class__.__name__,
                    state_name,
                    time,
                    value.to_degrees().lat,
                    value.to_degrees().lon,
                    value.alt,
                    active_value,
                )
            elif isinstance(value, CartesianLocation):
                coordinate_kinds.add("cartesian")
                row = (
                    actor.name,
                    actor.__class__.__name__,
                    state_name,
                    time,
                    value.x,
                    value.y,
                    value.z,
                    active_value,
                )
            else:
                continue
            data.append(cast(LOCATION_DATA_ROW, row))

    if len(coordinate_kinds) > 1:
        raise ValueError("Location table cannot contain both Cartesian and geodetic locations")
    columns = ["Lat", "Lon", "Alt"] if "geodetic" in coordinate_kinds else ["X", "Y", "Z"]
    return data, columns


def create_table(
    save_static: bool = False, *, skip_locations: bool = True
) -> tuple[list[STATE_DATA_ROW], list[str]]:
    """Create a data table of everything UPSTAGE has recorded.

    This uses the current environment context.

    The data columns are:
        Time, Entity Name, Entity Type, State Name, State Value

    For SelfMonitoring<> resources that are not part of an actor, the name
    is pulled from the name entry to the resource. The Entity Type is the
    class name, and the State Name is "Resource State".

    Usage:

    >>> import pandas as pd
    >>> with UP.EnvironmentContext() as env:
    >>>     ...
    >>>     env.run()
    >>>     table, cols = create_table()
    >>>     df = pd.DataFrame(table, cols)

    Args:
        skip_locations (bool, optional): If location states should be ignored.
            Defaults to True.
        save_static (bool, optional): If non-recording states are saved.
            Defaults to False.

    Returns:
        list[STATE_DATA_ROW]: Data table
        list[str]]: Column names.
    """
    _base = UpstageBase()
    data: list[tuple[Any, ...]] = []
    seen_resources: list[Any] = []
    for actor in _base.get_actors():
        name = actor.name
        kind = actor.__class__.__name__
        _data, _resources = _actor_state_data(
            actor, skip_locations=skip_locations, save_static=save_static
        )
        seen_resources.extend(_resources)
        data.extend(_data)

    for monitoring in _base.get_monitored():
        if monitoring in seen_resources:
            continue
        name = f"{monitoring.name}"
        kind = f"{monitoring.__class__.__name__}"
        rows = [(name, kind, "Resource", t, value, None) for t, value in monitoring._quantities]
        data.extend(rows)

    colnames = COLUMN_NAMES + ["Value", ACTIVATION_STATUS_COL]
    return data, colnames


def create_location_table() -> tuple[list[LOCATION_DATA_ROW], list[str]]:
    """Create a table containing all recorded actor locations.

    The coordinate columns are ``X, Y, Z`` for Cartesian locations or
    ``Lat, Lon, Alt`` for geodetic locations.  A table cannot combine both
    coordinate systems.
    """
    base = UpstageBase()
    data: list[LOCATION_DATA_ROW] = []
    coordinate_columns: list[str] | None = None
    for actor in base.get_actors():
        actor_data, actor_columns = _actor_location_data(actor)
        if actor_data:
            if coordinate_columns is None:
                coordinate_columns = actor_columns
            elif coordinate_columns != actor_columns:
                raise ValueError(
                    "Location table cannot contain both Cartesian and geodetic locations"
                )
            data.extend(actor_data)
    columns = coordinate_columns or ["X", "Y", "Z"]
    return data, COLUMN_NAMES + columns + [ACTIVATION_STATUS_COL]
