# Entity Groups

UPSTAGE does not require a separate group object. Use a shared base class to
group related entities. `EnvironmentContext` registers each entity under its
class name and under the names of its base classes.

```{code-block} python
import upstage_des.api as UP

class Vehicle(UP.Actor):
    fuel: float

class Truck(Vehicle):
    capacity: float

class Car(Vehicle):
    passengers: int

with UP.EnvironmentContext() as env:
    truck = Truck(name="Truck 1", fuel=80.0, capacity=10.0)
    car = Car(name="Car 1", fuel=50.0, passengers=4)

    vehicles = UP.get_entities_by_class("Vehicle")
    assert truck in vehicles
    assert car in vehicles
```

The registry also contains `"Truck"`, `"Car"`, `"Actor"`, and
`"UpstageBase"` entries. Query a specific group with
`UP.get_entities_by_class(class_name)`. The function returns an empty list when
the class name has no registered entities.

## Inspect the registry

Use `UP.get_entity_registry()` or the `entity_registry` property on an actor
to inspect all groups.

```{code-block} python
registry = UP.get_entity_registry()
for class_name, entities in registry.items():
    print(class_name, [getattr(entity, "name", repr(entity)) for entity in entities])
```

The registry belongs to the active environment context. Create entities inside
`EnvironmentContext` so they register in the expected simulation. Each entity
appears at most once in each group, even if `_register_entity()` is called
again.

Multiple inheritance can add an entity to more than one group:

```{code-block} python
class Station(UP.UpstageBase):
    pass

class VehicleStation(Vehicle, Station):
    pass
```

An instance of `VehicleStation` is available through both the `"Vehicle"` and
`"Station"` groups. Use class names, not class objects, when querying the
registry.

Entity groups are lookup groups only. The registry does not start processes,
change actor state, or apply behavior to every member. A task can query a
group and then select or update its members as needed.

The registry is local to the current `EnvironmentContext`. Two contexts do not
share entity groups.

```{code-block} python
class Vehicle(UP.Actor):
    pass

with UP.EnvironmentContext():
    first = Vehicle(name="first")
    assert UP.get_entities_by_class("Vehicle") == [first]

with UP.EnvironmentContext():
    assert UP.get_entities_by_class("Vehicle") == []
```

An entity created outside a context cannot register in the context registry.
Create it again inside the intended context, or use an explicit reference when
the entity must exist before the simulation context starts.
