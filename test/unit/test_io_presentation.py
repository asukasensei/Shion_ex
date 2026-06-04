import tempfile
import time
import unittest
from pathlib import Path

from avatar.png_renderer import (
    PngAvatarRenderer,
    TkinterPngDisplay,
    _flatten_rgba_for_colorkey,
    _fit_image_size,
    _point_inside,
    _subsample_factor,
)
from avatar.web_server import AvatarServer
from behaviour.generate_voice_avatar import BehaviourPlanner
from channel.qq import QQChannel
from config.config import Config
from contracts.errors import ValidationError
from contracts.message import MediaItem
from contracts.presentation import AvatarPlan, TextChunk, VoicePlan
from contracts.response import new_agent_response
from event.event_bus import EventBus
from input.input import build_user_message, push_user_text
from input.voice_input.collect import VoiceCollector
from input.voice_input.handle_voice import VoiceInputHandler
from message.message_bus import MessageBus
from message.message_factory import from_user_text
from message.message_post import MessagePoster
from runtime.bootstrap import bootstrap_app
from runtime.dispatcher import MessageDispatcher
from storage_client.file_store import FileStore
from ui.config_ui import ConfigUIService
from voice.generate_voice import VoiceGenerator, _default_audio_player


class FailingTTS:
    def synthesize(self, text, voice_config):
        raise RuntimeError("tts down")


class RecordingTTS:
    def synthesize(self, text, voice_config):
        return f"chunk-{voice_config['chunk_index']}.wav"


class MinimalConfig:
    data = {}

    def get_channel(self, channel_id):
        return {"channel_id": channel_id, "enabled": True}

    def get_tts(self):
        return {"enabled": True}

    def get_avatar(self):
        return {"enabled": True}

    def get_storage(self):
        return {}


class ReplyAgent:
    def handle(self, state):
        return new_agent_response(
            trace_id=state.trace_id,
            final_text="agent reply",
            emotion_hint={"mood": "gentle"},
        )

    def handle_task_result(self, message):
        return None


class RecordingVoiceGenerator:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.generated = []
        self.played = []

    def generate(self, plan):
        self.generated.append(plan)
        if self.fail:
            raise RuntimeError("voice failed")
        return ["fake.wav"] if plan.enabled else []

    def play(self, audio_paths):
        self.played.append(list(audio_paths))


class RecordingAvatarServer:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.plans = []

    def post_avatar_plan(self, plan):
        self.plans.append(plan)
        if self.fail:
            raise RuntimeError("avatar failed")


class RecordingPngDisplay:
    def __init__(self):
        self.started = False
        self.stopped = False
        self.hidden = False
        self.shown = []

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def show_image(self, image_path, plan):
        self.shown.append((Path(image_path), plan))

    def hide(self):
        self.hidden = True


class RendererWithDisplayError:
    def __init__(self):
        self.display = type("Display", (), {"last_error": "tk failed to load image"})()
        self.last_error = None

    def render(self, plan):
        return {"image_path": "fake.png", "expression": plan.expression}


class IoPresentationTests(unittest.TestCase):
    def test_cli_input_builds_message_and_pushes_to_bus(self):
        bus = MessageBus()

        message = build_user_message(" hello ", user_id="01")
        pushed = push_user_text("hello again", bus, user_id="01")

        self.assertEqual(message.content.text, "hello")
        self.assertEqual(message.channel_id, "cli")
        self.assertEqual(bus.pop().message_id, pushed.message_id)

    def test_voice_input_collects_transcribes_and_builds_message(self):
        collector = VoiceCollector([b"hello from voice"])
        handler = VoiceInputHandler()

        collector.start()
        audio = collector.collect_once()

        self.assertTrue(collector.should_dispatch(audio))
        text = handler.transcribe(audio)
        message = handler.to_message(
            text,
            [MediaItem(media_id="audio-1", media_type="audio", path="voice.wav")],
            user_id="01",
            channel_id="cli",
        )

        self.assertEqual(text, "hello from voice")
        self.assertEqual(message.type, "voice")
        self.assertEqual(message.content.media[0].media_type, "audio")
        self.assertFalse(collector.should_dispatch(b"\x00\x00"))

    def test_qq_channel_polls_messages_and_records_send(self):
        channel = QQChannel()
        channel.enqueue_mock_message("hi", user_id="qq-1")
        channel.start()

        messages = channel.poll()
        channel.send("qq-1", "reply", {"trace_id": "trace-1"})

        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0].channel_id, "qq")
        self.assertEqual(messages[0].content.text, "hi")
        self.assertEqual(channel.sent[0]["text"], "reply")

    def test_behaviour_planner_builds_complete_plan(self):
        response = new_agent_response(
            trace_id="trace-plan",
            final_text="hello there",
            emotion_hint={"mood": "gentle"},
            reply_intent="chat",
        )
        planner = BehaviourPlanner()

        plan = planner.build_plan(response, [TextChunk(index=0, text="hello there", pause_ms=120)], "cli")
        qq_plan = planner.build_plan(response, [TextChunk(index=0, text="hello there", pause_ms=120)], "qq")

        self.assertEqual(plan.trace_id, "trace-plan")
        self.assertTrue(plan.voice.enabled)
        self.assertTrue(plan.avatar.enabled)
        self.assertEqual(plan.avatar.expression, "smile")
        self.assertFalse(qq_plan.voice.enabled)

    def test_voice_generator_fake_tts_and_failure_are_nonfatal(self):
        response = new_agent_response(trace_id="trace-voice", final_text="hello")
        plan = BehaviourPlanner().build_plan(response, [TextChunk(index=0, text="hello", pause_ms=0)], "cli")
        with tempfile.TemporaryDirectory() as tmp:
            generator = VoiceGenerator(output_dir=tmp)
            paths = generator.generate(plan.voice)

            self.assertEqual(len(paths), 1)
            self.assertTrue(Path(paths[0]).exists())

            failing = VoiceGenerator(FailingTTS(), output_dir=tmp)
            self.assertEqual(failing.generate(plan.voice), [])
            self.assertEqual(failing.last_errors[0]["chunk_index"], 0)

    def test_voice_generator_generates_and_plays_chunks_in_order(self):
        played = []
        generator = VoiceGenerator(RecordingTTS(), player=played.append)
        plan = VoicePlan(
            enabled=True,
            chunks=[
                TextChunk(index=0, text="first"),
                TextChunk(index=1, text="second"),
                TextChunk(index=2, text="third"),
            ],
            voice_config={"tts_parallelism": 2},
        )

        audio_paths = generator.generate_and_play(plan)

        self.assertEqual(audio_paths, ["chunk-0.wav", "chunk-1.wav", "chunk-2.wav"])
        self.assertEqual(played, audio_paths)

    def test_default_audio_player_ignores_non_audio_files_without_opening_apps(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mock-tts.txt"
            path.write_text("not an audio file", encoding="utf-8")

            _default_audio_player(str(path))

    def test_avatar_server_receives_plan(self):
        response = new_agent_response(trace_id="trace-avatar", final_text="hello")
        plan = BehaviourPlanner().build_plan(response, [TextChunk(index=0, text="hello")], "cli")
        server = AvatarServer()

        server.start()
        server.post_avatar_plan(plan.avatar)

        self.assertTrue(server.is_running)
        self.assertEqual(server.last_event["type"], "avatar_plan")
        self.assertEqual(server.last_event["plan"]["display_text"], "hello")

    def test_png_avatar_renderer_resolves_expression_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "happy.png").write_bytes(b"fake-png")
            display = RecordingPngDisplay()
            renderer = PngAvatarRenderer(
                {
                    "expression_dir": str(root),
                    "expressions": {"smile": "happy.png"},
                    "desktop_window": False,
                },
                display=display,
            )

            result = renderer.render(AvatarPlan(enabled=True, expression="smile", display_text="hi"))

            self.assertEqual(Path(result.image_path).name, "happy.png")
            self.assertEqual(result.display_text, "hi")
            self.assertFalse(result.fallback_used)
            self.assertEqual(display.shown[0][0].name, "happy.png")

    def test_png_avatar_renderer_falls_back_for_unknown_expression(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "normal.png").write_bytes(b"fake-png")
            display = RecordingPngDisplay()
            renderer = PngAvatarRenderer(
                {
                    "expression_dir": str(root),
                    "fallback_expression": "normal",
                    "desktop_window": False,
                },
                display=display,
            )

            result = renderer.render(AvatarPlan(enabled=True, expression="sparkle"))

            self.assertEqual(Path(result.image_path).name, "normal.png")
            self.assertTrue(result.fallback_used)

    def test_png_display_reads_window_options_and_scales_images(self):
        display = TkinterPngDisplay(
            {
                "window": {
                    "x": 24,
                    "y": 36,
                    "max_width": 500,
                    "max_height": 300,
                    "scale": 0.5,
                    "draggable": False,
                    "click_through": False,
                    "drag_modifier": "ctrl",
                }
            }
        )

        self.assertEqual((display.x, display.y), (24, 36))
        self.assertEqual((display.max_width, display.max_height), (500, 300))
        self.assertEqual(display.scale, 0.5)
        self.assertFalse(display.draggable)
        self.assertFalse(display.click_through)
        self.assertEqual(display.drag_modifier, "ctrl")
        self.assertEqual(
            _fit_image_size(2000, 1000, max_width=420, max_height=720, scale=1.0),
            (420, 210),
        )
        self.assertEqual(
            _fit_image_size(200, 100, max_width=420, max_height=720, scale=0.5),
            (100, 50),
        )
        self.assertEqual(_subsample_factor(2000, 1000, max_width=420, max_height=720, scale=1.0), 5)
        self.assertTrue(_point_inside(100, 100, 80, 80, 40, 40))
        self.assertFalse(_point_inside(141, 100, 80, 80, 40, 40))

    def test_png_alpha_is_flattened_before_transparent_color_windowing(self):
        from PIL import Image

        image = Image.new("RGBA", (2, 1), (255, 0, 0, 255))
        image.putpixel((1, 0), (0, 0, 0, 0))

        flattened = _flatten_rgba_for_colorkey(image, "#ff00ff")

        self.assertEqual(flattened.mode, "RGB")
        self.assertEqual(flattened.getpixel((0, 0)), (255, 0, 0))
        self.assertEqual(flattened.getpixel((1, 0)), (255, 0, 255))

    def test_config_merges_and_validates_avatar_window_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = FileStore()
            store.atomic_write_json(
                str(root / "config.json"),
                {
                    "avatar": {
                        "window": {
                            "max_width": 360,
                            "drag_modifier": "alt",
                        }
                    }
                },
            )
            config = Config(config_path=root / "config.json", example_path=root / "example.json", file_store=store)

            config.load()
            window = config.get_avatar()["window"]

            self.assertEqual(window["max_width"], 360)
            self.assertEqual(window["max_height"], 720)
            self.assertTrue(window["click_through"])
            self.assertEqual(window["drag_modifier"], "alt")

            store.atomic_write_json(str(root / "bad.json"), {"avatar": {"window": {"drag_modifier": "meta"}}})
            bad_config = Config(config_path=root / "bad.json", example_path=root / "example.json", file_store=store)
            with self.assertRaises(ValidationError):
                bad_config.load()

    def test_avatar_server_png_mode_renders_expression_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "happy.png").write_bytes(b"fake-png")
            display = RecordingPngDisplay()
            renderer = PngAvatarRenderer(
                {"expression_dir": str(root), "desktop_window": False},
                display=display,
            )
            server = AvatarServer(config={"mode": "png"}, renderer=renderer)

            server.start()
            server.post_avatar_plan(AvatarPlan(enabled=True, expression="smile", display_text="hello"))
            server.stop()

            self.assertTrue(display.started)
            self.assertTrue(display.stopped)
            self.assertEqual(server.last_event["mode"], "png")
            self.assertEqual(Path(server.last_event["render_result"]["image_path"]).name, "happy.png")
            self.assertEqual(server.last_event["render_result"]["display_text"], "hello")

    def test_avatar_server_records_png_display_errors(self):
        server = AvatarServer(config={"mode": "png"}, renderer=RendererWithDisplayError())

        server.post_avatar_plan(AvatarPlan(enabled=True, expression="smile", display_text="hello"))

        self.assertEqual(server.last_error, "tk failed to load image")
        self.assertEqual(server.last_event["error"]["error_type"], "PngDisplayError")

    def test_dispatcher_runs_presentation_after_text_reply(self):
        output = []
        voice = RecordingVoiceGenerator()
        avatar = RecordingAvatarServer()
        context = bootstrap_app(
            config=MinimalConfig(),
            main_agent=ReplyAgent(),
            message_poster=MessagePoster(sink=output.append),
            behaviour_planner=BehaviourPlanner(),
            voice_generator=voice,
            avatar_server=avatar,
        )
        dispatcher = MessageDispatcher(context)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-present")

        dispatcher.dispatch_message(message)

        self.assertEqual(output, ["agent reply"])
        self.assertEqual(len(voice.generated), 1)
        self.assertEqual(voice.played, [["fake.wav"]])
        self.assertEqual(len(avatar.plans), 2)
        self.assertEqual(avatar.plans[0].motion, "think")
        self.assertEqual(avatar.plans[1].display_text, "agent reply")
        self.assertEqual(context.runtime_meta["last_presentation_plan"].trace_id, "trace-present")
        self.assertNotIn("presentation_errors", context.runtime_meta)

    def test_dispatcher_runs_real_png_avatar_server_from_main_chain(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "happy.png").write_bytes(b"fake-png")
            output = []
            context = bootstrap_app(
                config=MinimalConfig(),
                main_agent=ReplyAgent(),
                message_poster=MessagePoster(sink=output.append),
                behaviour_planner=BehaviourPlanner(
                    {
                        "voice": {"enabled": False},
                        "avatar": {
                            "enabled": True,
                            "mode": "png",
                            "desktop_window": False,
                            "expression_dir": str(root),
                            "expressions": {"smile": "happy.png"},
                        },
                    }
                ),
                avatar_server=AvatarServer(
                    config={
                        "mode": "png",
                        "desktop_window": False,
                        "expression_dir": str(root),
                        "expressions": {"smile": "happy.png"},
                    }
                ),
                voice_generator=None,
            )

            dispatcher = MessageDispatcher(context)
            dispatcher.dispatch_message(from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-png-main"))
            for _ in range(20):
                event = context.avatar_server.last_event
                if event and event.get("render_result"):
                    break
                time.sleep(0.01)

            self.assertEqual(output, ["agent reply"])
            self.assertEqual(Path(context.avatar_server.last_event["render_result"]["image_path"]).name, "happy.png")
            self.assertNotIn("presentation_errors", context.runtime_meta)

    def test_dispatcher_records_voice_and_avatar_errors_without_blocking_text(self):
        output = []
        context = bootstrap_app(
            config=MinimalConfig(),
            main_agent=ReplyAgent(),
            message_poster=MessagePoster(sink=output.append),
            behaviour_planner=BehaviourPlanner(),
            voice_generator=RecordingVoiceGenerator(fail=True),
            avatar_server=RecordingAvatarServer(fail=True),
        )
        dispatcher = MessageDispatcher(context)
        message = from_user_text("hello", user_id="01", channel_id="cli", trace_id="trace-present-fail")

        dispatcher.dispatch_message(message)

        self.assertEqual(output, ["agent reply"])
        stages = [record["stage"] for record in context.runtime_meta["presentation_errors"]]
        self.assertEqual(stages, ["presentation.avatar.busy", "presentation.avatar", "presentation.voice"])
        self.assertEqual(context.event_bus.size(), 3)

    def test_ui_masks_validates_writes_and_emits_config_updated(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = FileStore(tmp)
            store.atomic_write_json(
                "config.json",
                {
                    "llm": {"provider": "openai", "model": "gpt-5", "api_key": "sk-secret-xyz"},
                    "tts": {"provider": "fake", "model": "local"},
                },
            )
            event_bus = EventBus()
            service = ConfigUIService("config.json", file_store=store, event_bus=event_bus)

            masked = service.read_config()
            updated = service.update_config(
                {"llm": {"api_key": masked["llm"]["api_key"], "model": "gpt-5-mini"}},
                trace_id="trace-config",
            )
            raw = store.read_json("config.json")
            event = event_bus.pop()

            self.assertEqual(masked["llm"]["api_key"], "sk****yz")
            self.assertEqual(updated["llm"]["model"], "gpt-5-mini")
            self.assertEqual(raw["llm"]["api_key"], "sk-secret-xyz")
            self.assertEqual(event.type, "config_updated")
            self.assertEqual(event.trace_id, "trace-config")


if __name__ == "__main__":
    unittest.main()
