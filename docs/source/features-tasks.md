# Tasks

A `Task` is an interruptible action performed by an actor. Implement
`task()` as a generator and yield SimPy or UPSTAGE events.

```{code-block} python
class Scan(UP.Task):
    def task(self, *, actor: Cashier) -> UP.TASK_GEN:
        yield UP.Timeout(actor.scan_time)
        actor.items_scanned += 1
```

Start a task with `task.run(actor=actor)`. A task can change the next task in
its network with `set_actor_task_queue(actor, ["NextTask"])`.

Tasks support three zero-time or lifecycle hooks:

* `on_enter` runs before `task()`.
* `on_exit` runs after normal completion.
* `on_interrupt` handles an interrupt and returns `InterruptStates.END`,
  `IGNORE`, or `RESTART`.

The default interrupt action ends the task. When an interrupt ends or restarts
a task, UPSTAGE deactivates its active states, cancels the current event, and
releases held resources. A normally completed task must release or deactivate
what it owns in its own code.

`DecisionTask` runs `make_decision()` without waiting for simulation time.
Set `DO_NOT_HOLD = True` to run it without even scheduling a zero-time hold.
`TerminalTask` records a message and waits indefinitely. Use it as the final
node in a terminating network.

Use `set_marker()` when an interrupt handler needs to identify a point in a
long task. The marker stores its text, time, and default interrupt action.

```{code-block} python
class LongTask(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        self.set_marker("waiting for input", UP.InterruptStates.RESTART)
        yield UP.Timeout(10.0)
        self.clear_marker()
```

Always clean up resources that a task acquires. UPSTAGE tracks resource
requests yielded by a task and releases them when an interrupt ends or
restarts the task. A task that finishes normally while still holding a
resource raises `SimulationError`.
