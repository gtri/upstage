# Actor

An `Actor` is a simulation entity with named `State` values. Tasks use actors to
read and change simulation data. Actors can also run one or more task networks.

Actor classes use a dataclass-like, keyword-only constructor. Annotated
attributes become states automatically. Use an explicit `State` when you need
defaults, recording, validation, or type checks.

```{code-block} python
import upstage_des.api as UP

class Vehicle(UP.Actor):
    speed: float = UP.State(default=0.0).create()
    fuel: float = UP.State(default=100.0, recording=True).create()

with UP.EnvironmentContext() as env:
    vehicle = Vehicle(name="Truck")
```

`name` identifies the actor. `debug_logging` controls the actor's in-memory
task log and defaults to `True` on `Actor`. The current SimPy environment is
available as `actor.env`. The current shared `Stage` is available as
`actor.stage`.

Actors register themselves by class name in the active `EnvironmentContext`.
Use `UP.get_entities_by_class("Vehicle")` to find registered entities.

Recorded changes are available in `actor._state_histories` by state name. See
[](features-states.md) for state configuration and history details.

An actor must be created inside an active context when it needs environment
access or entity registration. The constructor raises an error when a required
state has no value.

```{code-block} python
class Required(UP.Actor):
    fuel: float

with UP.EnvironmentContext():
    vehicle = Required(name="Truck", fuel=10.0)
    assert vehicle.entity_registry["Required"] == [vehicle]
```

Set `debug_logging=False` to avoid the in-memory actor log. Python logging can
still receive messages when its `upstage_des` logger is enabled. See
[](features-logging.md) for the two logging destinations.
