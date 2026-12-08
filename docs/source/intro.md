# UPSTAGE Introduction

The core functionality of UPSTAGE is in the actor - state - task system. This page will introduce you to that system through a simple example of modeling a cashier checking out customers.

The recommended development flow for an UPSTAGE simulation is:

1. Determine the actors and their properties
2. Create the actor classes
3. Determine the tasks and the networks of tasks
4. Create the task classes
5. Create simulation startup and running
6. Gather outputs
7. Test and Iterate

## Define the Problem

Before laying out the components of the simulation, first define the questions you want answered for your situation. In this example, we are the owner of a grocery store chain, and want to model cashiers and checkout lanes. A use case for the simulation will be to plan the right number of lanes to install and employees to hire. For this example, we won't go deep into that problem set. Instead, we'll model a single cashier to demonstrate UPSTAGE's features. A cashier's day will involve them selecting and going to a checkout line, scanning, groceries, taking breaks, and coming back to the line.

## Scenario Planning: Actors

The three components (cashier, checkout lane, and customers) should can be actors since they will have state and interaction points. The latter two do not _have_ to be, but creating them as actors allows some data tracking to occur more directly, and future-proofs the simulation for new features (imagine our checkout lane needs stores of candy and magazines to pull from).

Next we decide on the attributes of the actors, and the data we want to keep track of about them and their activities. Do this before creating any tasks or interactions.

* Cashier
  * Attributes:
    * Time to scan one item
    * Time needed for a break
    * Time spent working between breaks
    * Time to accept payment from a customer
  * Data to record:
    * Number of items scanned
    * Number of customers helped
* Checkout Lane:
  * Attributes:
    * Customer queue
  * Data to record:
    * Size of the queue over time
* Customer:
  * Attributes:
    * Number of items being purchased
    * Cash or card for purchase
  * Data to record:
    * Time waiting in line until completed checkout

## Actor Creation

To create anything in UPSTAGE, first import the API and SimPy:

```{code} python
:caption: Standard import lines for UPSTAGE simulations

import upstage_des.api as UP
import simpy as SIM
```

An UPSTAGE Actor is a container for State, along with methods for modifying the states, for changing tasks, and recording data. The Actor class is built to appear like a python `dataclass` to provide type hinting and tab-completion in most IDEs. Every attribute given will become a `State`, and you can use the `State` syntax to define more features for the attribute.

```{code} python
:caption: Creating our first Actor

class Cashier(UP.Actor):
    scan_speed_per_item: float # These lines create UP.State()
    break_time: float
    work_until_break: float = 120.0 # Sets a default
    items_scanned: int = UP.State(default=0, recording=True).create()
```

Our Cashier is very simple: it contains three states that are attributes of the cashier, and the final state is used for data recording. This is typical for an UPSTAGE Actor. Note that the keyword-argument ``recording`` has been set to ``True``. Whenever that state is modified, the time and value will be recorded.

Similar to a `dataclass`, not having a default value will require us to input the value when instantiating the actor.

```{seealso}
Every attribute on an `Actor` is a `State`, even if you don't use all the `State` features. Only set the attribute equal to a `State` to use the additional features. The `.create()` call is used to satisfy type checkers, but is not necessary if you are not type checking.

See the [`State` docs](features-states.md) for more information.
```

Then we will later instantiate a cashier with:

```{code} python
:caption: Instantiating an actor

cashier = Cashier(
    name="Theoden",
    scan_speed_per_item=2.0,
    break_time=15.0,
    work_until_break=90.0,
    debug_logging=True,
)
```

Since we supplied a default for the `items_scanned` state, we do not need to include it. We did supply a default for `work_until_break`, but here we want to modify it. Two inputs defined by the parent `Actor` class are `name` and `debug_logging`. The `name` is required, and `debug_logging` is optional (`False` by default). If turned on, the actor will store any logging information given to `actor.write_to_log()`. See [](features-logging.md) for more details.

Note that all inputs are keyword-argument only for an Actor.

```{important}
All values we supply to the simulation must be in consistent units. There are features to help with this, which are covered later in the documentation. For this example, our time units are in **minutes**.
```

The dataclass-like syntax gives IDEs the ability to suggest the initialization without use needing to make `__init__` methods for all our Actors and subclasses.

```{figure} _static/cashier_actor_hinting.png
:alt: Cashier Initialization Type Hinting
:align: center

VSCode Type Hinting Example
```

Let's also make an Actor for the checkout lane and for the customers.

```{code} python
class CheckoutLane(UP.Actor):
    customer_queue: SIM.Store: UP.ResourceState(default=SIM.Store).create()


class Customer(UP.Actor):
    number_of_items: int
    events: str = UP.State(default="Creation", recording=True)
    payment_method: Literal["cash", "card"] = "card"
```

On the `CheckoutLane`, the `ResourceState` handles initializing SimPy resources with environment references without requiring the user to supply `env` on each init. It also allows default values for capacity or initial levels, which simplifies actor instantiation for default cases. See [](features-states.md) for more information about resource states.

The `events` state will track when things happen to the customer through recording. The payment method state is typed with the `Literal` which will help our type checker enforce values on instantiation. If you want active validation, you can use `type_check_each` in the `State` initialization:

```{code} python
:caption: Type checking at runtime with States.

class Customer(UP.Actor):
    ...
    payment_method: Literal["cash", "card"] = UP.State(
        default="card",
        type_check_each=True
    ).create()

c = Customer(...)
# This will raise a TypeError
c.payment_method = "bitcoin"
```

## Actor Knowledge

`Actor` classes also have a feature called 'knowledge'. This is a specialized `State` that provides an interface for updating `Actor` information with override and existence checks. While we could avoid knowledge and use only states, some of its features are useful for more complicated task flows. An example is covered in [](features-knowledge.md).

Each day our Cashier needs to know which lane they are in, and when their shift end time is. Let's create a dataclass that shows that knowledge:

```{code} python
:caption: Cashier Knowledge.

@dataclass
class CashierKnow(UP.Knowledge):
    lane: CheckoutLane
    end_time: float
```

That knowledge is added to the Cashier (or any actor) in this way:

```{code} python
:caption: Assigning Knowledge to an Actor.

class Cashier(UP.Actor):
    ...
    knowledge: CashierKnow = UP.State(
        default_factory=CashierKnow.make_blank
    ).create()
```

Knowledge allows blank information, and the `make_blank` input to the factory for the state tells `UPSTAGE` that we don't need the knowledge to be set at instantiation time. If we were to ask for `cashier.knowledge.lane` before it was set, we would see an `EMPTY_KNOWLEDGE` object.

There are methods on `Actor`s and `Task`s that read and modify knowledge:

* `Task.set_actor_knowledge(actor, name, value, overwrite: bool)`
* `Actor.set_knowledge(name, value, overwrite: bool)`
* `Actor.get_knowledge(name, value, must_exist: bool)`

The checks allowed through the get and set methods are not required, but allow us to raise errors if our expectations about the state of knowledge are not met.

## Scenario Planning: Tasks and Networks

We want the cashier to do a series of tasks:

1. Show up to work
2. Go to the checkout lane
3. Wait for a customer OR break time
4. If customer: Scan items and receive payment
5. If break: take a break, then return to wait
6. On store closing, leave

It's helpful to make a diagram of the flow:

```{mermaid}
flowchart LR
  A[Arrive]
  W[(Wait)]
  C[Serve Customer]
  B[Break Time]
  CL[Close]
  A -->|Start| W
  W --> C
  C --> W
  W --> B
  B --> W
  B --> CL
```

Customers will arrive at some rate we can define, and the checkout line will exist to provide the queue between the cashier and the customers.

## Task Creation

Let's define the tasks that the cashier will perform. `Task`s are how UPSTAGE interacts with the underlying SimPy event queue. The events supplied by UPSTAGE are the same as the SimPy versions, but handle supplying the environment and other convenience features.

* `UP.Timeout` -> `env.timeout`
* `UP.AnyOf` and `UP.AllOf` match `SimPy`
* `UP.Event` -> `simpy.Event`
* Convenience methods for timeout creation:
  * `UP.make_timeout`: Make a timeout, optionally defining time units.
  * `UP.make_timeout_until`: Make a timeout that means "succeed at this time"
  * `UP.make_random_timeout`: Make a uniform random timeout
  * `UP.make_timeout_or_event`: Make a wait for an event to succeed or a timeout to hit. This handles cancelling the other event (e.g. wait for a gas pump to open or leave after 15 minutes).

The primary reason to use the `UPSTAGE` versions is to avoid needing to retrieve and supply the `env` object to events. If you still want it, it is available in all tasks and actors with `self.env`.

See [](features-events.md) for more information on the features provided by the events.

```{note}
In SimPy, a process can yield other processes, and you can create deep nests of processes. In UPSTAGE, it is preferred to force the user to think in terms of interruptible tasks and avoid brittle practices of multiple process yielding. Instead of nesting processes, create a clear flow of tasks.
```

Here are the definitions of the Cashier's tasks:

```{code} python
from upstage_des.base import TASK_GEN

class Arrive(UP.DecisionTask):
    def make_decision(self, *, actor: Cashier) -> None:
        # find the manager and pick a lane
        manager: Manager = UP.get_entities_by_class("Manager")[0]
        lane = UP.get_stage().random.choice(manager.lanes)
        actor.knowledge.lane = lane
        actor.knowledge.end_time = manager.doors_close_hrs
        actor.time_worked = 0.0


class WaitInLane(UP.Task):
    def task(self, *, actor: Cashier) -> UP.TASK_GEN:
        lane = actor.knowledge.lane

        actor.activate_linear_state("time_worked", 1.0, task=self)
        time_of_break = actor.get_time_for_state_goal(
            "time_worked",
            actor.work_until_break,
        )
        assert time_of_break is not None

        # Note the helpers from UPSTAGE.
        # This will auto-cancel the get event if the timeout hits
        timeout = UP.make_timeout_until(until_time=time_of_break)
        result: UP.EvtOrTimeout = yield UP.make_timeout_or_event(
            timeout,
            lane.customer_queue.get(),
        )

        actor.deactivate_all_states(task=self)

        if result.winner == "Timeout":
            # go on break
            self.set_actor_task_queue(actor, ["Break"])
            return

        customer: Customer = UP.get_event_value(result.get_event())
        customer.events = "Starting"
        for _ in range(customer.number_of_items):
            yield UP.Timeout(actor.scan_speed_per_item)
            actor.items_scanned += 1
        actor.write_to_log(
            "%s used %s to pay",
            customer.name,
            customer.payment_method,
        )
        customer.events = "Ending"


class Break(UP.Task):
    def task(self, *, actor: Cashier) -> UP.TASK_GEN:
        # Reset time worked, wait for the break time to end.
        actor.time_worked = 0.0
        time_until_end = actor.knowledge.end_time - self.env.now
        
        if time_until_end < actor.break_time:
            # Closing time!
            self.set_actor_task_queue(actor, ["Close"])
        else:
            yield UP.Wait(actor.break_time)


class Close(UP.Task):
    def task(self, *, actor: Cashier) -> UP.TASK_GEN:
        # Don't do anything, just be done with an infinite hold.
        yield UP.Event()
```

The tasks are simple, in that the cashier shows up, gets a lane and an end time, then waits for customers. When it sees a customer, the items are scanned, but the time for a break is reached in the `customer_get | timeout` yield, then the cashier takes a break and will go back to work after. If the end of the day is near, the cashier will leave.

Note that there is a `Task` that interacts with the event queue, and a `DecisionTask` that has a different method name that does not interact with the event queue. The purpose of the `DecisionTask` is to put a block in the task network that doesn't use the clock. Like many `UPSTAGE` features, that behavior could be put inside a larger task, but the preference is for tasks to be as small as possible.

## Task Network Creation and Visualization

Only some of those tasks give explicit information about what to do next. We must define the overall rules for how the `Cashier` can use its tasks. The flow of tasks is defined in a `TaskNetwork`:

```{code} python
cashier_network = UP.TaskNetworkFactory(
    "CashierNet",
    task_classes={
        Arrive: UP.TaskLinks(
            default=WaitInLane,
            allowed=[WaitInLane],
        ),
        WaitInLane: UP.TaskLinks(
            default=WaitInLane,
            allowed=[Break, WaitInLane],
        ),
        Break: UP.TaskLinks(
            default=WaitInLane,
            allowed=[WaitInLane, Close],
        ),
        Close: UP.TaskLinks(
            default=None,
            allowed=[],
        )
    },
)
```

The `task_classes` input defines the links that can come from each task class that is part of the network. Default links will be selected if no other information is given. Loops can be created this way, which is how `WaitInLane` is repeated. The `allowed` input lets the user supply the possible tasks that are allowed to be set in the queue after the key task.

Using the built-in visualization helper for task networks:

```{code} python
from upstage_des.utils.task_net_viz import to_mermaid

mmd_str = to_mermaid(cashier_network)
```

creates this diagram:

```{mermaid}
%%{init: { 'layout': 'dagre' } }%%
flowchart TB
    Arrive["Arrive"]
    WaitInLane["WaitInLane"]
    Break["Break"]
    Close["Close"]
    Arrive --> WaitInLane
    WaitInLane -.-> Break
    WaitInLane --> WaitInLane
    Break --> WaitInLane
    Break -.-> Close

    subgraph Legend[ ]
        direction LR
        L1[ ] -->|default| L2[ ]
        L3[ ] -.->|allowed| L4[ ]
    end
    style Legend fill:none,stroke:#ccc
    style L1 fill:none,stroke:none,width:0px
    style L2 fill:none,stroke:none,width:0px
    style L3 fill:none,stroke:none,width:0px
    style L4 fill:none,stroke:none,width:0px
```

The solid lines display the default, and the dotted show allowed transitions.

A task network is instantiated from the factory and added to an actor in this way:

```{code-block} python
net = cashier_network.make_network()
cashier.add_task_network(net)
cashier.start_network_loop(net.name, "Arrive")
```

The network loop is started at the "Arrive" task, but that input could be modified or left blank to wait for something else to modify the actor's task queue.

## Spawn Customers and Run

Customer spawning will be kept as a simple simpy process that uses a few `UPSTAGE` features:

```{code-block} python
def customer_spawning(
    n_cust: int,
    every: tuple[float, float],
    rng: Random,
    lane: CheckoutLane,
) -> UP.SIMPY_GEN:
    """Create customers."""
    for i in range(n_cust):
        yield UP.make_random_timeout(*every)
        cust = Customer(
            name=f"Customer {i}",
            number_of_items=rng.randint(10, 60),
            payment_method=rng.choice(["cash", "card"])
        )
        yield lane.customer_queue.put(cust)
```

This should be a `Task` associated with a simple `Actor` to future-proof yourself to newer or more complicated customer arrival methods. Or even a task network for each customer. For example purposes, this is sufficient.

To run the simulation, every actor must be created inside an `EnvironmentContext`, which handles global values like the random number generator, and other data.

```{code-block} python
    # A logging interface exists, should you want it.
    import logging
    logging.getLogger("upstage_des").setLevel(logging.INFO)
    logging.basicConfig()

    with UP.EnvironmentContext(random_seed=345871) as env:
        cashier = Cashier(
            name="Theoden",
            scan_speed_per_item=5 / 3600.,
            break_time=15.0 / 60,
            work_until_break=2.0,
            debug_logging=True,
        )
        assert cashier.knowledge.lane is UP.EMPTY_KNOWLEDGE

        line = CheckoutLane(
            name="Aise 1",
        )

        manager = Manager(
            name="Manage",
            doors_close_hrs=17.0,
            lanes=[line],
        )        

        net = cashier_network.make_network()
        cashier.add_task_network(net)
        cashier.start_network_loop(net.name, "Arrive")

        env.process(
            customer_spawning(
                n_cust=20,
                every=[0.1, 0.2],
                rng=UP.get_stage().random,
                lane=line
            )
        )
        env.run()
        print(f"Time of completion: {env.now:.3f}")
        print(f"Total items scanned: {cashier.items_scanned}")
        print(cashier._state_histories["items_scanned"]

>>> Time of completion: 18.632
>>> Total items scanned: 635
>>> deque([(0.0, 0), (0.18865195806597226, 1), (0.19004084695486115, 2), (0.19142973584375003, 3),...
```

When the actors are created, the networks/processes started, and the sim run until no more events exists, the simulation has tracked 635 items being scanned. The recorded data for each item scanned gives us exact times when the count changed.

## Closing Notes

This has been a very simplified simulation meant to display the key features of UPSTAGE: Actors, States, Events, Tasks, and Task Networks. The rest of the documentation will explain more details about those features that allow us to build more complicated/interacting simulations.

The bank renege and the movie renege examples from the SimPy documentation are reproduced as UPSTAGE simulations in the tests as well to follow along with.
