# Knowledge

Knowledge stores temporary, named information on an actor. It is useful for
task hand-offs, such as a selected resource or a planned end time. Knowledge
is a `State` with checks for missing values and accidental overwrites.

Define knowledge as a dataclass. Use `make_blank` when an actor can start with
unknown values.

```{code-block} python
from dataclasses import dataclass

@dataclass
class MissionInfo(UP.Knowledge):
    destination: str
    end_time: float

class Pilot(UP.Actor):
    knowledge: MissionInfo = UP.State(
        default_factory=MissionInfo.make_blank,
    ).create()
```

Use these actor methods:

* `set_knowledge(name, value, overwrite=False)` stores a value.
* `get_knowledge(name, must_exist=False)` reads a value.
* `get_and_clear_knowledge(name)` reads and clears a value.
* `clear_knowledge(name)` clears a value.

An unset field contains `UP.EMPTY_KNOWLEDGE`. Set `must_exist=True` when a
missing value is an error. Set `overwrite=True` when replacing existing
knowledge is intentional. Tasks provide equivalent helper methods that add
the task name to log messages.

Compare an unset value with `is UP.EMPTY_KNOWLEDGE`. Do not use `None` for
this test because `None` is a valid value that an application can store.

```{code-block} python
with UP.EnvironmentContext():
    pilot = Pilot(name="P1")
    assert pilot.get_knowledge("destination") is UP.EMPTY_KNOWLEDGE
    pilot.set_knowledge("destination", "Base")
    assert pilot.get_and_clear_knowledge("destination") == "Base"
    assert pilot.get_knowledge("destination") is UP.EMPTY_KNOWLEDGE
```

`get_and_clear_knowledge()` requires the value to exist and then resets it to
`EMPTY_KNOWLEDGE`. Use `clear_knowledge()` when clearing an unset field should
not be an error. Actor `set_knowledge()` defaults to allowing overwrite, but
task helper methods default to disallowing overwrite.
