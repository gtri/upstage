# Environment Context and Stage

`EnvironmentContext` creates the SimPy environment and the context values used
by UPSTAGE. Enter it before creating actors, tasks, or events.

```{code-block} python
stage = UP.Stage(time_unit="minutes", distance_units="km")

with UP.EnvironmentContext(stage=stage, random_seed=42) as env:
    actor = UP.Actor(name="Example")
    env.run(until=10.0)
```

Inside the context, `actor.env`, `UP.get_env()`, and `UP.get_stage()` return the
current environment and stage. The context also creates the entity registry.
Actors register by class name, so `UP.get_entities_by_class("Actor")` can find
them.

`Stage` stores shared simulation settings: the random generator, altitude and
distance units, the base `time_unit`, `daily_time_count`, formatted-log
settings, and mutable `userdata`. Most stage attributes can be set only once.
Use `UP.add_stage_variable(name, value)` and `UP.get_stage_variable(name)` for
additional shared values.

Pass `random_seed` for repeatable random choices. Pass `random_gen` when the
simulation must use an existing random generator. The context isolates these
values, which also allows nested or parallel simulations to use separate
contexts.

`random_seed` is ignored when `random_gen` is supplied. The seed initializes
the stage random generator when the context starts. Use the same seed and the
same sequence of random calls to reproduce a run.

```{code-block} python
with UP.EnvironmentContext(random_seed=7) as env:
    first = UP.get_stage().random.uniform(0.0, 1.0)

with UP.EnvironmentContext(random_seed=7) as env:
    second = UP.get_stage().random.uniform(0.0, 1.0)

assert first == second
```

Use `initial_time` when a simulation starts at a non-zero clock value. Time
values passed to `env.run(until=...)` remain absolute simulation times.

```{code-block} python
with UP.EnvironmentContext(initial_time=100.0) as env:
    assert env.now == 100.0
    env.run(until=105.0)
    assert env.now == 105.0
```

Pass an existing `Stage` to share its settings. A stage attribute can normally
be set only once, so configure it before the context starts. Use `userdata` or
`add_stage_variable()` for values that must change during a run.
