from common.config import load_settings
from common.consumer import run_consumer
from finance.handler import build_handler
from finance.topology import resolve_topology

SERVICE_NAME = "finance"


def main() -> None:
    settings = load_settings()
    topology = resolve_topology(settings.consume_mode)
    run_consumer(
        settings,
        SERVICE_NAME,
        topology.queue,
        topology.dlq,
        build_handler(settings.tuition_per_credit),
        topology.binding_key,
    )


if __name__ == "__main__":
    main()
