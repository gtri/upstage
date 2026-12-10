# Bank Model

This page shows how to build a version of the `Bank Renege` example from SimPy's documentation. In this example, the customer will leave the line to answer a phone call, but then gets back in the same line. This illustrates different ways of interrupting tasks in `UPSTAGE`.

The top-level imports are:

```{code-block} python
import upstage_des.api as UP
import simpy as SIM
from dataclasses import dataclass

from upstage_des.events import is_event_complete, make_random_timeout
```

## Actors and Data

We make the bank and the customer an actor, along with a simulation data object for well-defined inputs to the simulation runner.

```{code-block} python
@dataclass
class SimulationData:
    new_customers: int = 5
    interval_customers: float = 10.0
    min_patience: float = 15.0
    max_patience: float = 30.0
    counter_slots: int = 1


class Bank(UP.Actor):
    tellers: SIM.Resource = UP.ResourceState(
        default=SIM.Resource,
        default_kwargs={"capacity": 1},
    ).create()


class Customer(UP.Actor):
    bank: Bank
    time_in_bank: float = UP.State(default=0.0).create()
    status: str = UP.State(default="", recording=True).create()
    tolerance: tuple[float, float]
```

## Tasks and Network

```{code-block} python
class CustomerTask(UP.Task):
    def task(self, *, actor: Customer) -> UP.TASK_GEN:
        actor.status = "Entering"
        # UPSTAGE's resource interface is a special object
        # that first yields on getting the resource. When you yield again,
        # it gives the resource back.
        get_teller = actor.bank.tellers.request()
        wait = make_random_timeout(*actor.tolerance)
        st = self.env.now
        yield get_teller | wait
        if is_event_complete(wait):
            actor.status = "Impatient"
            en = self.env.now
            actor.time_in_bank = en - st
        else:
            actor.status = "Teller"
            yield UP.Timeout(10, time_units="minutes")
        
        # No matter what, give the teller back
        yield UP.ResourceReleaseEvent(get_teller)
        
        actor.status = "Leaving"

    def on_interrupt(self, *, actor: Customer, cause: str) -> UP.InterruptStates:
        actor.write_to_log("Interrupting for %s", cause)
        return UP.InterruptStates.RESTART


customer_net = UP.TaskNetworkFactory.from_single_terminating(
    "customer_net",
    task_class=CustomerTask,
)
```

Note the helper on the task network factor to say that the network runs one task, then holds forever in a terminating task. This prevents the customer from doing anything else.

## Other Processes

Here we will use pure SimPy processes, even though the more `UPSTAGE` way of doing tasks would be to give customers a phone message interface and a task network that listens for a call.

Note how the task network introspection is used on the customer to find the right process to interrupt.

```{code-block} python
def customer_leave_line(cust: Customer) -> UP.SIMPY_GEN:
    # For a given customer, kick them out of line.
    rng = UP.get_stage().random
    do_interrupt = rng.random() <= 0.5
    if do_interrupt:
        yield make_random_timeout(*cust.tolerance)
        # This method says we need a task running on a given network
        # name, and that it will raise an error if it doesn't exist.
        task_data = cust.get_must_be_running_task("customer_net")
        if cust.status != "Leaving":
            task_data.process.interrupt("Go to the back of the line")


def spawn_customers(sd: SimulationData, bank: Bank, env: SIM.Environment) -> None:
    for i in range(sd.new_customers):
        cust = Customer(
            name=f"Customer {i}",
            bank=bank,
            tolerance=(sd.min_patience, sd.max_patience)
        )
        t = CustomerTask()
        t.run(actor=cust)
        env.process(customer_leave_line(cust))
```

## Running the Example

Run the example by setting the environment and the `Stage`:

```{code-block} python
sd = SimulationData()

# Tell the sime we will use hours, even though some timeouts
# call out using minutes.
stage = UP.Stage(time_unit="hours")
with UP.EnvironmentContext(stage=stage, random_seed=2365867) as env:
    bank = Bank(
        name="First Bank of UPSTAGE",
        # If you ignored the following line in typing, it would work.
        # tellers={"capacity": sd.counter_slots},
    )
    # If you want type checking to be happy, update your resource
    # initialization to this:
    bank.update_resource("tellers", capacity=sd.counter_slots)
    spawn_customers(sd, bank, env)
    env.run()
    print(env.now)
```

## Gather Data

...
