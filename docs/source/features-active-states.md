# Active States

An active state changes with simulation time. UPSTAGE calculates its current
value when code reads the state. It does not require time-step events.

`LinearChangingState` changes a numeric value at a constant rate.

```{code-block} python
class Tank(UP.Actor):
    level: float = UP.LinearChangingState(recording=True).create()

with UP.EnvironmentContext() as env:
    tank = Tank(name="Tank", level=100.0)
    task = UP.Task()
    tank.activate_linear_state("level", rate=-5.0, task=task)
    env.run(until=3.0)
    assert tank.level == 85.0
    tank.deactivate_linear_state("level", task=task)
```

The `task` argument identifies the task that owns the activation. A state
cannot be activated twice by the same or another task. Deactivate it when the
task ends or is interrupted. UPSTAGE records `ACTIVATING` and `DEACTIVATING`
entries when recording is enabled.

Use `actor.get_time_for_state_goal("level", 50.0)` to get the future time at
which a linear state will reach a target. It returns `None` when the state is
inactive or cannot reach the target in the current direction.

The returned goal time is absolute, not a delay. Pass it directly to
`make_timeout_until()`.

```{code-block} python
goal_time = tank.get_time_for_state_goal("level", 50.0)
if goal_time is not None:
    yield UP.make_timeout_until(goal_time)
```

An active state is owned by the task supplied to `activate_linear_state()`.
The owner must deactivate it. Interrupt handling normally deactivates active
states for the interrupted task. A zero rate keeps the current value and does
not produce a future goal time.
