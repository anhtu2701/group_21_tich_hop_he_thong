from dataclasses import dataclass

from common.errors import ConfigError


@dataclass(frozen=True)
class Topology:
    queue: str
    dlq: str
    binding_key: str | None


TOPOLOGIES = {
    "work_queue": Topology("s1.finance.work", "s1.finance.work.dlq", None),
    "pubsub": Topology("finance.enrolled.q", "finance.enrolled.dlq", "student.enrolled"),
}


def resolve_topology(mode: str) -> Topology:
    try:
        return TOPOLOGIES[mode]
    except KeyError:
        raise ConfigError(f"unknown consume mode {mode!r}") from None
