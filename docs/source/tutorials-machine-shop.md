# Machine Shop Model

This page shows how to build a machine shop with `UPSTAGE` and SimPy. The
model uses task networks for machine work and machine repair. It also uses a
SimPy preemptive resource for one repair worker.

The model is based on the [SimPy machine shop
example](https://simpy.readthedocs.io/en/latest/examples/machine_shop.html).

## Imports and parameters

The model uses `UPSTAGE` for actors, states, tasks, and task networks. It uses
SimPy for the repair worker and for the repair worker's other jobs.

```{code-block} python
from dataclasses import dataclass, field

import simpy as SIM
import upstage_des.api as UP


RANDOM_SEED = 42
PROCESSING_MEAN = 10.0
PROCESSING_SIGMA = 2.0
MEAN_TIME_TO_FAILURE = 300.0
REPAIR_TIME = 30.0
OTHER_JOB_TIME = 30.0
NUMBER_OF_MACHINES = 10
SIMULATION_TIME = 4 * 7 * 24 * 60
```

## Random times

Use the random generator in the current `Stage`. This keeps random values
under the control of `EnvironmentContext`.

```{code-block} python
def time_per_part() -> float:
    """Return the time that a machine needs to make one part."""
    random = UP.get_stage().random
    value = random.normalvariate(PROCESSING_MEAN, PROCESSING_SIGMA)
    while value <= 0:
        value = random.normalvariate(PROCESSING_MEAN, PROCESSING_SIGMA)
    return value


def time_to_failure() -> float:
    """Return the time until the next machine failure."""
    random = UP.get_stage().random
    return random.expovariate(1 / MEAN_TIME_TO_FAILURE)
```

The processing time can be negative when the normal distribution produces a
negative value. The loop rejects those values.

## Actor and knowledge

Create one `Machine` actor for each machine. The actor records the number of
parts made and whether the machine is broken.

`Knowledge` stores data that tasks need but that does not represent machine
state. Each machine stores its repair worker and its remaining part time.

```{code-block} python
@dataclass
class MachineKnowledge(UP.Knowledge):
    repairman: SIM.PreemptiveResource
    part_time_left: float = field(default=-1.0)


class Machine(UP.Actor):
    parts_made: int = UP.State(default=0, recording=True).create()
    broken: bool = UP.State(default=False, recording=True).create()
    knowledge: MachineKnowledge = UP.State(
        default_factory=MachineKnowledge.make_blank,
    ).create()
```

## Machine work task

`DoMachineWork` makes parts until a failure interrupts the task. The task saves
the remaining time before the interruption. The next task run can continue the
same part.

```{code-block} python
class DoMachineWork(UP.Task):
    def _get_time_left(self, actor: Machine) -> float:
        time_left = actor.knowledge.part_time_left
        if time_left < 0:
            time_left = time_per_part()
            actor.knowledge.part_time_left = time_left
        return time_left

    def task(self, *, actor: Machine) -> UP.TASK_GEN:
        while True:
            time_left = self._get_time_left(actor)
            self.set_marker("starting work")
            yield UP.Timeout(time_left)
            actor.parts_made += 1
            actor.knowledge.part_time_left = -1.0

    def on_interrupt(self, *, actor: Machine, cause: str) -> UP.InterruptStates:
        actor.broken = True
        elapsed = self.env.now - self.get_marker_time()
        actor.knowledge.part_time_left -= elapsed
        return UP.InterruptStates.END
```

The marker records the start time for the current part. The interrupt handler
uses that marker to calculate the time already spent on the part.

## Repair task

The repair task requests the repair worker. Repair requests have priority over
the other jobs that use the worker.

```{code-block} python
class GetFixed(UP.Task):
    def task(self, *, actor: Machine) -> UP.TASK_GEN:
        request = actor.knowledge.repairman.request(priority=1)
        yield request
        yield UP.Timeout(REPAIR_TIME)
        yield UP.ResourceReleaseEvent(request)
        actor.broken = False
```

`ResourceReleaseEvent` releases the worker after the repair completes.

## Failure task

`DoBreaking` waits for a failure. It interrupts the machine network when the
machine is not already broken.

```{code-block} python
class DoBreaking(UP.Task):
    def task(self, *, actor: Machine) -> UP.TASK_GEN:
        yield self.env.timeout(time_to_failure())
        if not actor.broken:
            actor.interrupt_network("MachineNetwork", cause="Breakage")
```

## Task networks

Create one ordered loop for work and repair. Create a second loop for failures.

```{code-block} python
machine_network = UP.TaskNetworkFactory.from_ordered_loop(
    "MachineNetwork",
    task_classes=[DoMachineWork, GetFixed],
)

break_network = UP.TaskNetworkFactory.from_single_looping(
    "BreakNetwork",
    task_class=DoBreaking,
)
```

The machine network runs work and then repair. The break network continues to
schedule failures while the machine operates.

## Other repair worker jobs

This process represents work that the repair worker performs when no machine
needs repair. A machine repair interrupts this work. The process then resumes
with the remaining job time.

```{code-block} python
def other_jobs(
    env: SIM.Environment,
    repairman: SIM.PreemptiveResource,
) -> UP.SIMPY_GEN:
    while True:
        remaining = OTHER_JOB_TIME
        while remaining > 0:
            with repairman.request(priority=2) as request:
                yield request
                start = env.now
                try:
                    yield env.timeout(remaining)
                    remaining = 0
                except SIM.Interrupt:
                    remaining -= env.now - start
```

The repair task uses priority `1`. Other jobs use priority `2`, so repairs have
higher priority.

## Run the model

Create the repair worker and the machines inside an `EnvironmentContext`.
Attach both networks to each machine. Start each network loop before the
simulation runs.

```{code-block} python
with UP.EnvironmentContext(random_seed=RANDOM_SEED) as env:
    repairman = SIM.PreemptiveResource(env, capacity=1)
    machines = [
        Machine(
            name=f"Machine {index}",
            knowledge=MachineKnowledge(repairman),
        )
        for index in range(NUMBER_OF_MACHINES)
    ]

    for machine in machines:
        network = machine_network.make_network()
        machine.add_task_network(network)
        machine.start_network_loop(network.name, DoMachineWork)

        network = break_network.make_network()
        machine.add_task_network(network)
        machine.start_network_loop(network.name, DoBreaking)

    env.process(other_jobs(env, repairman))
    env.run(until=SIMULATION_TIME)
```

## Check the results

The actor states contain the final simulation values. The data utilities return
the complete recorded state history.

```{code-block} python
for machine in machines:
    assert machine.parts_made > 3000

rows, columns = UP.create_table()
```

The table contains rows for `parts_made` and `broken` for every machine. Each
row has this format:

```text
(entity name, entity type, state name, time, value, activation status)
```

For example, filter the table for one machine as follows:

```{code-block} python
machine_rows = [
    row for row in rows
    if row[0] == "Machine 0"
]
```

The simulation uses the fixed random seed `42`. The seed makes the result
repeatable when the model and its parameters do not change.
