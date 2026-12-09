# Sorting, Filtering, and Monitoring Resources

UPSTAGE provides SimPy-compatible resources for two common needs:

* `SortedFilterStore` selects an item that matches a filter and an optional
  priority rule.
* Self-monitoring resources record their contents or level over simulation
  time.

## Sorted filter stores

`SortedFilterStore` behaves like a SimPy `Store`, but its `get()` request accepts
`filter`, `sorter`, and `reverse` arguments. The filter selects eligible items.
The sorter returns a value to compare. The store returns the eligible item with
the smallest sorter value by default.

```{code-block} python
import simpy
from upstage_des.resources import SortedFilterStore

with UP.EnvironmentContext() as env:
    jobs = SortedFilterStore(env)
    jobs.items.extend([
        {"name": "slow", "priority": 5},
        {"name": "urgent", "priority": 1},
        {"name": "other", "priority": 2},
    ])

    request = jobs.get(
        filter=lambda job: job["name"] != "other",
        sorter=lambda job: (job["priority"],),
    )
    job = yield request
    assert job["name"] == "urgent"
```

The `sorter` value must support comparison. A tuple is useful for multiple
priority fields.

```{code-block} python
request = jobs.get(
    filter=lambda job: job["kind"] == "cargo",
    sorter=lambda job: (job["deadline"], -job["priority"]),
)
```

The request waits until a matching item is available. If `sorter` is `None`,
the request returns the first matching item in store order, like a filtered
store request. Set `reverse=True` to select the largest sorter value.

`SortedFilterStoreGet` creates the same request explicitly. This form can be
useful when a type annotation or a helper function needs the request class.

```{code-block} python
from upstage_des.resources import SortedFilterStore, SortedFilterStoreGet

request = SortedFilterStoreGet(
    jobs,
    filter=lambda job: job["kind"] == "cargo",
    sorter=lambda job: (job["weight"],),
    reverse=True,
)
job = yield request
```

## Self-monitoring resources

The monitoring resources keep a time series in their `_quantities` deque.
Each entry contains the simulation time and the recorded value.

* `SelfMonitoringStore` records a store.
* `SelfMonitoringFilterStore` records a filtered store.
* `SelfMonitoringSortedFilterStore` combines monitoring with sorted filtering.
* `SelfMonitoringContainer` records a container level.

Store resources record the number of items by default. Supply `item_func` to
record another value from the current item list.

```{code-block} python
from upstage_des.resources import SelfMonitoringStore

with UP.EnvironmentContext() as env:
    inventory = SelfMonitoringStore(
        env,
        capacity=10,
        item_func=lambda items: sum(item["quantity"] for item in items),
    )
    yield inventory.put({"quantity": 4})
    yield inventory.put({"quantity": 6})
    assert list(inventory._quantities)[-1] == (env.now, 10)
```

The default store history records item count. It does not copy the mutable
`items` list. The `item_func` must return a value that can be compared with the
previous value.

```{code-block} python
from upstage_des.resources import SelfMonitoringContainer

with UP.EnvironmentContext() as env:
    fuel = SelfMonitoringContainer(env, capacity=100.0, init=40.0)
    yield fuel.put(10.0)
    yield fuel.get(5.0)
    assert list(fuel._quantities)[-1] == (env.now, 45.0)
```

Monitoring records are created when a put or get changes the recorded value.
The initial value is recorded when the resource is constructed. Repeated
operations that do not change the recorded value do not add a duplicate entry.

## Resource states

Use `ResourceState` to create these resources as actor states. The resource
class must accept the SimPy environment as its first argument.

```{code-block} python
class Warehouse(UP.Actor):
    queue: SortedFilterStore = UP.ResourceState(
        default=SortedFilterStore,
        default_kwargs={"capacity": 20},
    ).create()

class FuelDepot(UP.Actor):
    fuel: SelfMonitoringContainer = UP.ResourceState(
        default=SelfMonitoringContainer,
        default_kwargs={"capacity": 100.0, "init": 25.0},
    ).create()

with UP.EnvironmentContext():
    warehouse = Warehouse(name="Warehouse")
    depot = FuelDepot(name="Depot")
```

You can select an allowed resource type with `valid_types` and choose a kind
when the actor is created. Resource states do not record resource replacement
as a normal state assignment.

```{code-block} python
class Depot(UP.Actor):
    fuel: SelfMonitoringContainer = UP.ResourceState(
        valid_types=(SelfMonitoringContainer, simpy.Container),
    ).create()

with UP.EnvironmentContext() as env:
    depot = Depot(
        name="Depot",
        fuel={"kind": SelfMonitoringContainer, "capacity": 50.0, "init": 10.0},
    )
```

Use the direct resource object when you need access to `items`, `level`, or
`_quantities`. Use ordinary SimPy resources when you do not need monitoring or
sorted retrieval.
