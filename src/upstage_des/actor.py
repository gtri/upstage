# Copyright (C) 2026 by the Georgia Tech Research Institute (GTRI)

# Licensed under the BSD 3-Clause License.
# See the LICENSE file in the project root for complete license terms and disclaimers.

"""Actor system with dataclass-like field transformation and State descriptors."""

import logging
from collections import OrderedDict, defaultdict, deque
from collections.abc import Iterable
from dataclasses import MISSING, dataclass
from typing import TYPE_CHECKING, Any, Self, dataclass_transform

from simpy import Container, Process, Store

from upstage_des._logging import get_actor_logger
from upstage_des.base import (
    SimulationError,
    UpstageBase,
    UpstageError,
)
from upstage_des.root_types import StateDataDict
from upstage_des.states import LinearChangingState, ResourceState, State, _ActiveState

if TYPE_CHECKING:
    from upstage_des.task_networks import TaskNetwork, TaskNetworkFactory
    from upstage_des.tasks import Task


class _EMPTY_KNOWLEDGE_TYPE:
    pass


EMPTY_KNOWLEDGE = _EMPTY_KNOWLEDGE_TYPE()


@dataclass
class Knowledge:
    """A dataclass with dictionary-like access."""

    def get(self, key: str, default: Any = None) -> Any:  # noqa: D102
        return getattr(self, key, default)

    def keys(self) -> list[str]:
        """Get keys."""
        return list(self.__dataclass_fields__.keys())

    @classmethod
    def make_blank(cls) -> Self:
        """Create a blank version of ourselves."""
        inputs: dict[str, Any] = {}
        for k, v in cls.__dataclass_fields__.items():
            if v.default is not MISSING:
                inputs[k] = v.default
            elif v.default_factory is not MISSING:
                inputs[k] = v.default_factory()
            else:
                inputs[k] = EMPTY_KNOWLEDGE
        return cls(**inputs)

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def __setitem__(self, key: str, value: Any) -> None:
        setattr(self, key, value)

    def __contains__(self, key: str) -> bool:
        return key in self.__dataclass_fields__

    def __len__(self) -> int:
        return len(self.__dataclass_fields__)


@dataclass
class TaskData:
    """Data about a task process on an Actor."""

    name: str
    process: Process


def _process_model_class(cls: type[Any]) -> None:
    """Apply dataclass-like behavior + ModelField descriptors to the class."""
    model_fields: OrderedDict[str, State] = OrderedDict()
    my_fields: list[str] = []
    for base in reversed(cls.__mro__):
        if base is object:
            continue
        annotations = getattr(base, "__annotations__", {})
        for name in annotations:
            if name.startswith("_") or name in {"__weakref__", "__dict__", "__model_fields__"}:
                continue

            # Use State if defined, else create one
            if name in base.__dict__ and isinstance(base.__dict__[name], State):
                field_obj = base.__dict__[name]
            elif mdata := getattr(annotations[name], "__metadata__", None):
                field_obj = mdata[0]
                if not isinstance(field_obj, State):
                    raise UpstageError(f"State {name} has improper annotation. Expected a state.")
            else:
                default = base.__dict__.get(name, ...)
                if default is ...:
                    field_obj = State()
                    if name == "knowledge":
                        field_obj._default_factory = annotations[name].make_blank
                else:
                    field_obj = State(default=default)
            field_obj._add_type(annotations[name])

            if not getattr(field_obj, "name", None):
                field_obj.__set_name__(cls, name)

            model_fields[name] = field_obj
            if base is cls:
                my_fields.append(name)
    # set attrs _after_, which helps inheritence
    model_fields_dict: dict[str, State[Any]] = {}
    for name, field_obj in model_fields.items():
        model_fields_dict[name] = field_obj
        setattr(cls, name, field_obj)
    cls.__model_fields__ = model_fields_dict

    def __init__(self: Any, **kwargs: Any) -> None:
        # Set up the data storage
        self._state_histories = {}
        self._log = deque()
        self._state_data = {}
        self._states_by_cause = defaultdict(set)
        self._causes_by_state = {}
        self._task_networks = {}
        self._task_queue = {}

        for name in model_fields.keys():
            value = kwargs.pop(name, ...)
            field = self.__model_fields__[name]
            self._state_data[name] = {}
            if value is ...:
                if not field.has_default:
                    raise ValueError(f"No input supplied for state: {name}")
                field._set_default(self)
            else:
                field.__set__(self, value)
        UpstageBase.__init__(self, **kwargs)
        if hasattr(cls, "__post_init__"):
            cls.__post_init__(self)

        # logging need `name`, so it comes later.
        self._logger = get_actor_logger(self)

    cls.__init__ = __init__


@dataclass_transform(
    kw_only_default=True,
    frozen_default=False,
    field_specifiers=(State,),
)
class _BaseActor(UpstageBase):
    """Base class for actors with automatic field processing and State support.

    Actors automatically process type annotations to create descriptors:
    - State[T] annotations become State descriptors with hooks and validation
    - Other annotations become ModelField descriptors with default value support

    Attributes:
        name: The actor's name
        debug_logging: Whether to enable debug logging

    Example:
        >>> class MyActor(BaseAct):
        ...     name: str
        ...     fuel: State[float] = State(default=100.0)
        ...
        >>> actor = MyActor(name="vehicle")
        >>> actor.fuel
        100.0
    """

    name: str
    debug_logging: bool
    knowledge: Knowledge

    _state_histories: dict[str, deque[tuple[float, Any] | tuple[float, Any, Any]]]
    _log: deque[tuple[float, str]]
    _state_data: dict[str, StateDataDict]
    __model_fields__: dict[str, State]
    _states_by_cause: dict[Any, set[str]]
    _causes_by_state: dict[str, Any]
    _logger: logging.Logger
    _task_networks: dict[str, "TaskNetwork"]
    _task_queue: dict[str, list[str]]

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        # Apply the model transformation to every subclass
        _process_model_class(cls)

    def _record_state_change(self, name: str, value: Any, extra: Any | None = None) -> None:
        if name in ["name", "debug_logging", "knowledge"]:
            return
        time = self.env.now
        if name not in self._state_histories:
            self._state_histories[name] = deque()
        to_append = (time, value) if extra is None else (time, value, extra)
        self._state_histories[name].append(to_append)

    ###########################################################
    ### Logging ##############################################
    def write_to_log(self, to_write: str, *args: Any, level: int = logging.INFO) -> None:
        """Write to the log.

        Args:
            to_write (str): The text to write
            args (Any): Objects to format into the `to_write` string.
            level (int): Logging library level. Defaults to INFO.
        """
        logger = self._logger
        logger_wants = logger.isEnabledFor(level)

        if not self.debug_logging and not logger_wants:
            return None
        formatted = to_write % args if args else to_write
        if self.debug_logging:
            self._log.append((self.env.now, formatted))
        if logger_wants:
            logger.log(level, formatted)

    def get_log(self) -> deque[tuple[float, str]]:
        """Retrieve the log.

        Returns:
            deque[tuple[float, str]]: The log.
        """
        return self._log

    ###########################################################
    ### Knowledge Helpers #####################################
    def get_knowledge(self, name: str, must_exist: bool = False) -> Any:
        """Get a piece of knowledge by name.

        If the knowledge doesn't exist, and it must not exist, this return
        upstage_des.actor.EMPTY_KNOWLEDGE. Test equivalence using `is` to ensure
        you aren't getting a None you meant to set.

        Args:
            name (str): Name
            must_exist (bool, optional): If the knowledge must exist.
                Defaults to False.

        Raises:
            SimulationError: If the knowledge must exist, but doesn't

        Returns:
            Any: The value of the knowledge entry.
        """
        if name not in self.knowledge:
            if must_exist:
                raise SimulationError(f"Knowledge {name} does not exist on {self.name}")
            return EMPTY_KNOWLEDGE
        return self.knowledge[name]

    def set_knowledge(
        self, name: str, value: Any, overwrite: bool = True, caller: Any = ""
    ) -> None:
        """Set knowledge, checking for overwrite and logging who set it.

        Args:
            name (str): Knowledge name
            value (Any): Knowledge value
            caller (Any): This gets logged as the reason for setting knowledge.
            overwrite (bool, optional): Allow existing knowledge to be overwritten.
                Defaults to True.

        Raises:
            SimulationError: If existing knowledge would be overwritten without permission.
        """
        self.write_to_log(f"Setting {name} knowledge. Reason: {caller}")
        if self.get_knowledge(name) is EMPTY_KNOWLEDGE or overwrite:
            self.knowledge[name] = value
            return
        raise SimulationError(f"Knowledge {name} is already set, and overwrite is {overwrite}")

    def clear_knowledge(self, name: str, caller: Any = "") -> None:
        """Delete knowledge from the dictonary.

        Args:
            name (str): The name
            caller (str): Who is calling this method. Defaults to "".
        """
        self.write_to_log(f"Clearing {name} knowledge. Reason: {caller}")
        if name in self.knowledge:
            self.knowledge[name] = EMPTY_KNOWLEDGE

    def get_and_clear_knowledge(self, name: str, caller: Any = "") -> Any:
        """Get a knowledge value and clear it.

        The knowledge is assumed to exist.

        Args:
            name (str): The name
            caller (str): Who is calling this method. Defaults to "".

        Raises:
            SimulationError: If the knowledge doesn't exist

        Returns:
            Any: Knowledge value
        """
        know = self.get_knowledge(name, must_exist=True)
        self.clear_knowledge(name, caller=caller)
        return know

    ###########################################################
    ### Activate States #######################################
    def _lock_state(self, *, state: str, cause: "Task") -> None:
        """Lock one of the actor's states by a given cause.

        Args:
            state (str): The name of the state to lock
            cause (Task): The cause that is locking the state
        """
        # single-task only, so no task should
        # be associated with this state
        if state in self._causes_by_state:
            raise SimulationError(
                f"State '{state}' cannot be used by '{cause}' because it is "
                f"locked by {self._causes_by_state[state]}"
            )
        self._states_by_cause[cause].add(state)
        self._causes_by_state[state] = cause

    def _unlock_state(self, *, state: str, cause: "Task") -> None:
        """Unlock one of the actor's states by a given cause.

        If the cause didn't lock the state, an error is raised.

        Args:
            state (str): The name of the state to lock
            cause (Task): The cause that is unlocking the state
        """
        if self._causes_by_state.get(state, None) is not cause:
            raise SimulationError(f"State '{state}' cannot was not used by '{cause}'")
        self._states_by_cause[cause].remove(state)
        del self._causes_by_state[state]

    def activate_state(self, state: str, *, task: "Task", **state_kwargs: Any) -> None:
        """Activate a state.

        Args:
            state (str): The name of the state to activate
            task (Task): Unique identifier or object for who activated the state.
            state_kwargs (Any): Arguments to pass to the state activation.
        """
        self.write_to_log("%s is activating state: %s", task, state)
        _state = self.__model_fields__[state]
        assert isinstance(_state, _ActiveState)
        self._lock_state(state=state, cause=task)
        try:
            _state.activate(self, **state_kwargs)
        except Exception:
            self._unlock_state(state=state, cause=task)
            raise

    def deactivate_state(self, state: str, *, task: "Task", **kwargs: Any) -> None:
        """Deactivate an already active state.

        Args:
            state (str): Name of the state
            task (Task): Unique identifier or object for who activated the state.
            kwargs (Any): Arguments expected by the specific state.
        """
        self.write_to_log("%s is deactivating state: %s", task, state)
        _state = self.__model_fields__[state]
        assert isinstance(_state, _ActiveState)
        self._unlock_state(state=state, cause=task)
        _state.deactivate(self, **kwargs)

    def deactivate_states(self, states: Iterable[str], *, task: "Task", **kwargs: Any) -> None:
        """Deactivate already active states.

        Args:
            states (Iterable[str]): Names of the states
            task (Task): Unique identifier or object for who activated the state.
            kwargs (Any): Arguments expected by the specific state.
        """
        for name in states:
            self.deactivate_state(name, task=task, **kwargs)

    def deactivate_all_states(self, *, task: "Task", **kwargs: Any) -> None:
        """Deactivate all running states.

        This allows no states to be deactivated if none were activated by the cause.

        Args:
            task (Task): Unique identifier or object for who activated the state.
            kwargs (Any): Arguments expected by the states to deactivate.
        """
        if task not in self._states_by_cause:
            return
        state_names = list(self._states_by_cause[task])
        self.deactivate_states(state_names, task=task, **kwargs)

    def activate_linear_state(self, state: str, rate: float, *, task: "Task") -> None:
        """Activate a linear changing state.

        Args:
            state (str): The state name
            rate (float): The rate to change the state
            task (Task): Unique identifier or object for who is activating the state.
        """
        _state = self.__model_fields__[state]
        assert type(_state) is LinearChangingState
        self.activate_state(state, rate=rate, task=task)

    def get_trajectory(self) -> Any:
        """Return the active location trajectory, if one exists."""
        for state in self.__model_fields__.values():
            getter = getattr(state, "get_trajectory", None)
            if getter is not None and self._state_data[state.name].get("is_active", False):
                return getter(self)
        return None

    def _notify_motion_managers(self) -> None:
        """Notify stage managers that this actor's trajectory changed."""
        for manager in self.stage.managers.values():
            callback = getattr(manager, "trajectory_changed", None)
            if callback is not None:
                callback(self)

    def deactivate_linear_state(self, state: str, *, task: "Task") -> None:
        """Deactivate a linear changing state.

        Exists as a pair to `activate_linear_state`.

        Args:
            state (str): The state name
            task (Task): Unique identifier or object for who activated the state.
        """
        _state = self.__model_fields__[state]
        assert type(_state) is LinearChangingState
        self.deactivate_state(state, task=task)

    def get_time_for_state_goal(self, state: str, goal_value: float) -> float | None:
        """Get the time when a linear changing state will reach a goal value.

        Args:
            state (str): The state name
            goal_value (float): The target value

        Returns:
            float | None: The absolute time when the state will reach the goal value,
                or None if the state is not active or the goal is unreachable.
        """
        _state = self.__model_fields__[state]
        predict_method = getattr(_state, "predict_value_time", None)
        if predict_method is None:
            return None
        try:
            result = predict_method(self, goal_value)
            return result  # type: ignore[no-any-return]
        except Exception:
            return None

    ###########################################################
    ### Resource States #######################################
    def update_resource(
        self,
        resource_name: str,
        *,
        kind: type[Store] | type[Container] | None = None,
        capacity: int | float | None = None,
        init: int | float | None = None,
    ) -> None:
        """Update a resource state by name.

        This method exists to work with actor typing but still allow generic
        resource definitions that are updated at runtime.

        Args:
            resource_name (str): _description_
            kind (Store | Container | None, optional): _description_. Defaults to None.
            capacity (int | float | None, optional): _description_. Defaults to None.
            init (int | float | None, optional): _description_. Defaults to None.
        """
        state_obj = self.__model_fields__[resource_name]
        if not isinstance(state_obj, ResourceState):
            raise TypeError(f"State {resource_name} is not a ResourceState")
        state_obj._modify_init(self, kind=kind, capacity=capacity, init=init)

    ###########################################################
    ### Tasks and Networks ####################################
    def add_task_network(self, network: "TaskNetwork") -> None:
        """Add a task network to the actor.

        Args:
            network (TaskNetwork): The task network to add to the actor.
        """
        network_name = network.name
        if network_name in self._task_networks:
            raise SimulationError(f"Task network{network_name} already in {self}")
        self._task_networks[network_name] = network
        self._task_queue[network_name] = []

    def clear_task_queue(self, network_name: str) -> None:
        """Empty the actor's task queue.

        This will cause the task network to be used for task flow.

        Args:
            network_name (str): The name of the network to clear the task queue.
        """
        self.write_to_log(f"Clearing task queue on {network_name}")
        self._task_queue[network_name] = []

    def set_task_queue(self, network_name: str, task_list: list[str]) -> None:
        """Initialize an actor's empty task queue.

        Args:
            network_name (str): Task Network name
            task_list (list[str]): List of task names to queue.

        Raises:
            SimulationError: _description_
        """
        self.write_to_log(f"Clearing task queue on {network_name} to {task_list}")
        if self._task_queue[network_name]:
            raise SimulationError(f"Task queue on {self.name} is already set. Use append or clear.")
        self._task_queue[network_name] = list(task_list)

    def get_task_queue(self, network_name: str) -> list[str]:
        """Get the actor's task queue on a single network.

        Args:
            network_name (str): The network name

        Returns:
            list[str]: List of task names in the queue
        """
        return self._task_queue[network_name]

    def get_all_task_queues(self) -> dict[str, list[str]]:
        """Get the task queues for all running networks.

        Returns:
            dict[str, list[str]]: Task names, keyed on task network name.
        """
        queues: dict[str, list[str]] = {}
        for name in self._task_networks.keys():
            queues[name] = self.get_task_queue(name)
        return queues

    def get_next_task(self, network_name: str) -> None | str:
        """Return the next task the actor has been told if there is one.

        This does not clear the task, it's information only.

        Args:
            network_name (str): The name of the network

        Returns:
            None | str: The name of the next task, None if no next task.
        """
        queue = self._task_queue[network_name]
        queue_length = len(queue)
        return None if queue_length == 0 else queue[0]

    def _clear_next_task(self, network_name: str) -> None:
        """Clear a task from the queue."""
        self._task_queue[network_name].pop(0)

    def _begin_next_task(self, network_name: str, task_name: str) -> None:
        """Clear the first task in the task queue.

        The task name is required to check that the next task follows the actor's plan.

        Args:
            network_name (str): The task network name
            task_name (str): The name of the task to start
        """
        queue = self._task_queue.get(network_name)
        if queue and queue[0] != task_name:
            raise SimulationError(
                f"Actor {self.name} commanded to perform '{task_name}' but '{queue[0]}' is expected"
            )
        elif not queue:
            self.set_task_queue(network_name, [task_name])
        self.write_to_log(f"begin_next_task: Starting {task_name} task on {network_name} network.")
        self._task_queue[network_name].pop(0)

    def start_network_loop(
        self,
        network_name: str | TaskNetwork,
        init_task: str | type[Task] | None = None,
    ) -> None:
        """Start a task network looping/running on an actor.

        If no task name is given, it will default to following the queue.

        Args:
            network_name (str | TaskNetwork): Network name or network object.
            init_task (str, type[Task], optional): Task to start with. Defaults to None.
        """
        network_name = network_name if isinstance(network_name, str) else network_name.name
        network = self._task_networks[network_name]
        network.loop(actor=self, init_task=init_task)

    def get_running_task(self, network_name: str) -> TaskData | None:
        """Return name and process reference of a task on this Actor's task network.

        Useful for finding a process to call interrupt() on.

        Args:
            network_name (str): Network name.

        Returns:
            TaskData: Dataclass of name and process for the current task.
                {"name": Name, "process": the Process simpy is holding.}
        """
        if network_name not in self._task_networks:
            raise SimulationError(f"{self} does not have a task networked named {network_name}")
        net = self._task_networks[network_name]
        if net._current_task_proc is not None:
            assert net._current_task_name is not None
            assert net._current_task_proc is not None
            task_data = TaskData(name=net._current_task_name, process=net._current_task_proc)
            return task_data
        return None

    def get_must_be_running_task(self, network_name: str) -> TaskData:
        """Return name and process reference of a task on this Actor's task network.

        Useful for finding a process to call interrupt() on.

        Raises an error if the task is not running.

        Args:
            network_name (str): Network name.

        Returns:
            TaskData: Dataclass of name and process for the current task.
                {"name": Name, "process": the Process simpy is holding.}
        """
        task = self.get_running_task(network_name)
        if task is None:
            raise SimulationError(f"No task on {network_name} is running")
        return task

    def get_running_tasks(self) -> dict[str, TaskData]:
        """Get all running task data.

        Returns:
            dict[str, dict[str, TaskData]]: Dictionary of all running tasks.
                Keyed on network name, then {"name": Name, "process": ...}
        """
        tasks: dict[str, TaskData] = {}
        for name, net in self._task_networks.items():
            if net._current_task_proc is not None:
                assert net._current_task_name is not None
                tasks[name] = TaskData(name=net._current_task_name, process=net._current_task_proc)
        return tasks

    def interrupt_network(self, network_name: str, **interrupt_kwargs: Any) -> None:
        """Interrupt a running task network.

        Args:
            network_name (str): The name of the network.
            interrupt_kwargs (Any): kwargs to pass to the interrupt.
        """
        data = self.get_running_task(network_name)
        if data is None:
            raise UpstageError(f"No processes named {network_name} is running.")
        data.process.interrupt(**interrupt_kwargs)

    def has_task_network(self, network_id: Any) -> bool:
        """Test if a network id exists.

        Args:
            network_id (Any): Typically a string for the network name.

        Returns:
            bool: If the task network is on this actor.
        """
        return network_id in self._task_networks

    def suggest_network_name(self, factory: "TaskNetworkFactory") -> str:
        """Deconflict names of task networks by suggesting a new name.

        Used for creating multiple parallel task networks.

        Args:
            factory (TaskNetworkFactory): The factory from which you will create the network.

        Returns:
            str: The network name to use
        """
        new_name = factory.name
        if new_name not in self._task_networks:
            return new_name
        i = 0
        while new_name in self._task_networks:
            i += 1
            new_name = f"{factory.name}_{i}"
        return new_name

    def delete_task_network(self, network_id: Any) -> None:
        """Deletes a task network reference.

        Be careful, the network may still be running!

        Do any interruptions on your own.

        Args:
            network_id (Any): Typically a string for the network name.
        """
        if not self.has_task_network(network_id):
            raise SimulationError(f"No networked with id: {network_id} to delete")
        del self._task_networks[network_id]

    def _clean(self) -> None:
        """Run to clean all memory from the actor."""
        self._state_histories = {}
        self._log = deque()
        self._state_data = {}
        self._states_by_cause = {}
        self._causes_by_state = {}


class Actor(_BaseActor):
    """The actor."""

    name: str
    debug_logging: bool = True
    knowledge: Knowledge = State(default_factory=Knowledge.make_blank).create()


class ActorHelper:
    """A mixin class for modifying an actor with logging help."""

    def set_actor_knowledge(
        self,
        actor: Actor,
        name: str,
        value: Any,
        overwrite: bool = False,
    ) -> None:
        """Set knowledge on the actor.

        Convenience method for passing in the name of task for actor logging.

        Args:
            actor (Actor): The actor to set knowledge on.
            name (str): Name of the knowledge
            value (Any): Value of the knowledge
            overwrite (bool, optional): Allow overwrite or not. Defaults to False.
        """
        cname = self.__class__.__qualname__
        actor.set_knowledge(name, value, overwrite=overwrite, caller=cname)

    def clear_actor_knowledge(self, actor: Actor, name: str) -> None:
        """Clear knowledge from an actor.

        Convenience method for passing in the name of task for actor logging.

        Args:
            actor (Actor): The actor to clear knowledge from
            name (str): The name of the knowledge
        """
        cname = self.__class__.__qualname__
        actor.clear_knowledge(name, caller=cname)

    @staticmethod
    def get_actor_knowledge(actor: Actor, name: str, must_exist: bool = False) -> Any:
        """Get knowledge from the actor.

        Args:
            actor (Actor): The actor to get knowledge from.
            name (str): Name of the knowledge
            must_exist (bool, optional): Raise errors if the knowledge doesn't exist.
            Defaults to False.

        Returns:
            Any: The knowledge value, which could be None
        """
        return actor.get_knowledge(name, must_exist)

    def get_and_clear_actor_knowledge(self, actor: Actor, name: str) -> Any:
        """Get and clear knowledge on an actor.

        The knowledge is assumed to exist.

        Args:
            actor (Actor): The actor to get knowledge from.
            name (str): The knowledge name.

        Returns:
            Any: The knowledge value.
        """
        cname = self.__class__.__qualname__
        return actor.get_and_clear_knowledge(name, caller=cname)

    def set_actor_bulk_knowledge(
        self, actor: Actor, know: dict[str, Any], overwrite: bool = False
    ) -> None:
        """Set multiple knowledge entries at once.

        Args:
            actor (Actor): The actor to operate on.
            know (dict[str, Any]): Dictionary of key:value pairs of knowledge.
            overwrite (bool, optional): If overwrite is allowed. Defaults to False.
        """
        for k, v in know.items():
            self.set_actor_knowledge(actor, k, v, overwrite)

    def clear_actor_bulk_knowledge(self, actor: Actor, names: Iterable[str]) -> None:
        """Clear a list of knowledge entries.

        Args:
            actor (Actor): The actor to operate on.
            names (Iterable[str]): Knowledge names.
        """
        for name in names:
            self.clear_actor_knowledge(actor, name)

    def get_actor_bulk_knowledge(
        self, actor: Actor, names: Iterable[str], must_exist: bool = False
    ) -> dict[str, Any]:
        """Get multiple knowledge items.

        Args:
            actor (Actor): The actor to operate on.
            names (Iterable[str]): Names of the knowledge
            must_exist (bool, optional): If all entires must exist. Defaults to False.

        Returns:
            dict[str, Any]: The knowledge values. None if not present.
        """
        return {name: self.get_actor_knowledge(actor, name, must_exist) for name in names}

    def get_and_clear_actor_bulk_knowledge(
        self, actor: Actor, names: Iterable[str], caller: str | None = None
    ) -> dict[str, Any]:
        """Get and clear multiple knowledge entries.

        Args:
            actor (Actor): The actor to operate on.
            names (Iterable[str]): The knowledge to retrieve and delete.
            caller (str | None, optional): The name of the caller. Defaults to None.

        Returns:
            dict[str, Any]: The retrieved knowledge.
        """
        return {name: self.get_and_clear_actor_knowledge(actor, name) for name in names}
