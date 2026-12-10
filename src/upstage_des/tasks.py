# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.

"""Tasks constitute the actions that Actors can perform."""

from collections.abc import Generator
from enum import IntFlag
from typing import TYPE_CHECKING, Any

from simpy import Event as SimpyEvent
from simpy import Interrupt, Process
from simpy.resources.resource import Request as SIMReq
from simpy.resources.resource import Resource as SIMResource

from upstage_des.actor import ActorHelper
from upstage_des.base import SimulationError, UpstageBase, process
from upstage_des.events import (
    ResourceReleaseEvent,
    SpecialEvent,
    _cancel_event,
    _event_has_resource_request,
)

if TYPE_CHECKING:
    from upstage_des.actor import Actor
    from upstage_des.task_networks import TaskNetwork

__all__ = ("DecisionTask", "Task", "process", "TerminalTask", "InterruptStates")


NOT_IMPLEMENTED_MSG = "User must define the actions performed when executing this task"

TASK_GEN = Generator[SimpyEvent, Any, None]


class InterruptStates(IntFlag):
    """Class that describes how to behave after an interrupt."""

    END = 0
    IGNORE = 1
    RESTART = 2


class Task(UpstageBase, ActorHelper):
    """A Task is an action that can be performed by an Actor.

    Inherits ActorHelper to provide methods for tracing knowledge modification
    and other features on the Actor.
    """

    def __init__(self) -> None:
        """Create a task instance."""
        super().__init__()
        self._marker: str | None = None
        self._marked_time: float | None = None
        self._interrupt_action: InterruptStates = InterruptStates.END
        self._final_interrupt: bool = False
        self._network_ref: TaskNetwork | None = None
        self._network_name: str | None = None

    def task(self, *, actor: Any) -> TASK_GEN:
        """Define the process this task follows."""
        raise NotImplementedError(NOT_IMPLEMENTED_MSG)

    def on_enter(self, *, actor: Any) -> None:
        """Zero-time hook called before ``task()`` runs.

        Use this for setup that would otherwise require a ``DecisionTask``:
        setting knowledge, initializing state, etc.

        Args:
            actor: The actor about to execute this task.
        """
        ...

    def on_exit(self, *, actor: Any) -> None:
        """Zero-time hook called after ``task()`` completes (before guards).

        Use this for cleanup: clearing knowledge, recording results.

        Args:
            actor: The actor that just finished this task.
        """
        ...

    def on_interrupt(self, *, actor: Any, cause: Any) -> InterruptStates:
        """Define any actions to take on the actor if this task is interrupted.

        Note:
            Custom Tasks can overwrite this method so they can handle being
            interrupted with a custom procedure. By default, interrupt ends the
            task.

        Args:
            actor (Actor): the actor using the task
            cause (Any): Optional data for the interrupt
        """
        actor.write_to_log(f"Interrupted while performing {self}. Reasons: {cause}")
        return self._interrupt_action

    def set_marker(
        self, marker: str, interrupt_action: InterruptStates = InterruptStates.END
    ) -> None:
        """Set a marker to help with inspection of interrupts.

        The interrupt_action is set for when no `on_interrupt` is implemented.

        Args:
            marker (str): String for the marker.
            interrupt_action (InterruptStates, optional): Action to take on interrupt.
            Defaults to InterruptStates.END.
        """
        self._marker = marker
        self._marked_time = self.env.now
        self._interrupt_action = interrupt_action

    def get_marker(self) -> str | None:
        """Get the current marker.

        Returns:
            str | None: Marker (or None if cleared)
        """
        return self._marker

    def get_marker_time(self) -> float:
        """The time the current marker was set.

        If there is no marker, raises an error.

        Returns:
            float | None: Marker set time (or None if cleared)
        """
        if self._marked_time is None:
            raise SimulationError(f"No marker set on task {self.__class__.__name__}")
        return self._marked_time

    def clear_marker(self) -> None:
        """Clear the marker and set that an interrupt ends the task."""
        self._marker = None
        self._marked_time = None
        self._interrupt_action = InterruptStates.END

    def _set_network_ref(self, network: "TaskNetwork") -> None:
        """Set the reference to the task network object.

        Args:
            network (TaskNetwork): The network
        """
        if self._network_ref is not None:
            raise SimulationError(
                "Setting task network reference on task that already has a network"
            )
        self._network_ref = network

    def _set_network_name(self, network_name: str) -> None:
        """Set the name of the network this task is in.

        Args:
            network_name (str): Network name
        """
        if self._network_name is not None:
            raise SimulationError("Setting task network name on task that already has a network")
        self._network_name = network_name

    def clear_actor_task_queue(self, actor: "Actor") -> None:
        """Clear out the task queue on the network.

        Args:
            actor (Actor): The actor whose queue will be cleared
        """
        assert self._network_name is not None
        actor.clear_task_queue(self._network_name)

    def set_actor_task_queue(self, actor: "Actor", task_list: list[str]) -> None:
        """Set the task queue on the actor.

        This assumes an empty queue.

        Args:
            actor (Actor): The actor to modify the task queue of
            task_list (list[str]): The list of task names to queue.
        """
        assert self._network_name is not None
        actor.set_task_queue(self._network_name, task_list)

    def get_actor_task_queue(self, actor: "Actor") -> list[str]:
        """Get the task queue on the actor.

        Args:
            actor (Actor): The actor to modify the task queue of
        """
        assert self._network_name is not None
        return actor.get_task_queue(self._network_name)

    def get_actor_next_task(self, actor: "Actor") -> str | None:
        """Get the next queued task.

        Args:
            actor (Actor): The actor to get the next task from

        Returns:
            str | None: The next task name (or None if no task)
        """
        assert self._network_name is not None
        return actor.get_next_task(self._network_name)

    def _handle_interruption(
        self,
        actor: "Actor",
        interrupt: Interrupt,
        next_event: SimpyEvent,
        held_resources: list[tuple[SIMReq, SIMResource]],
    ) -> InterruptStates:
        """Clean up after an interrupt and perform interrupt checks/actions.

        Args:
            actor (Actor): _description_
            interrupt (Interrupt): _description_
            next_event (BaseEvent): _description_
            held_resources (list[ResourceHold]): _description_

        Returns:
            InterruptStates: action to take
        """
        # test the interrupt behavior:
        _interrupt_action = self.on_interrupt(
            actor=actor,
            cause=interrupt.cause,
        )
        if _interrupt_action is None and not self._final_interrupt:
            raise SimulationError("No interrupt behavior returned from `on_interrupt`")

        if (
            _interrupt_action in (InterruptStates.END, InterruptStates.RESTART)
            or self._final_interrupt
        ):
            actor.write_to_log(f"Interrupted by {interrupt}.")
            actor.deactivate_all_states(task=self)
            if isinstance(next_event, SimpyEvent):
                names = list(actor.knowledge.keys())
                for name in names:
                    if actor.knowledge[name] is next_event:
                        actor.clear_knowledge(name, caller=f"Clearing knowledge event {name}")
                _cancel_event(next_event, interrupt.cause)
            else:
                raise SimulationError(f"Bad event passed: {next_event}")
            # Handle ending resource holds.
            # We don't know if they will have succeeded or not
            for request, resource in held_resources:
                if request in resource.queue:
                    request.cancel()
                elif request in resource.users:
                    resource.release(request)
        elif _interrupt_action != InterruptStates.IGNORE:
            raise SimulationError(f"Wrong interrupt action value: {_interrupt_action}")
        if self._final_interrupt:
            _interrupt_action = InterruptStates.END
        return _interrupt_action

    @process
    def run(self, *, actor: "Actor") -> Generator[SimpyEvent | Process, Any, None]:
        """Execute the task.

        Args:
            actor (Actor): The actor using the task

        Returns:
            Generator[SimpyEvent, Any, None]
        """
        generators = [
            self.task(actor=actor),
        ]
        return_item = None
        stop_run = False
        back_from_interrupt = False
        event_to_yield: SimpyEvent
        # Resources use a context manager to be ignored
        held_resources: list[tuple[SIMReq, SIMResource]] = []
        while not stop_run:
            try:
                while True:
                    if not back_from_interrupt:
                        try:
                            if return_item is None:
                                next_event = next(generators[-1])
                            else:
                                next_event = generators[-1].send(return_item)
                        except StopIteration as e:
                            generators.pop()
                            if e.value is not None:
                                return_item = e.value
                            if not generators:
                                stop_run = True
                                break
                            continue

                        if isinstance(next_event, SpecialEvent):
                            next_event.act()
                            if isinstance(next_event, ResourceReleaseEvent):
                                remove = [x for x in held_resources if x[0] is next_event.req]
                                if not remove:
                                    raise SimulationError(
                                        "Releasing a resource that is not held in the task."
                                    )
                                held_resources.remove(remove[0])
                            continue
                        if isinstance(next_event, SimpyEvent):
                            event_to_yield = next_event
                            if reqs := _event_has_resource_request(next_event):
                                for the_request, the_resource in reqs:
                                    held_resources.append((the_request, the_resource))
                        else:
                            raise SimulationError(f"Unsupported yielded event type: {next_event}")
                    else:
                        back_from_interrupt = False
                    return_item = yield event_to_yield

            except Interrupt as interrupt:
                action = self._handle_interruption(
                    actor,
                    interrupt,
                    next_event,
                    held_resources,
                )
                # The held resources are cleared by the above
                held_resources = []
                if action == InterruptStates.IGNORE:
                    back_from_interrupt = True
                else:
                    # This is restart or end; either way we have to cancel
                    while generators:
                        gen = generators.pop()
                        gen.close()
                    if action == InterruptStates.RESTART:
                        generators = [
                            self.task(actor=actor),
                        ]
                        return_item = None
                        held_resources = []
                    else:
                        stop_run = True
        if held_resources:
            raise SimulationError(
                f"Resources are being held by {self}. "
                "Did you forget to release them with ResourceReleaseEvent?"
            )


class DecisionTask(Task):
    """A task used for zero-time decision making."""

    DO_NOT_HOLD: bool = False

    def task(self, *, actor: Any) -> TASK_GEN:
        """Define the process this task follows."""
        raise SimulationError("No need to call `task` on a DecisionTask")

    def make_decision(self, *, actor: Any) -> None:
        """Define the process this task follows."""
        raise NotImplementedError(NOT_IMPLEMENTED_MSG)

    @process
    def run(self, *, actor: "Actor") -> Generator[SimpyEvent, None, None]:
        """Run the decision task.

        Args:
            actor (Actor): The actor making decisions

        Yields:
            Generator[SimpyEvent, None, None]: Generator for SimPy event queue.
        """
        self.make_decision(actor=actor)
        yield self.env.timeout(0.0)

    def run_skip(self, *, actor: "Actor") -> None:
        """Run the decision task with no clock reference.

        Task networks will use this method if DO_NOT_HOLD is True.

        Args:
            actor (Actor): The actor making decisions
        """
        self.make_decision(actor=actor)


class TerminalTask(Task):
    """A task that cannot exit, i.e., it is terminal.

    Note:
        The user can re-implement the `log_message` method to return a custom
        message that will be appended to the actor's log through its `log`
        method.
    """

    _time_to_complete: float = 1e24

    def log_message(self, *, actor: "Actor") -> str:
        """A message to save to a log when this task is reached.

        Args:
            actor (Actor): The actor using this task.

        Returns:
            str: A log message
        """
        return f"Entering terminal task: {self}"

    def on_interrupt(self, *, actor: "Actor", cause: Any) -> InterruptStates:
        """Special case interrupt for terminal task.

        Args:
            actor (Actor): The actor
            cause (Any): Additional data sent to the interrupt.
        """
        if not self._final_interrupt:
            raise SimulationError(
                f"Cannot interrupt a terminal task {self} on {actor}. Kwargs sent: {cause}"
            )
        return InterruptStates.END

    def task(self, *, actor: "Actor") -> TASK_GEN:
        """The terminal task.

        It's just a long wait.

        Args:
            actor (Actor): The actor
        """
        log_message = self.log_message(actor=actor)
        actor.write_to_log(log_message)
        the_long_event = SimpyEvent(self.env)
        yield the_long_event
        raise SimulationError(f"A terminal task completed on {actor}")
