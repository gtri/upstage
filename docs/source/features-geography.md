# Geography

UPSTAGE provides geographic calculations for locations on Earth. The geography
package supports spherical and WGS84 Earth models, coordinate conversion, path
interpolation, and path intersection checks.

## Earth models

Import the Earth model that you need from `upstage_des.geography`.

```{code-block} python
from upstage_des.geography import WGS84

atlanta = (33.7490, -84.3880)
nashville = (36.1627, -86.7816)

distance = WGS84.distance(atlanta, nashville, units="km")
bearing = WGS84.bearing(atlanta, nashville)
destination = WGS84.point_from_bearing_dist(
    atlanta, bearing, distance, distance_units="km"
)
```

`Spherical` uses a spherical Earth model. `WGS84` uses the WGS84 ellipsoid.
Both models accept latitude and longitude in degrees. They return distances in
the unit that you request.

The models provide these common operations:

* `distance` calculates the surface distance between two points.
* `bearing` calculates the forward bearing from one point to another.
* `distance_and_bearing` returns both values.
* `point_from_bearing_dist` calculates a point from an origin, bearing, and distance.
* `geo_linspace` returns points along a path.
* `geo_circle` returns points around a circle.
* `lla2ecef` converts latitude, longitude, and altitude to ECEF coordinates.
* `ecef2lla` converts ECEF coordinates to latitude, longitude, and altitude.
* `ecef_linspace` interpolates a path and altitude in ECEF coordinates.

`Spherical` also provides `point_along`, `cross_track_distance`, and
`cross_track_point` for great-circle calculations.

## Geographic locations

`GeodeticLocation` stores latitude, longitude, and altitude. It stores latitude
and longitude in degrees by default. Set `in_radians=True` when you provide
radians.

```{code-block} python
import upstage_des.api as UP
from upstage_des.geography import WGS84

with UP.EnvironmentContext():
    UP.add_stage_variable("stage_model", WGS84)

    origin = UP.GeodeticLocation(33.7490, -84.3880, 300.0)
    target = UP.GeodeticLocation(36.1627, -86.7816, 500.0)

    ground_distance = origin - target
    three_dimensional_distance = origin.dist_with_altitude(target)
```

The stage must define `stage_model`, `distance_units`, and `altitude_units`
when a location performs distance or unit conversion operations.

Use `to_radians()` and `to_degrees()` to create a location with the requested
latitude and longitude units. Use `straight_line_distance()` for ECEF distance
instead of surface distance.

`CartesianLocation` stores an `(x, y, z)` position. The `z` value uses
`distance_units` by default. Set `use_altitude_units=True` when `z` uses
`altitude_units`.

Both location classes are immutable. Use `copy()` to create another location
with the same values. Use `CartesianLocationData` and `GeodeticLocationData` to
store location values without an environment. Call `make_location()` inside an
`EnvironmentContext` to create a location object.

## Geographic path intersections

`get_intersection_locations` finds where a geographic path enters or leaves a
sensor sphere. The function returns `CrossingCondition` objects.

```{code-block} python
from upstage_des.geography import Spherical, get_intersection_locations

crossings = get_intersection_locations(
    start=(0.0, -2.0, 0.0), finish=(0.0, 2.0, 0.0),
    sphere_center=(0.0, 0.0, 0.0), radius=50.0,
    radius_units="km", earth=Spherical,
)
```

The crossings result contains a list of dataclasses with a `kind` attribute that can be one of `START_INSIDE`, `START_OUT`, `ENTER`, `EXIT`, `END_INSIDE`, and `END_OUT` conditions. The objects contain the start and end points for those conditions. For the input, the path points must contain latitude, longitude, and altitude. The sphere radius must be zero or greater.
