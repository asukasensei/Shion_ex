from __future__ import annotations

from typing import Any

from contracts.presentation import AvatarPlan
from runtime.app_context import AppContext


def start_message_dispatcher(context: AppContext) -> None:
    context.logger.start_span("runtime", "lifecycle.message_dispatcher")
    dispatcher = context.message_dispatcher
    if dispatcher is not None and hasattr(dispatcher, "start"):
        dispatcher.start()
        status = "started"
    else:
        status = "missing"
    context.logger.end_span("runtime", "lifecycle.message_dispatcher", {"status": status})


def start_background_worker(context: AppContext) -> None:
    context.logger.start_span("runtime", "lifecycle.background_worker")
    worker = context.background_worker
    if worker is not None and hasattr(worker, "start"):
        worker.start()
        status = "started"
    else:
        status = "missing"
    context.logger.end_span("runtime", "lifecycle.background_worker", {"status": status})


def start_task_worker(context: AppContext) -> None:
    context.logger.start_span("runtime", "lifecycle.task_worker")
    worker = context.task_worker
    if worker is not None and hasattr(worker, "start"):
        worker.start()
        status = "started"
    else:
        status = "missing"
    context.logger.end_span("runtime", "lifecycle.task_worker", {"status": status})


def start_avatar_server(context: AppContext) -> None:
    context.logger.start_span("runtime", "lifecycle.avatar_server")
    server = context.avatar_server
    if server is not None and hasattr(server, "start"):
        server.start()
        status = "started"
    else:
        status = "missing"
    initial_status = _post_initial_avatar_plan(context) if status == "started" else "skipped"
    context.logger.end_span(
        "runtime",
        "lifecycle.avatar_server",
        {"status": status, "initial_avatar": initial_status},
    )


def shutdown(context: AppContext) -> None:
    context.logger.start_span("runtime", "lifecycle.shutdown")
    for worker in (
        context.task_worker,
        context.background_worker,
        context.message_dispatcher,
        context.avatar_server,
    ):
        if worker is not None and hasattr(worker, "stop"):
            worker.stop()
    context.logger.end_span("runtime", "lifecycle.shutdown", {"status": "done"})


def _post_initial_avatar_plan(context: AppContext) -> str:
    server = context.avatar_server
    if server is None or not hasattr(server, "post_avatar_plan"):
        return "missing"
    avatar_config = _avatar_config(context)
    if avatar_config.get("enabled") is False:
        return "disabled"

    expression = str(avatar_config.get("fallback_expression") or "normal").strip() or "normal"
    plan = AvatarPlan(
        enabled=True,
        expression=expression,
        motion="idle",
        display_text="",
        duration_ms=None,
    )
    try:
        server.post_avatar_plan(plan)
    except Exception as error:
        context.runtime_meta.setdefault("presentation_errors", []).append(
            {
                "stage": "avatar.initial",
                "error": str(error),
                "error_type": type(error).__name__,
            }
        )
        context.logger.log_error("runtime", error, {"stage": "avatar.initial"})
        return "failed"
    context.runtime_meta["initial_avatar_plan"] = plan
    return "posted"


def _avatar_config(context: AppContext) -> dict[str, Any]:
    getter = getattr(context.config, "get_avatar", None)
    if not callable(getter):
        return {}
    try:
        value = getter()
    except Exception:
        return {}
    return value if isinstance(value, dict) else {}
