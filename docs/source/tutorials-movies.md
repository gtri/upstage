# Movie Theater Model

This page shows how to build a version of the `Movie Renege` example from SimPy's documentation. In this example, moviegoers stand in line to get a ticket, then go watch a movie if they got the ticket. There are several leave conditions that prevents them from seeing the movie.

This example also shows how to use a `Resource` in `UPSTAGE`. The context manager is not necessary, because `UPSTAGE` tasks handle cancellation on their own. For `Resource` returns, this we must remember to release the `Resource` back.

To help remember, `UPSTAGE` tracks every requested `Resource` that goes through the `Task`. If the task ends without that resource being released, an error will be raised. Use the custom `UP.ResourceReleaseEvent` to release the resource and tell the `Task` about it. In the background, `UPSTAGE` will release that resource for you.

The top-level imports are:

```{code-block} python
from dataclasses import dataclass

import simpy as SIM
import upstage_des.api as UP

from upstage_des.events import is_event_complete, make_random_timeout
```

## Actors and Data

We make the movie theater and moviegoers, along with a knowledge object to store information about the moviegoers' preferences..

```{code-block} python
class Theater(UP.Actor):
    counter: SIM.Resource = UP.ResourceState(default=SIM.Resource).create()
    movies: list[str]
    available: dict[str, int]
    sold_out: dict[str, SIM.Event]
    when_sold_out: str = UP.State(default="", recording=True).create()
    num_renegers: dict[str, int]
    sellout: int

    def check_sellout(self, movie: str) -> None:
        if self.available[movie] < self.sellout:
            # Trigger the "sold out" event for the movie
            self.sold_out[movie].succeed()
            self.when_sold_out = movie
            self.available[movie] = 0


@dataclass
class MGKnow(UP.Knowledge):
    theater: Theater
    movie: str
    tickets: int


class Moviegoer(UP.Actor):
    """A buyer of tickets for a movie in a theater."""
    knowledge: MGKnow = UP.State(
        default_factory=MGKnow.make_blank
    ).create()
    saw_movie: bool = UP.State(default=False, recording=True).create()
```

## Tasks and Network

The moviegoer gets 3 tasks. Waiting in line, seeing a movie, and then going home. A task is made for spawning moviegoers to demonstrate single-use tasks.

```{code-block} python
class ArriveAndWait(UP.Task):
    def task(self, *, actor: Moviegoer) -> UP.TASK_GEN:
        theater = actor.knowledge.theater
        movie = actor.knowledge.movie
        n_tickets = actor.knowledge.tickets

        # As we walk up to the counter, look at the "sign"
        if theater.available[movie] == 0:
            actor.write_to_log(f"'{movie}' is sold out when we arrived")
            self.set_actor_task_queue(actor, ["GoHome"])
            return

        req = theater.counter.request()
        yield req | theater.sold_out[movie]
        # If the movie sold out, go home.
        if not is_event_complete(req):
            assert is_event_complete(theater.sold_out[movie])
            theater.num_renegers[movie] += 1
            actor.write_to_log(f"'{movie}' is sold out")
            self.set_actor_task_queue(actor, ["GoHome"])
            yield UP.ResourceReleaseEvent(req)
            return

        # If there aren't enough tickets, go home
        if theater.available[movie] < n_tickets:
            actor.write_to_log(f"Arguing because we can't see {movie}")
            yield UP.Timeout(0.5)
            self.set_actor_task_queue(actor, ["GoHome"])
            yield UP.ResourceReleaseEvent(req)
            return

        theater.available[movie] -= n_tickets
        # For a more complete UPSTAGE example, the theater would be told
        # the number of tickets bought, and this processing would not
        # happen here. That way, if a sellout needed to cause further action
        # it could be implemented in the right spot.
        theater.check_sellout(movie)
        yield UP.ResourceReleaseEvent(req)
        self.set_actor_task_queue(actor, ["WatchMovie"])


class WatchMovie(UP.Task):
    def task(self, *, actor: Moviegoer) -> UP.TASK_GEN:
        yield make_random_timeout(1.5, 2.2)
        self.set_actor_task_queue(actor, ["GoHome"])


class GoHome(UP.TerminalTask): ...


moviegoer_taskfactory = UP.TaskNetworkFactory(
    name="GoToMovies",
    task_classes={
        ArriveAndWait: UP.TaskLinks(default=None, allowed=[WatchMovie, GoHome]),
        WatchMovie: UP.TaskLinks(default=GoHome, allowed=[GoHome]),
        GoHome: UP.TaskLinks(default=None,),
    }
)


class MoviegoerMaker(UP.Task):
    """We don't need a task to do this, but it's possible.
    
    It gives us quick access to the environment, etc.

    Alternatively, we could have made a function to do this and used
    `get_entities_by_class()`, `get_env()`, `get_stage()`, etc. functions
    to also get to the scope of the sim.
    """
    def task(self, *, actor: Theater) -> UP.TASK_GEN:
        n_viewer = 1
        while True:
            rng = self.stage.random
            t_to_next = rng.expovariate(1 / 0.15)
            movie = rng.choice(actor.movies)
            num_tickets = rng.randint(1, 6)
            print(f"{self.env.now + t_to_next:.2f}", movie, num_tickets)
            yield UP.Timeout(t_to_next)
            goer = Moviegoer(
                name = f"Person {n_viewer}",
                knowledge=MGKnow(
                    actor,
                    movie,
                    num_tickets,
                ),
            )
            net = moviegoer_taskfactory.make_network()
            goer.add_task_network(net)
            goer.start_network_loop(net.name, ArriveAndWait)
            n_viewer += 1```
```

The moviegoer's network looks like:

```{mermaid}
%%{init: { 'layout': 'dagre' } }%%
flowchart TB
    Arrive["ArriveAndWait"]
    WatchMovie["WatchMovie"]
    GoHome["GoHome"]
    Arrive -.-> WatchMovie
    Arrive -.-> GoHome
    WatchMovie --> GoHome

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

Note that no default next task forces us to modify the task network, or else `UPSTAGE` will raise an exception.

## Running the Example

Run the example by setting the environment and the `Stage`:

```{code-block} python
TICKETS = 50  # Number of tickets per movie
SELLOUT_THRESHOLD = 2  # Fewer tickets than this is a sellout
SIM_TIME = 120  # Simulate until
movies = ['Python Unchained', 'Kill Process', 'License To GIL']

with UP.EnvironmentContext(random_seed=1209) as env:
    cineplex = Theater(
        name="Fun Time Movie Grill Studio",
        movies = movies,
        available = {k: TICKETS for k in movies},
        sold_out = {k: UP.Event() for k in movies},
        when_sold_out="",
        num_renegers=dict.fromkeys(movies, 0),
        sellout=SELLOUT_THRESHOLD,
    )
    cineplex.update_resource("counter", capacity=1)

    mgm = MoviegoerMaker()
    mgm.run(actor=cineplex)

    env.run(until=SIM_TIME)

    # grab all the moviegoers if you want their data.
    # mgoers: list[Moviegoer] = UP.get_entities_by_class("Moviegoer")

    # Tuned the sim to make some people leave the line.
    assert any(v > 0 for v in cineplex.num_renegers.values())
```

## Gather Data

Data can be gathered directly from the state histories of the actors. The actors can be assembled based on their class or entity names using:

```{code-block} python
mgoers: list[Moviegoer] = UP.get_entities_by_class("Moviegoer")
for goer in mgoers:
    if goer.saw_movie:
        print(goer._state_histories["saw_movie"])
```

That will print the times and values when the `saw_movie` attribute changed.
