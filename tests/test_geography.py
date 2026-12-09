# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

from math import radians

import pytest

from upstage_des.geography import Spherical, WGS84, get_intersection_locations
from upstage_des.geography.conversions import SphericalConversions, WGS84Conversions
from upstage_des.geography.geo_types import _convert_geo


ATLANTA = (33.7490, -84.3880)
NASHVILLE = (36.1627, -86.7816)


@pytest.mark.parametrize("earth", [Spherical, WGS84])
def test_distance_bearing_and_inverse(earth: type[Spherical]) -> None:
    distance, bearing = earth.distance_and_bearing(ATLANTA, NASHVILLE, units="km")
    assert distance > 300
    assert 0 <= bearing < 360
    destination = earth.point_from_bearing_dist(ATLANTA, bearing, distance, "km")
    assert earth.distance(destination, NASHVILLE, "m") < 10


@pytest.mark.parametrize("conversion", [SphericalConversions, WGS84Conversions])
def test_ecef_conversion_round_trip(conversion: type[SphericalConversions]) -> None:
    locations = [(0.0, 0.0, 0.0), (45.0, -120.0, 1234.5), (-80.0, 179.0, -50.0)]
    result = conversion.ecef2lla(conversion.lla2ecef(locations))
    for actual, expected in zip(result, locations):
        assert actual == pytest.approx(expected, abs=1e-6)


def test_spherical_interpolation_handles_coincident_points() -> None:
    assert Spherical.geo_linspace(ATLANTA, ATLANTA, 4) == [ATLANTA] * 5


@pytest.mark.parametrize("method", [Spherical.geo_linspace, WGS84.geo_linspace])
def test_interpolation_rejects_invalid_segment_count(method: object) -> None:
    with pytest.raises(ValueError):
        method(ATLANTA, NASHVILLE, 1)  # type: ignore[operator]


def test_geo_point_protocol_and_invalid_point() -> None:
    class Location:
        def latlon(self) -> tuple[float, float]:
            return ATLANTA

    assert Spherical.distance(Location(), ATLANTA) == pytest.approx(0)
    with pytest.raises(ValueError):
        _convert_geo((1.0, 2.0, 3.0))  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        _convert_geo(object())  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        _convert_geo(type("BadPoint", (), {"latlon": lambda self: (1.0,)})())


def test_spherical_edge_cases_and_derived_paths() -> None:
    earth = Spherical
    assert earth.distance(ATLANTA, ATLANTA, "m") == pytest.approx(0)
    assert earth.point_along(ATLANTA, NASHVILLE, 0.0) == pytest.approx(ATLANTA)
    assert earth.point_along(ATLANTA, NASHVILLE, 1.0) == pytest.approx(NASHVILLE)
    with pytest.raises(ValueError):
        earth.point_along(ATLANTA, NASHVILLE, 1.1)
    with pytest.raises(ValueError):
        earth.geo_circle(ATLANTA, 1.0, num_points=0)
    assert len(earth.geo_circle(ATLANTA, 10.0, "km", 4)) == 5
    assert earth.cross_track_distance(ATLANTA, NASHVILLE, (35.0, -85.5), "km") >= 0
    cross = earth.cross_track_point(ATLANTA, NASHVILLE, (35.0, -85.5))
    assert earth.cross_track_distance(ATLANTA, NASHVILLE, cross, "m") < 1
    assert len(earth.ecef_linspace(ATLANTA, NASHVILLE, 0.0, 1000.0, 3)) == 4
    ecef, lla = earth.ecef_and_geo_linspace(ATLANTA, NASHVILLE, 0.0, 1000.0, 3)
    assert len(ecef) == len(lla) == 4


def test_wgs84_derived_paths() -> None:
    assert WGS84.geo_linspace(ATLANTA, NASHVILLE, 3)[0] == pytest.approx(ATLANTA)
    assert len(WGS84.geo_circle(ATLANTA, 10.0, "km", 4)) == 5
    ecef, lla = WGS84.ecef_and_geo_linspace(ATLANTA, NASHVILLE, 0.0, 1000.0, 3)
    assert len(ecef) == len(lla) == 4


def test_spherical_interpolation_rejects_antipodal_points() -> None:
    with pytest.raises(ValueError, match="antipodal"):
        Spherical.geo_linspace((0.0, 0.0), (0.0, 180.0), 3)


def test_conversion_radian_and_polar_paths() -> None:
    point = (radians(45.0), radians(-120.0), 123.0)
    ecef = SphericalConversions.lla2ecef([point], input_in_radians=True)
    assert SphericalConversions.ecef2lla(ecef, radians_out=True)[0] == pytest.approx(point)
    polar = SphericalConversions.lla2ecef([(90.0, 0.0, 10.0)])[0]
    assert SphericalConversions.ecef2lla([polar])[0] == pytest.approx((90.0, 0.0, 10.0))


def test_wgs84_zero_and_nonconvergent_limits() -> None:
    assert WGS84.distance_and_bearing(ATLANTA, ATLANTA) == (0.0, 0.0)
    with pytest.raises(ValueError, match="converge"):
        WGS84.distance_and_bearing(ATLANTA, NASHVILLE, max_iter=0)
    with pytest.raises(ValueError, match="converge"):
        WGS84.point_from_bearing_dist(ATLANTA, 45.0, 10.0, "km", max_iter=0)


def test_intersection_reports_entry_and_exit() -> None:
    result = get_intersection_locations(
        (0.0, -2.0, 0.0),
        (0.0, 2.0, 0.0),
        (0.0, 0.0, 0.0),
        50,
        "km",
        Spherical,
        dist_between=10_000,
        subdivide_levels=[10, 10],
    )
    assert [condition.kind for condition in result] == ["ENTER", "EXIT"]
    assert Spherical.distance(result[0].begin[:2], (0.0, 0.0), "km") == pytest.approx(50, rel=0.02)


def test_intersection_validates_inputs() -> None:
    with pytest.raises(ValueError):
        get_intersection_locations(ATLANTA + (0,), NASHVILLE + (0,), ATLANTA + (0,), 1, "km", Spherical, 0)
    with pytest.raises(ValueError):
        get_intersection_locations(ATLANTA + (0,), NASHVILLE + (0,), ATLANTA + (0,), -1, "km", Spherical)


def test_intersection_handles_inside_endpoints_and_no_crossing() -> None:
    inside = get_intersection_locations(
        (0.0, -0.1, 0.0), (0.0, 0.1, 0.0), (0.0, 0.0, 0.0), 50, "km", Spherical,
        dist_between=10_000,
    )
    assert [condition.kind for condition in inside] == ["START_INSIDE", "END_INSIDE"]
    outside = get_intersection_locations(
        (0.0, -2.0, 0.0), (0.0, -1.5, 0.0), (0.0, 0.0, 0.0), 10, "km", Spherical,
        dist_between=10_000,
    )
    assert outside == []
