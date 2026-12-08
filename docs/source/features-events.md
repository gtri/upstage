# Events

UPSTAGE events use the active SimPy environment. Tasks can yield them without
passing an environment object.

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
`get_event_value(event)` to read a value from a completed event. UPSTAGE tasks
cancel outstanding resource requests and events during interrupts.

`make_timeout_until()` accepts an absolute time. It returns a zero-delay
timeout when the target is the current time. A target before the current time
is invalid for a future wait.

```{code-block} python
until = actor.env.now + 5.0
yield UP.make_timeout_until(until)
```

When a task waits for a store or container event, read the result from the
event after it succeeds. `get_event_value()` raises an error for events that do
not provide a value, such as a container get event.

`AnyOf` does not cancel the events that do not win. Use
`make_timeout_or_event()` when the losing timeout or event must be cancelled.
