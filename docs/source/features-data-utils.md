# Data Utilities

UPSTAGE provides three data utilities:

* `record_data` stores custom values during a simulation.
* `create_table` returns recorded actor and resource data as table rows.
* `create_location_table` returns recorded location data as table rows.

Use these utilities inside an `EnvironmentContext`.

## Record custom data

Call `record_data` to store a value with the current simulation time.
Call `get_recorded_data` to retrieve the values.

```{code-block} python
import upstage_des.api as UP

with UP.EnvironmentContext() as env:
    UP.record_data("simulation started")
    env.run(until=2.0)
    UP.record_data({"items": 3})

    recorded = UP.get_recorded_data()

assert recorded == [
    (0.0, "simulation started"),
    (2.0, {"items": 3}),
]
```

`record_data` stores the value that you provide. It does not copy the value by
default. Do not change a mutable value after you record it unless you want the
recorded value to change.

Set `copy=True` to store a deep copy.

```{code-block} python
from dataclasses import dataclass

import upstage_des.api as UP


@dataclass
class Report:
    count: int


with UP.EnvironmentContext():
    report = Report(count=1)
    UP.record_data(report, copy=True)
    report.count = 2

    recorded = UP.get_recorded_data()

assert recorded[0][1] == Report(count=1)
```

The copy operation uses `copy.deepcopy`. The value must support that operation.

## Create an actor data table

Call `create_table` to collect data from all actors in the current environment.
The function returns a list of rows and a list of column names.

```{code-block} python
import upstage_des.api as UP


class Vehicle(UP.Actor):
    speed: float = UP.State(recording=True).create()


with UP.EnvironmentContext() as env:
    vehicle = Vehicle(name="car", speed=0.0)
    env.run(until=1.0)
    vehicle.speed = 20.0

    rows, columns = UP.create_table()

assert columns == [
    "Entity Name",
    "Entity Type",
    "State Name",
    "Time",
    "Value",
    "Activation Status",
]
assert ("car", "Vehicle", "speed", 0.0, 0.0, None) in rows
assert ("car", "Vehicle", "speed", 1.0, 20.0, None) in rows
```

UPSTAGE records a state when the actor receives its initial value. It records a
new row when the state changes.

## Record dictionaries and dataclasses

`create_table` expands dictionary and dataclass state values into separate rows.
The state name includes the field name.

```{code-block} python
from dataclasses import dataclass

import upstage_des.api as UP


@dataclass
class Position:
    x: float
    y: float


class Robot(UP.Actor):
    position: Position = UP.State(recording=True).create()
    readings: dict[str, float] = UP.State(recording=True).create()


with UP.EnvironmentContext():
    robot = Robot(
        name="robot-1",
        position=Position(1.0, 2.0),
        readings={"temperature": 21.5},
    )
    rows, _ = UP.create_table()

assert ("robot-1", "Robot", "position.x", 0.0, 1.0, None) in rows
assert ("robot-1", "Robot", "position.y", 0.0, 2.0, None) in rows
assert ("robot-1", "Robot", "readings.temperature", 0.0, 21.5, None) in rows
```

Assign a new dictionary or dataclass value after you change nested data.
The state descriptor cannot detect every nested mutation automatically.

```{code-block} python
robot.readings["temperature"] = 22.0
robot.readings = robot.readings
```

## Include non-recording states

By default, `create_table` excludes states that do not record changes. Pass
`save_static=True` to include their current values.

```{code-block} python
class Vehicle(UP.Actor):
    model: str = UP.State(default="truck", recording=False).create()


with UP.EnvironmentContext():
    vehicle = Vehicle(name="vehicle-1")
    rows, _ = UP.create_table(save_static=True)

assert ("vehicle-1", "Vehicle", "model", 0.0, "truck", "Last Seen") in rows
```

Static rows use time `0.0` and the activation value `"Last Seen"`.

## Include self-monitoring resources

Use a self-monitoring resource as an actor `ResourceState` to include its time
series in the actor table.

```{code-block} python
from upstage_des.resources import SelfMonitoringStore


class Warehouse(UP.Actor):
    queue: SelfMonitoringStore = UP.ResourceState(
        default=SelfMonitoringStore,
    ).create()


with UP.EnvironmentContext() as env:
    warehouse = Warehouse(name="warehouse")
    warehouse.queue.put("part-a")
    env.run(until=1.0)
    warehouse.queue.put("part-b")

    rows, _ = UP.create_table()

assert ("warehouse", "Warehouse", "queue", 0.0, 0, None) in rows
assert ("warehouse", "Warehouse", "queue", 0.0, 1, None) in rows
assert ("warehouse", "Warehouse", "queue", 1.0, 2, None) in rows
```

`SelfMonitoringStore` records the number of items by default. Use `item_func`
to record another value from the resource items.

```{code-block} python
inventory = SelfMonitoringStore(
    env,
    item_func=lambda items: sum(item["quantity"] for item in items),
    name="inventory",
)
inventory.put({"quantity": 4})
```

Resources that are not actor states also appear in the table. Pass a `name` to
the resource so the table can identify it.

## Create a location table

Use `CartesianLocation` or `GeodeticLocation` as a recording state to record
actor locations. Call `create_location_table` to collect those values.

```{code-block} python
import upstage_des.api as UP


class Vehicle(UP.Actor):
    position: UP.CartesianLocation = UP.State(recording=True).create()


with UP.EnvironmentContext() as env:
    vehicle = Vehicle(
        name="car",
        position=UP.CartesianLocation(10.0, 20.0, 5.0),
    )
    env.run(until=1.0)
    vehicle.position = UP.CartesianLocation(15.0, 25.0, 5.0)

    rows, columns = UP.create_location_table()
```

Cartesian location tables use `X`, `Y`, and `Z` columns. Geodetic location
tables use `Lat`, `Lon`, and `Alt` columns. Both tables also include the entity
name, entity type, state name, time, and activation status.

The table reports geodetic latitude and longitude in degrees. A location state
must have `recording=True` to appear in the location table. The activation
status is `None` for an ordinary location state. Active location states use
`"active"` and `"inactive"`.

Do not mix Cartesian and geodetic location states in one location table. Use
separate tables when a simulation contains both coordinate systems.

`create_table` excludes location states by default. Pass `skip_locations=False`
when you need location values in the general state table. The general state
table then uses its normal `Value` column.

## Table row format

Each state row has this format:

```text
(entity name, entity type, state name, time, value, activation status)
```

The activation status is `None` for ordinary states and resources. Active states
use `"active"` and `"inactive"` values while they run and stop.

Use `pandas` when you need a data frame.

```{code-block} python
import pandas as pd

rows, columns = UP.create_table()
frame = pd.DataFrame(rows, columns=columns)
```

The location table has location specific format depending on the location data type.
