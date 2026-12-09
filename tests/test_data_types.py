# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

from dataclasses import FrozenInstanceError
from math import radians, sqrt

import pytest

from upstage_des.api import EnvironmentContext, add_stage_variable
from upstage_des.units import unit_convert
from upstage_des.data_types import (
    CartesianLocation,
    CartesianLocationData,
    GeodeticLocation,
    GeodeticLocationData,
    Location,
)
from upstage_des.geography import Spherical


def _set_geo_stage() -> None:
    add_stage_variable("stage_model", Spherical)


def test_location_base_is_abstract_by_behavior() -> None:
    with EnvironmentContext():
        location = Location()
        with pytest.raises(NotImplementedError):
            location - 1
        with pytest.raises(NotImplementedError):
            location.copy()
        with pytest.raises(NotImplementedError):
            location._key()
        assert repr(location) == "Location()"


def test_cartesian_location_is_immutable_and_distance_aware() -> None:
    with EnvironmentContext():
        _set_geo_stage()
        first = CartesianLocation(10.0, 10.0)
        second = CartesianLocation(1.0, 2.0, 3.0)
        assert first - second == pytest.approx(sqrt(9**2 + 8**2 + 3**2))
        assert first[0] == 10.0
        with pytest.raises(ValueError):
            first[3]
        with pytest.raises(FrozenInstanceError):
            first.x = 4.0
        assert CartesianLocation(1, 2, 3) == CartesianLocation(1, 2, 3.000000001)
        assert first.copy() == first
        assert repr(first).startswith("CartesianLocation(")
        with pytest.raises(ValueError):
            first - GeodeticLocation(1.0, 2.0)
        with pytest.raises(ValueError):
            first == object()


def test_cartesian_altitude_units_and_data_round_trip() -> None:
    with EnvironmentContext():
        _set_geo_stage()
        data = CartesianLocationData(1.0, 2.0, 3.0, use_altitude_units=True)
        location = data.make_location()
        assert location.use_altitude_units
        assert data == CartesianLocationData(1.0, 2.0, 3.0, use_altitude_units=True)
        with pytest.raises(ValueError):
            data == object()
        expected_altitude = unit_convert(3.0, "ft", "nmi")
        assert data.make_location()._to_tuple() == pytest.approx((1.0, 2.0, expected_altitude))


def test_geodetic_conversion_comparison_and_distances() -> None:
    with EnvironmentContext():
        _set_geo_stage()
        location = GeodeticLocation(33.0, -86.0, 1000.0)
        with pytest.raises(FrozenInstanceError):
            location.alt = 5000.0
        radians_location = location.to_radians()
        assert radians_location.lat == pytest.approx(radians(location.lat))
        assert radians_location == location
        assert location[2] == 1000.0
        assert location.dist_with_altitude(GeodeticLocation(33.0, -86.0, 2000.0)) > 0
        assert location.straight_line_distance(location) == pytest.approx(0)
        assert location.to_degrees() is location
        assert radians_location.to_radians() is radians_location
        assert location.copy() == location
        with pytest.raises(IndexError):
            location[3]
        with pytest.raises(ValueError):
            location - CartesianLocation(1.0, 2.0)
        with pytest.raises(ValueError):
            location == object()
        with pytest.raises(TypeError):
            location.straight_line_distance(CartesianLocation(1.0, 2.0))


def test_geodetic_data_is_environment_independent() -> None:
    data = GeodeticLocationData(radians(13.0), radians(12.1), 11.2, in_radians=True)
    degrees_data = GeodeticLocationData(13.0, 12.1, 11.2)
    assert data == degrees_data
    assert data.latlon() == pytest.approx((13.0, 12.1))
    with EnvironmentContext():
        _set_geo_stage()
        assert data.make_location() == degrees_data.make_location()
    with pytest.raises(ValueError):
        data == object()
