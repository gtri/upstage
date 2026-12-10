# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.

"""Trajectory and static-radius crossing calculations."""

from math import sqrt
from typing import Any, cast

from upstage_des.data_types import CartesianLocation, GeodeticLocation
from upstage_des.geography import EarthProtocol
from upstage_des.geography.intersections import EARTH_MODEL, get_intersection_locations
from upstage_des.states import Trajectory, TrajectorySegment


def _time_at(segment: TrajectorySegment[Any], fraction: float) -> float:
    """Convert a segment fraction to an absolute simulation time."""
    return segment.start_time + fraction * (segment.end_time - segment.start_time)


class CartesianDetectionModel:
    """Find exact intersections of Cartesian trajectory segments and spheres."""

    def trajectory_crossing_times(
        self,
        trajectory: Trajectory[CartesianLocation],
        target: CartesianLocation,
        radius: float,
        *,
        units: str,
    ) -> tuple[float, float | None]:
        """Return the first entry and subsequent exit times."""
        if radius < 0:
            raise ValueError("radius must not be negative")
        inside = False
        entry: float | None = None
        for segment in trajectory.segments:
            if not isinstance(segment.start, CartesianLocation) or not isinstance(
                segment.end, CartesianLocation
            ):
                raise TypeError("CartesianDetectionModel requires Cartesian trajectories")
            intervals = self._inside_intervals(segment, target, radius)
            if inside and not intervals:
                return entry or trajectory.start_time, segment.start_time
            if not inside and intervals:
                inside = True
                entry = _time_at(segment, intervals[0][0])
            if inside and intervals and intervals[-1][1] < 1.0:
                return entry or trajectory.start_time, _time_at(segment, intervals[-1][1])
            inside = bool(intervals and intervals[-1][1] >= 1.0)
        if entry is None:
            raise ValueError("trajectory never enters the detection radius")
        return entry, None

    def _inside_intervals(
        self,
        segment: TrajectorySegment[CartesianLocation],
        target: CartesianLocation,
        radius: float,
    ) -> list[tuple[float, float]]:
        start = segment.start._as_array()
        end = segment.end._as_array()
        center = target._as_array()
        direction = tuple(end[i] - start[i] for i in range(3))
        offset = tuple(start[i] - center[i] for i in range(3))
        a = sum(value * value for value in direction)
        c = sum(value * value for value in offset) - radius**2
        if a == 0:
            return [(0.0, 1.0)] if c <= 0 else []
        b = 2.0 * sum(offset[i] * direction[i] for i in range(3))
        discriminant = b * b - 4.0 * a * c
        if discriminant < 0:
            return [(0.0, 1.0)] if c <= 0 else []
        root = sqrt(discriminant)
        first = max(0.0, (-b - root) / (2.0 * a))
        second = min(1.0, (-b + root) / (2.0 * a))
        if first > second:
            return []
        return [(first, second)]


class GeodeticDetectionModel:
    """Find geodetic crossings using the configured Earth model."""

    def __init__(self, earth: EarthProtocol) -> None:
        """Create a model using ``earth`` for geodetic calculations."""
        self.earth = earth

    def trajectory_crossing_times(
        self,
        trajectory: Trajectory[GeodeticLocation],
        target: GeodeticLocation,
        radius: float,
        *,
        units: str,
    ) -> tuple[float, float | None]:
        """Return the first entry and subsequent exit times."""
        if radius < 0:
            raise ValueError("radius must not be negative")
        entry: float | None = None
        for segment in trajectory.segments:
            if not isinstance(segment.start, GeodeticLocation) or not isinstance(
                segment.end, GeodeticLocation
            ):
                raise TypeError("GeodeticDetectionModel requires geodetic trajectories")
            crossings = get_intersection_locations(
                segment.start.to_degrees()._to_tuple(),
                segment.end.to_degrees()._to_tuple(),
                target.to_degrees()._to_tuple(),
                radius,
                units,
                cast(EARTH_MODEL, self.earth),
            )
            for crossing in crossings:
                if crossing.kind == "START_INSIDE" and entry is None:
                    entry = segment.start_time
                elif crossing.kind == "ENTER" and entry is None:
                    fraction = self.earth.distance(
                        segment.start.latlon(), crossing.begin[:2], units=units
                    ) / self.earth.distance(
                        segment.start.latlon(), segment.end.latlon(), units=units
                    )
                    entry = _time_at(segment, fraction)
                elif crossing.kind == "EXIT" and entry is not None:
                    fraction = self.earth.distance(
                        segment.start.latlon(), crossing.begin[:2], units=units
                    ) / self.earth.distance(
                        segment.start.latlon(), segment.end.latlon(), units=units
                    )
                    return entry, _time_at(segment, fraction)
        if entry is None:
            raise ValueError("trajectory never enters the detection radius")
        return entry, None
