from __future__ import annotations

from loop import run_loop
from runtime.bootstrap import bootstrap_app
from runtime.lifecycle import (
    shutdown,
    start_avatar_server,
    start_background_worker,
    start_message_dispatcher,
    start_task_worker,
)


def main() -> None:
    context = bootstrap_app()
    try:
        start_message_dispatcher(context)
        start_background_worker(context)
        start_task_worker(context)
        start_avatar_server(context)
        run_loop(context)
    finally:
        shutdown(context)


if __name__ == "__main__":
    main()
