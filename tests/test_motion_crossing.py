# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.

"""Tests for Cartesian and geodetic trajectory crossing models."""

import pytest

from upstage_des.data_types import CartesianLocation, GeodeticLocation
from upstage_des.geography import Spherical
from upstage_des.motion.crossing import CartesianDetectionModel, GeodeticDetectionModel
from upstage_des.states import Trajectory, TrajectorySegment


def _cartesian_trajectory(
    points: list[CartesianLocation], duration: float = 10.0
) -> Trajectory[CartesianLocation]:
    segment_duration = duration / (len(points) - 1)
    segments = tuple(
        TrajectorySegment(point, next_point, i * segment_duration, (i + 1) * segment_duration)
        for i, (point, next_point) in enumerate(zip(points, points[1:]))
    )
    return Trajectory(segments)


def _geodetic_trajectory(
    points: list[GeodeticLocation], duration: float = 10.0
) -> Trajectory[GeodeticLocation]:
    segment_duration = duration / (len(points) - 1)
    segments = tuple(
        TrajectorySegment(point, next_point, i * segment_duration, (i + 1) * segment_duration)
        for i, (point, next_point) in enumerate(zip(points, points[1:]))
    )
    return Trajectory(segments)


def test_cartesian_crossing_returns_entry_and_exit() -> None:
    trajectory = _cartesian_trajectory(
        [CartesianLocation(0, 0), CartesianLocation(10, 0)]
    )
    model = CartesianDetectionModel()

    entry, exit_time = model.trajectory_crossing_times(
        trajectory, CartesianLocation(5, 0), 1.0, units="nmi"
    )

    assert entry == pytest.approx(4.0)
    assert exit_time == pytest.approx(6.0)


def test_cartesian_crossing_reports_start_inside_without_exit() -> None:
    trajectory = _cartesian_trajectory(
        [CartesianLocation(0, 0), CartesianLocation(0.5, 0)]
    )

    entry, exit_time = CartesianDetectionModel().trajectory_crossing_times(
        trajectory, CartesianLocation(0, 0), 1.0, units="nmi"
    )

    assert entry == 0.0
    assert exit_time is None


def test_cartesian_crossing_rejects_path_without_entry() -> None:
    trajectory = _cartesian_trajectory(
        [CartesianLocation(0, 0), CartesianLocation(10, 0)]
    )

    with pytest.raises(ValueError, match="never enters"):
        CartesianDetectionModel().trajectory_crossing_times(
            trajectory, CartesianLocation(20, 0), 1.0, units="nmi"
        )


def test_cartesian_crossing_checks_multiple_segments() -> None:
    trajectory = _cartesian_trajectory(
        [CartesianLocation(0, 0), CartesianLocation(0, 10), CartesianLocation(10, 10)]
    )

    entry, exit_time = CartesianDetectionModel().trajectory_crossing_times(
        trajectory, CartesianLocation(0, 5), 1.0, units="nmi"
    )

    assert entry == pytest.approx(2.0)
    assert exit_time == pytest.approx(3.0)


def test_geodetic_crossing_returns_entry_and_exit() -> None:
    trajectory = _geodetic_trajectory(
        [GeodeticLocation(0, 0), GeodeticLocation(0, 10)]
    )
    model = GeodeticDetectionModel(Spherical)

    entry, exit_time = model.trajectory_crossing_times(
        trajectory,
        GeodeticLocation(0, 5),
        60.0,
        units="nmi",
    )

    assert entry == pytest.approx(4.0, abs=0.05)
    assert exit_time == pytest.approx(6.0, abs=0.05)


def test_geodetic_crossing_reports_start_inside_without_exit() -> None:
    trajectory = _geodetic_trajectory(
        [GeodeticLocation(0, 0), GeodeticLocation(0, 0.5)]
    )

    entry, exit_time = GeodeticDetectionModel(Spherical).trajectory_crossing_times(
        trajectory,
        GeodeticLocation(0, 0),
        60.0,
        units="nmi",
    )

    assert entry == 0.0
    assert exit_time is None


def test_geodetic_crossing_rejects_path_without_entry() -> None:
    trajectory = _geodetic_trajectory(
        [GeodeticLocation(0, 0), GeodeticLocation(0, 10)]
    )

    with pytest.raises(ValueError, match="never enters"):
        GeodeticDetectionModel(Spherical).trajectory_crossing_times(
            trajectory,
            GeodeticLocation(0, 20),
            1.0,
            units="nmi",
        )


def test_geodetic_crossing_checks_multiple_segments() -> None:
    trajectory = _geodetic_trajectory(
        [GeodeticLocation(0, 0), GeodeticLocation(10, 0), GeodeticLocation(10, 10)]
    )

    entry, exit_time = GeodeticDetectionModel(Spherical).trajectory_crossing_times(
        trajectory,
        GeodeticLocation(10, 5),
        5.0,
        units="nmi",
    )

    assert entry == pytest.approx(7.46, abs=0.1)
    assert exit_time == pytest.approx(7.53, abs=0.1)
