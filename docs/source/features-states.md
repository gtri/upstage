# States

Every annotated attribute on an `Actor` is a `State`. A state stores a value
and can record changes, validate assignments, and check types.

```{code-block} python
class Machine(UP.Actor):
    status: str = UP.State(default="idle").create()
    output: int = UP.State(default=0, recording=True).create()
    temperature: float = UP.State(
        default=20.0,
        type_check_each=True,
    ).create()
```

Set `recording=True` to save `(time, value)` entries in the state history.
Use `validator` for application-specific checks. `type_check_first` checks the
initial value. `type_check_each` checks every assignment. The optional
`.create()` call helps static type checkers.

## Resource states

`ResourceState` creates a SimPy `Store`, `Container`, or `Resource` with the
current environment. It accepts a default resource class and constructor
arguments.

```{code-block} python
class Warehouse(UP.Actor):
    shelf: SIM.Store = UP.ResourceState(
        default=SIM.Store,
        default_kwargs={"capacity": 10},
    ).create()
```

An actor can override resource settings with a resource-state input. Use
`actor.update_resource("shelf", capacity=20)` when the resource must be
replaced after construction.

State values use the simulation clock. Create actors inside an
`EnvironmentContext` so defaults and recorded changes use the correct
environment.

The annotation alone creates a state. Use an explicit `State` when you need a
default or a behavior option. A mutable default should use `default_factory`
so each actor receives a separate object.

```{code-block} python
class Counter(UP.Actor):
    values: list[int] = UP.State(default_factory=list).create()

with UP.EnvironmentContext():
    first = Counter(name="first")
    second = Counter(name="second")
    first.values.append(1)
    assert second.values == []
```

State recording captures assignments. Mutating an object in place, such as
`values.append(1)`, does not assign the state and does not create a new history
entry. Assign the value again when the mutation must be recorded.
