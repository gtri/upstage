# Task Networks

A task network defines the tasks that an actor can run and the transitions
between them. A network creates a new task instance for each step and runs the
steps in a loop.

```{code-block} python
class Wait(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        yield UP.Timeout(1.0)

class Work(UP.Task):
    def task(self, *, actor: UP.Actor) -> UP.TASK_GEN:
        yield UP.Timeout(2.0)

factory = UP.TaskNetworkFactory(
    "Routine",
    task_links={
        Wait: UP.TaskLinks(default=Work, allowed=[Work]),
        Work: UP.TaskLinks(default=Wait, allowed=[Wait]),
    },
)

network = factory.make_network()
actor.add_task_network(network)
actor.start_network_loop(network.name, "Wait")
```

`TaskLinks` supports a default transition and an allowed-task list. For
conditional transitions, pass ordered `TaskTransition(target, guard)` values.
The first guard that returns `True` wins. An actor task queue has priority over
guards and defaults, so an interrupt can choose the next task directly.

Factories also provide `from_single_looping`, `from_single_terminating`,
`from_ordered_loop`, and `from_ordered_terminating` builders. The terminating
builders add a `TerminalTask` endpoint.

An actor can run multiple networks at the same time. Give each network a
unique name, then inspect running tasks with `actor.get_running_tasks()` and
queues with `actor.get_all_task_queues()`. Use `actor.interrupt_network(name,
cause=...)` to interrupt one network.

The constructor validates task references and warns about unlinked tasks.
`to_dot()` and `to_mermaid()` can render a network for inspection.

You can define links with task classes or with string names. Do not mix the two
key styles between `task_classes` and `task_links`.

```{code-block} python
factory = UP.TaskNetworkFactory(
    "ClassNet",
    task_links={
        Wait: UP.TaskLinks(default=Work, allowed=[Work]),
        Work: UP.TaskLinks(default=Wait, allowed=[Wait]),
    },
)
```

For guard transitions, include an unconditional transition last when you need
a fallback. If no guard matches and no default exists, the network raises
`SimulationError`.

Network names must be unique on an actor. Use
`actor.suggest_network_name(factory)` before `make_network()` when the same
factory creates several parallel networks.
