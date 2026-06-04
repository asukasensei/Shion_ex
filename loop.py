from __future__ import annotations

from collections.abc import Callable

from input.input import build_user_message
from runtime.app_context import AppContext
from runtime.dispatcher import MessageDispatcher


def run_loop(
    context: AppContext,
    *,
    input_func: Callable[[str], str] = input,
    user_id: str = "01",
    channel_id: str = "cli",
    session_id: str = "default",
) -> None:
    dispatcher = context.message_dispatcher or MessageDispatcher(context)
    inline_dispatch = not getattr(dispatcher, "is_running", False)
    while True:
        try:
            text = input_func("> ")
        except EOFError:
            break
        text = text.strip()
        if text.lower() in {"exit", "quit"}:
            break
        if not text:
            continue
        message = build_user_message(text, user_id=user_id, channel_id=channel_id)
        message.session_id = session_id
        context.message_bus.push(message)
        if inline_dispatch:
            dispatcher.drain()
