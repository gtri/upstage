# Events

UPSTAGE events use the active SimPy environment. Tasks can yield them without
passing an environment object.

The UPSTAGE event classes wrap the matching SimPy classes:

| UPSTAGE | SimPy equivalent | Difference |
|---|---|---|
| `UP.Timeout(delay)` | `env.timeout(delay)` | UPSTAGE finds the active environment and can convert units. |
| `UP.Event()` | `simpy.Event(env)` | UPSTAGE finds the active environment. |
| `UP.AnyOf(events)` | `simpy.AnyOf(env, events)` | The condition has the active environment. |
| `UP.AllOf(events)` | `simpy.AllOf(env, events)` | The condition has the active environment. |

Use the SimPy form when code runs outside an `EnvironmentContext` or when you
already have a specific SimPy environment. Use the UPSTAGE form inside an
UPSTAGE task.

```{code-block} python
class Work(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        yield UP.Timeout(2.0)
        yield UP.AnyOf([UP.Timeout(1.0), actor.queue.get()])
```

Common events and helpers are:

* `Timeout(delay)` waits for a duration.
* `Event()` creates a manually triggered event.
* `AnyOf(events)` succeeds when one event succeeds.
* `AllOf(events)` succeeds when all events succeed.
* `make_timeout_until(until_time)` waits until an absolute simulation time.
* `make_random_timeout(low, high)` waits for a uniform random duration.
* `make_timeout_or_event(timeout, event)` waits for either result and returns
  an `EvtOrTimeout` with `winner` set to `"Timeout"` or `"Event"`.

Use `is_event_complete(event)` to test completion and
`get_event_value(event)` to read a value from a completed event. Import
`is_event_complete` from `upstage_des.events` because it is not part of the
short `upstage_des.api` event list.

## Time helpers

`make_timeout()` has the same wait behavior as `Timeout()`. It also accepts a
unit name and an optional event value.

```{code-block} python
class WaitHours(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        # The Stage uses minutes. This waits for 90 simulation minutes.
        yield UP.make_timeout(1.5, time_units="hours")

        # The yielded timeout has a value.
        event = UP.make_timeout(2.0, value="finished")
        yield event
        assert event.value == "finished"
```

`make_random_timeout()` uses `stage.random`. A `random_seed` on
`EnvironmentContext` makes the sequence repeatable.

```{code-block} python
class RandomWait(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        yield UP.make_random_timeout(1.0, 3.0)
```

`make_timeout_until()` uses an absolute simulation time. SimPy's
`env.timeout()` uses a delay, so calculate the delay yourself when using the
SimPy form.

```{code-block} python
target = actor.env.now + 5.0
yield UP.make_timeout_until(target)

# Equivalent SimPy form.
yield actor.env.timeout(target - actor.env.now)
```

## Waiting for an event or a timeout

SimPy's `AnyOf` reports the events that completed. It does not cancel the
events that did not complete. `make_timeout_or_event()` adds cancellation and
returns a simpler result.

```{code-block} python
class WaitForMessage(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        timeout = UP.Timeout(15.0)
        message_event = actor.inbox.get()
        result = yield UP.make_timeout_or_event(timeout, message_event)

        if result.winner == "Event":
            message = UP.get_event_value(result.get_event())
            actor.write_to_log("Received %s", message)
        else:
            actor.write_to_log("No message received")
```

If an interrupt stops the helper, it cancels both the timeout and the other
event before the interrupt continues. If the timeout wins, it cancels the
event when SimPy provides a cancellation operation. If the event wins, use
`result.get_event()` to retrieve that event.

## Event values and completion

SimPy exposes `.triggered`, `.processed`, and `.value` directly. UPSTAGE adds
small helpers for common checks and value reads.

```{code-block} python
from upstage_des.events import get_event_value, is_event_complete

with UP.EnvironmentContext() as env:
    event = UP.Event()
    assert not is_event_complete(event)
    event.succeed("ready")
    env.run()
    assert is_event_complete(event)
    assert get_event_value(event) == "ready"
```

`get_event_value()` requires a non-`None` value. A SimPy `Container.get()`
event reports the requested amount through its `amount` attribute instead, so
`get_event_value()` raises `SimulationError` for that event type.

UPSTAGE tasks cancel outstanding resource requests during interrupt cleanup.
Use explicit cancellation for events created outside a task when your code
needs different cleanup behavior.

The helper methods preserve SimPy event behavior unless the documentation above
states an added feature, such as unit conversion or cancellation.
