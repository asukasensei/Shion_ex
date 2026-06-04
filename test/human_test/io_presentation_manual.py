from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from avatar.web_server import AvatarServer
from behaviour.generate_voice_avatar import BehaviourPlanner
from channel.qq import QQChannel
from contracts.presentation import TextChunk
from contracts.response import new_agent_response
from input.input import push_user_text
from input.voice_input.collect import VoiceCollector
from input.voice_input.handle_voice import VoiceInputHandler
from message.message_bus import MessageBus
from voice.generate_voice import VoiceGenerator


def timed(label: str, func):
    started = time.perf_counter()
    result = func()
    elapsed_ms = (time.perf_counter() - started) * 1000
    print(f"{label}: {elapsed_ms:.2f} ms")
    return result


def main() -> None:
    bus = MessageBus()
    cli_message = timed("input.cli", lambda: push_user_text("manual hello", bus, user_id="01"))
    print(f"cli message: {cli_message.message_id} -> bus size {bus.size()}")

    collector = VoiceCollector([b"manual voice text"])
    collector.start()
    audio = timed("voice.collect", collector.collect_once)
    if audio and collector.should_dispatch(audio):
        handler = VoiceInputHandler()
        text = timed("voice.transcribe", lambda: handler.transcribe(audio))
        voice_message = handler.to_message(text, [], user_id="01", channel_id="cli")
        bus.push(voice_message)
        print(f"voice message: {voice_message.message_id} -> bus size {bus.size()}")

    qq = QQChannel()
    qq.enqueue_mock_message("qq hello", user_id="qq-1")
    qq.start()
    qq_messages = timed("channel.qq.poll", qq.poll)
    for message in qq_messages:
        bus.push(message)
    qq.send("qq-1", "qq reply", {"manual": True})
    print(f"qq polled: {len(qq_messages)} sent: {len(qq.sent)}")

    response = new_agent_response(
        trace_id="trace-manual",
        final_text="manual agent reply",
        emotion_hint={"mood": "gentle"},
        reply_intent="chat",
    )
    planner = BehaviourPlanner()
    plan = timed(
        "behaviour.plan",
        lambda: planner.build_plan(response, [TextChunk(index=0, text=response.final_text)], "cli"),
    )
    audio_paths = timed("voice.generate", lambda: VoiceGenerator().generate(plan.voice))
    timed("voice.play", lambda: VoiceGenerator().play(audio_paths))
    avatar = AvatarServer()
    avatar.start()
    timed("avatar.post", lambda: avatar.post_avatar_plan(plan.avatar))
    print(f"avatar events: {len(avatar.events)}")
    png_avatar = AvatarServer(config={"mode": "png", "enabled": True})
    png_avatar.start()
    timed("avatar.png.post", lambda: png_avatar.post_avatar_plan(plan.avatar))
    png_event = png_avatar.last_event or {}
    png_result = png_event.get("render_result") if isinstance(png_event, dict) else None
    if isinstance(png_result, dict):
        print(f"avatar png image: {png_result.get('image_path')}")
    if png_avatar.last_error:
        print(f"avatar png error: {png_avatar.last_error}")
    png_avatar.stop()


if __name__ == "__main__":
    main()
