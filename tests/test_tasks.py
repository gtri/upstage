# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.

"""Test singular tasks."""

from dataclasses import dataclass
from typing import Any, cast

import pytest
from simpy import Environment, Process, Resource

from upstage_des.actor import EMPTY_KNOWLEDGE, Actor, Knowledge
from upstage_des.base import SIMPY_GEN, EnvironmentContext, SimulationError
from upstage_des.events import ResourceReleaseEvent, Timeout
from upstage_des.states import LinearChangingState, ResourceState, State
from upstage_des.tasks import DecisionTask, InterruptStates, Task, TASK_GEN, TerminalTask

@dataclass
class Know(Knowledge):
    thing1: str
    thing2: float


class TaskedActor(Actor):
    time: float
    knowledge: Know = State(default_factory=Know.make_blank).create()


class KnowTask(Task):
    """A task for testing."""
    def task(self, *, actor: TaskedActor) -> TASK_GEN:
        self.set_actor_bulk_knowledge(
            actor,
            know = {"thing1": "Hello", "thing2": 6.28},
        )
        know = self.get_actor_bulk_knowledge(
            actor,
            ("thing1", "thing2"),
            must_exist=True,
        )
        assert know == {"thing1": "Hello", "thing2": 6.28}
        yield Timeout(actor.time)


class ActorForTest(Actor):
    dummy: float = State(recording=True).create()


class ActorChangeForTest(Actor):
    dummy: float = LinearChangingState().create()


class Dummy(Actor):
    status: str
    rate: float
    changer: float = LinearChangingState(recording=True).create()


class WorkingTask(Task):
    times: list[float]

    def task(self, *, actor: ActorForTest) -> TASK_GEN:
        for wait_period in self.times:
            the_event = Timeout(wait_period)
            yield the_event
            actor.dummy += wait_period


class ChangingTask(Task):
    times: list[float]
    rate: float

    def task(self, *, actor: ActorForTest) -> TASK_GEN:
        for t in self.times:
            the_event = Timeout(t)
            actor.activate_state(state="dummy", task=self, rate=self.rate)
            yield the_event
            actor.deactivate_state(state="dummy", task=self)


class Actor2Test(Actor):
    dummy: Any = State()


class WorkingTask2(Task):
    times: list[float]
    log: list[str]

    def task(self, *, actor: ActorChangeForTest) -> TASK_GEN:
        for wait_period in self.times:
            wait_event = Timeout(wait_period)
            self.log.append(
                f"{self.env.now}: {self.__class__.__name__} "
                f"waiting {wait_period}, value={actor.dummy}"
            )
            yield wait_event
            self.log.append(
                f"{self.env.now}: {self.__class__.__name__} "
                f"finished waiting {wait_period}, "
                f"value={actor.dummy}"
            )
            actor.dummy += wait_period


class ChangingTask2(Task):
    times: list[float]
    rate: float
    log: list[str]

    def task(self, *, actor: ActorForTest | ActorChangeForTest) -> TASK_GEN:
        for wait_period in self.times:
            wait_event = Timeout(wait_period)
            actor.activate_state(state="dummy", task=self, rate=self.rate)
            actor.set_knowledge("example for logging", "a value", overwrite=True)
            self.log.append(
                f"{self.env.now}: {self.__class__.__name__} "
                f"waiting {wait_period}, value={actor.dummy}"
            )
            yield wait_event
            self.log.append(
                f"{self.env.now}: {self.__class__.__name__} finished "
                f"waiting {wait_period}, value={actor.dummy}"
            )
            actor.deactivate_state(state="dummy", task=self)


def _task_runner(env: Environment, rate: float, timeout_point: float, final: bool=False) -> SIMPY_GEN:
    use_actor = ActorChangeForTest(name="testing", dummy=0.0, debug_logging=True)
    times = [1.0, 2.0]

    task_object = ChangingTask2()
    task_object.times = times
    task_object.rate = rate
    task_object.log = []

    task_generator = task_object.run(
        actor=use_actor,
    )
    timeout = env.timeout(timeout_point)

    yield task_generator | timeout

    if task_generator.is_alive:
        task_object._final_interrupt = final
        task_generator.interrupt("cancelling")

    return use_actor


def test_task() -> None:
    with EnvironmentContext() as env:
        a = TaskedActor(
            name="example",
            time=3.0,
        )
        t = KnowTask()
        t.run(actor=a)
        env.run()
        assert env.now == a.time
        thelog = a.get_log()
        assert len(thelog) == 2
        assert "Reason: KnowTask" in thelog[0][1]
        assert "Reason: KnowTask" in thelog[1][1]


def test_failures_for_tasks_with_incorrect_events() -> None:
    with EnvironmentContext():
        actor = ActorForTest(name="testing", dummy=0.)

        class BlankEvent:
            def __init__(self, **kwargs: Any) -> None:
                pass

        class BrokenTask(Task):
            def __init__(self, t: Any) -> None:
                super().__init__()
                self.event_class = t

            def task(self, *, actor: ActorForTest) -> TASK_GEN:
                yield self.event_class()

        # msg = '*must be a subclass of Event*'
        with EnvironmentContext() as env:
            with pytest.raises(SimulationError):
                task_instance = BrokenTask(BlankEvent)
                task_instance.run(actor=actor)
                env.run()


def test_running() -> None:
    with EnvironmentContext() as env:
        actor = ActorForTest(name="testing", dummy=0.)
        times = [1.0, 2.0]

        task_object = WorkingTask()
        task_object.times = times
        task_process = task_object.run(
            actor=actor,
        )
        env.run()
        assert env.now == 3, "Environment time must increase"
        assert actor.dummy == 3, "Actor state must change"
        assert isinstance(task_process, Process), "Task process is not an instance of simpy.Process"


def test_interrupting() -> None:
    with EnvironmentContext() as env:
        timeout_point = 0.5
        rate = 0.5
        proc = env.process(
            _task_runner(
                env,
                rate=rate,
                timeout_point=timeout_point,
            )
        )
        env.run()
        actor = cast(ActorForTest, proc.value)
        msg = "Task interruption ended at the wrong time"
        assert actor.dummy == timeout_point * rate, msg


def test_interrupting_two() -> None:
    # Do the timeout right when a time will end
    with EnvironmentContext() as env:
        timeout_point = 1.0
        rate = 3.5
        proc = env.process(
            _task_runner(
                env=env,
                rate=rate,
                timeout_point=timeout_point,
            )
        )
        env.run()
        actor = cast(ActorForTest, proc.value)
        msg = "Task interruption ended at the wrong time"
        assert actor.dummy == timeout_point * rate, msg


def test_interrupting_final() -> None:
    with EnvironmentContext() as env:
        timeout_point = 0.5
        rate = 3.5
        proc = env.process(
            _task_runner(
                env=env,
                rate=rate,
                timeout_point=timeout_point,
                final=True,
            )
        )
        env.run()
        actor = cast(ActorForTest, proc.value)
        msg = "Task interruption ended at the wrong time"
        assert actor.dummy == timeout_point * rate, msg


def test_simultaneous_task() -> None:
    with EnvironmentContext() as env:
        actor = ActorChangeForTest(name="testing", dummy=0.0)

        def task_runner(
            *,
            task_class: type[WorkingTask2 | ChangingTask2],
            interrupt_time: float,
            **task_kwargs: Any,
        ) -> SIMPY_GEN:
            task = task_class()
            task.log = []
            for k, v in task_kwargs.items():
                setattr(task, k, v)
            running_task = task.run(
                actor=actor,
            )

            timeout = env.timeout(interrupt_time)

            yield running_task | timeout

            if running_task.is_alive:
                running_task.interrupt("cancelling")

            return actor

        _ = env.process(
            task_runner(
                task_class=ChangingTask2,
                rate=1.0,
                times=[1.0, 3.0, 5.0, 6.0],
                interrupt_time=10.0,
            )
        )

        _ = env.process(
            task_runner(
                task_class=WorkingTask2,
                times=[2.0, 2.0, 2.0, 10.0],
                interrupt_time=12.0,
            )
        )

        env.run(until=20.0)


class Restartable(Task):
    def task(self, *, actor: Dummy) -> TASK_GEN:
        actor.activate_state(
            state="changer",
            task=self,
            rate=actor.rate,
        )
        self.set_marker("change to test")
        yield Timeout(10.0)
        actor.deactivate_all_states(task=self)

    def on_interrupt(self, *, actor: Dummy, cause: Any) -> InterruptStates:
        if cause == "restart":
            return InterruptStates.RESTART
        else:
            return InterruptStates.END


def test_restart() -> None:
    with EnvironmentContext() as env:
        actor = Dummy(
            name="Example",
            status="available",
            rate=2.3,
            changer=0.0,
            debug_logging=True,
        )

        task = Restartable()
        proc = task.run(actor=actor)
        env.run(until=3.4)
        proc.interrupt(cause="restart")
        env.run()
        assert pytest.approx(actor.changer) == 2.3 * (3.4 + 10)


def test_terminal_task_run(
) -> None:
    class EndPoint(TerminalTask):
        def log_message(self, *, actor: Actor) -> str:
            return "The Message"

    class EndPointBase(TerminalTask):
        pass

    class Dummy(Actor):
        status: Any = State()

    with EnvironmentContext() as env:
        actor = Dummy(name="x", status="Good", debug_logging=True)
        task = EndPoint()

        proc = task.run(actor=actor)
        env.run()
        assert env.now == 0

        assert "The Message" in actor._log[-1][1]

        with pytest.raises(SimulationError, match=".+Cannot interrupt a terminal.+"):
            proc.interrupt()
            env.run()

        actor = Dummy(name="x", status="Good", debug_logging=True)
        task = EndPointBase()
        proc = task.run(actor=actor)
        env.run()
        assert env.now == 0

        assert "Entering terminal task:" in actor._log[-1][1]

    # See if the final interrupt value keeps it from failing.
    with EnvironmentContext() as env:
        actor = Dummy(name="x", status="Good", debug_logging=True)
        task_two = EndPoint()

        proc = task_two.run(actor=actor)
        env.run()
        task_two._final_interrupt = True
        proc.interrupt(cause="FINAL")
        env.run()


def test_markers() -> None:
    class MarkedTask(Task):
        def task(self, *, actor: Actor) -> TASK_GEN:
            self.set_marker("First", InterruptStates.IGNORE)
            yield Timeout(1.0)
            self.clear_marker()
            self.set_marker("Second", InterruptStates.RESTART)
            yield Timeout(3.0)
            self.set_marker("Third", InterruptStates.END)
            yield Timeout(3.0)

    with EnvironmentContext(initial_time=0.1) as env:
        act = Actor(name="test")
        t = MarkedTask()
        proc = t.run(actor=act)
        marker = t.get_marker()
        assert marker is None
        env.run(until=0.4)
        marker = t.get_marker()
        assert marker == "First"
        time = t.get_marker_time()
        assert time == 0.1
        assert t._interrupt_action is InterruptStates.IGNORE
        # Interrupt!
        proc.interrupt()
        env.run(until=1.2)
        assert t.get_marker() == "Second"
        assert t.get_marker_time() == 1.1
        assert t._interrupt_action is InterruptStates.RESTART
        # Interrupt!
        proc.interrupt()
        env.run(until=1.3)
        assert t.get_marker() == "First"
        assert t.get_marker_time() == 1.2
        env.run(until=2.3)
        assert t.get_marker() == "Second"
        env.run(until=5.3)
        assert t.get_marker() == "Third"


@dataclass
class ExamKnow(Knowledge):
    exam: str

class KnowActor(Actor):
    knowledge: ExamKnow = State(default_factory=ExamKnow.make_blank).create()

def test_decision_task() -> None:
    class DT(DecisionTask):
        def make_decision(self, *, actor: KnowActor) -> None:
            self.set_actor_knowledge(
                actor,
                "exam",
                "HERE",
            )
    
    with EnvironmentContext() as env:
        act = KnowActor(name="Example")
        dt = DT()
        dt.run(actor=act)
        env.run()
        assert env.now == 0
        assert act.get_and_clear_knowledge("exam") == "HERE"


def test_task_knowledge() -> None:
    @dataclass
    class Know(Knowledge):
        ONE: int
        TWO: float

    class KnowAct(Actor):
        knowledge: Know = State(default_factory=Know.make_blank).create()

    class KnowTask2(Task):
        def task(self, *, actor: KnowAct) -> TASK_GEN:
            self.set_actor_bulk_knowledge(
                actor=actor,
                know={"ONE": 1, "TWO": 2.0}
            )
            yield Timeout(1.0)
            z = self.get_and_clear_actor_knowledge(actor, "ONE")
            assert z == 1
            yield Timeout(1.0)
            ans = self.get_and_clear_actor_bulk_knowledge(actor, names=["TWO"])
            assert ans == {"TWO": 2}

    with EnvironmentContext() as env:
        act = KnowAct(name="Example")
        kt2 = KnowTask2()
        kt2.run(actor=act)
        env.run(until=0.8)
        assert "ONE" in act.knowledge
        assert "TWO" in act.knowledge
        env.run(until=1.2)
        assert act.knowledge.ONE is EMPTY_KNOWLEDGE
        assert act.knowledge.TWO is not EMPTY_KNOWLEDGE
        env.run(until=2.2)
        assert act.knowledge.ONE is EMPTY_KNOWLEDGE
        assert act.knowledge.TWO is EMPTY_KNOWLEDGE


def test_task_holding_resource() -> None:
    class Act(Actor):
        res: Resource = ResourceState(
            default=Resource,
            default_kwargs={"capacity": 2},
        ).create()

    class ResTask(Task):
        def task(self, *, actor: Act) -> TASK_GEN:
            get_res = actor.res.request()
            yield get_res

    class ResTask2(Task):
            def task(self, *, actor: Act) -> TASK_GEN:
                get_res = actor.res.request()
                yield get_res
                yield self.env.timeout(0.7)
                yield ResourceReleaseEvent(get_res)

    with EnvironmentContext() as env:
        a = Act(name='Example')
        t = ResTask()
        assert a.res.count == 0
        assert a.res.capacity == 2
        with pytest.raises(
            SimulationError,
            match="Resources are being held",
        ):
            t.run(actor=a)
            env.run()
        t2 = ResTask2()
        t2.run(actor=a)
        env.run(0.5)
        assert a.res.count == 2
        env.run(1)
        assert a.res.count == 1

test_task_holding_resource()
