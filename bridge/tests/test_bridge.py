"""Drive the bridge with the same OpenAI realtime client the Reachy Mini conversation app uses."""

import asyncio
import base64
import json
from collections.abc import AsyncIterator
from typing import Any

import numpy as np
import pytest
from openai import AsyncOpenAI
from websockets.asyncio.server import serve

from junin_bridge.expressive import SentenceSplitter, parse_tagged_sentence
from junin_bridge.languages import LanguageVoice, load_languages
from junin_bridge.llm import HistoryItem, TextChunk, ToolCall
from junin_bridge.server import make_handler
from junin_bridge.session import RealtimeSession
from junin_bridge.speech import PCM, FallbackSTT, FallbackTTS


class FakeSTT:
    name = "fake"

    def __init__(self, text: str) -> None:
        self.text = text

    async def transcribe(self, audio: PCM) -> str:
        return self.text


class FakeTTS:
    name = "fake"

    def __init__(self, language: str, spoken: list[tuple[str, str]]) -> None:
        self.language = language
        self.spoken = spoken

    async def synthesize(self, text: str) -> PCM:
        self.spoken.append((self.language, text))
        return np.full(8000, 100, dtype=np.int16)


class ScriptedTeacher:
    def __init__(self, replies: list[list[TextChunk | ToolCall]]) -> None:
        self.replies = replies
        self.seen: list[list[HistoryItem]] = []
        self.instructions: list[str] = []

    async def stream(
        self, instructions: str, tools: list[dict[str, Any]], history: list[HistoryItem]
    ) -> AsyncIterator[TextChunk | ToolCall]:
        self.seen.append(history)
        self.instructions.append(instructions)
        for event in self.replies.pop(0):
            yield event


class LoudnessDetector:
    def process(self, audio: PCM, sample_rate: int) -> bool:
        return bool(np.abs(audio).max() > 1000)


def voices(spoken: list[tuple[str, str]], heard: str = "Allillanchu") -> dict[str, LanguageVoice]:
    return {
        code: LanguageVoice(code, code, FallbackSTT([FakeSTT(heard)]), FallbackTTS([FakeTTS(code, spoken)]))
        for code in ("qu", "es")
    }


TOOLS = [
    {"type": "function", "name": "express", "description": "gesture", "parameters": {"type": "object"}},
    {"type": "function", "name": "classroom_scan", "description": "look around", "parameters": {"type": "object"}},
]


async def collect_until_done(conn: Any) -> list[Any]:
    events = []
    async for event in conn:
        events.append(event)
        if event.type == "response.done":
            return events
    return events


@pytest.fixture
async def bridge(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[tuple[AsyncOpenAI, ScriptedTeacher, list[Any]]]:
    monkeypatch.setenv("JUNIN_PROACTIVE_S", "0")
    monkeypatch.setenv("JUNIN_END_OF_TURN_S", "0.2")
    spoken: list[tuple[str, str]] = []
    teacher = ScriptedTeacher([])
    monkeypatch.setattr("junin_bridge.session.make_detector", LoudnessDetector)
    async with serve(make_handler(voices(spoken), lambda: teacher), "127.0.0.1", 0) as server:
        port = next(iter(server.sockets)).getsockname()[1]
        client = AsyncOpenAI(
            api_key="DUMMY", base_url=f"http://127.0.0.1:{port}/v1", websocket_base_url=f"ws://127.0.0.1:{port}/v1"
        )
        yield client, teacher, spoken


async def test_tagged_reply_moves_reachy_and_switches_voice(bridge: Any) -> None:
    client, teacher, spoken = bridge
    teacher.replies.append([TextChunk("[celebrate] Allinmi! [es] ¡Muy "), TextChunk("bien!")])
    async with client.realtime.connect(model="junin") as conn:
        await conn.session.update(
            session={
                "type": "realtime",
                "instructions": "Teach.",
                "tools": TOOLS,
                "audio": {"input": {"transcription": {"language": "qu"}}},
            }
        )
        await conn.conversation.item.create(
            item={"type": "message", "role": "user", "content": [{"type": "input_text", "text": "Hola"}]}
        )
        await conn.response.create()
        events = await collect_until_done(conn)

    calls = [e for e in events if e.type == "response.function_call_arguments.done"]
    assert [(c.name, json.loads(c.arguments)) for c in calls] == [("express", {"gesture": "celebrate"})]
    assert spoken == [("qu", "Allinmi!"), ("es", "¡Muy bien!")]
    transcript = next(e for e in events if e.type == "response.output_audio_transcript.done").transcript
    assert transcript == "Allinmi! ¡Muy bien!"
    assert any(e.type == "response.output_audio.delta" for e in events)
    assert "[celebrate]" in teacher.instructions[0]


async def test_child_speech_is_transcribed_and_answered(bridge: Any) -> None:
    client, teacher, spoken = bridge
    teacher.replies.append([TextChunk("Allillanmi, wawqiy.")])
    speech = base64.b64encode(np.full(1600, 5000, dtype=np.int16).tobytes()).decode()
    silence = base64.b64encode(np.zeros(1600, dtype=np.int16).tobytes()).decode()
    async with client.realtime.connect(model="junin") as conn:
        await conn.session.update(
            session={"type": "realtime", "audio": {"input": {"transcription": {"language": "qu"}}}}
        )
        for frame in [speech] * 5 + [silence] * 4:
            await conn.input_audio_buffer.append(audio=frame)
        events = await collect_until_done(conn)

    kinds = [e.type for e in events]
    assert kinds.index("input_audio_buffer.speech_started") < kinds.index("input_audio_buffer.speech_stopped")
    heard = next(e for e in events if e.type == "conversation.item.input_audio_transcription.completed")
    assert heard.transcript == "Allillanchu"
    assert teacher.seen[0][-1].text == "Allillanchu"
    assert spoken == [("qu", "Allillanmi, wawqiy.")]


async def test_tool_call_and_result_reach_the_model_in_order(bridge: Any) -> None:
    client, teacher, _ = bridge
    teacher.replies += [[ToolCall("classroom_scan", "{}", "call_1")], [TextChunk("Ya los veo a todos.")]]
    async with client.realtime.connect(model="junin") as conn:
        await conn.session.update(session={"type": "realtime", "tools": TOOLS})
        await conn.response.create()
        events = await collect_until_done(conn)
        call = next(e for e in events if e.type == "response.function_call_arguments.done")
        assert call.call_id == "call_1"
        await conn.conversation.item.create(
            item={"type": "function_call_output", "call_id": "call_1", "output": '{"people": 6}'}
        )
        await conn.response.create()
        await collect_until_done(conn)

    second_turn = teacher.seen[1]
    assert [item.type for item in second_turn] == ["function_call", "function_call_output"]


async def test_second_response_while_busy_is_rejected_like_openai() -> None:
    sent: list[dict[str, Any]] = []

    async def send(event: dict[str, Any]) -> None:
        sent.append(event)

    gate = asyncio.Event()

    class SlowTeacher:
        async def stream(self, *_: Any) -> AsyncIterator[TextChunk]:
            await gate.wait()
            yield TextChunk("Hola.")

    session = RealtimeSession(send, voices([]), SlowTeacher(), LoudnessDetector())
    await session.handle({"type": "response.create"})
    await session.handle({"type": "response.create"})
    assert sent[-1]["error"]["code"] == "conversation_already_has_active_response"
    gate.set()
    await session.close()


def test_tags_split_language_and_gesture() -> None:
    segments = parse_tagged_sentence("[happy] Allinmi [es] muy bien [made_up] ya", "qu")
    assert [(s.text, s.language, s.gesture) for s in segments] == [
        ("Allinmi", "qu", "happy"),
        ("muy bien", "es", None),
        ("ya", "es", None),
    ]


def test_sentences_release_as_soon_as_complete() -> None:
    splitter = SentenceSplitter()
    assert splitter.feed("¡Hola! ¿Cómo") == ["¡Hola!"]
    assert splitter.feed(" estás? Bien") == ["¿Cómo estás?"]
    assert splitter.flush() == ["Bien"]


def test_bundled_language_file_builds_every_chain() -> None:
    languages = load_languages()
    assert set(languages) == {"qu", "cni", "auto", "es", "en", "fr"}
    assert languages["cni"].stt.name == "omnilingual+mms"
    assert languages["cni"].tts.name == "mms"


def test_gemini_history_pairs_calls_with_results_and_skips_gesture_results() -> None:
    from junin_bridge.llm import GeminiTeacher

    history = [
        HistoryItem("message", role="user", text="Mira"),
        HistoryItem("function_call", call_id="c1", name="classroom_scan", arguments="{}"),
        HistoryItem("function_call_output", call_id="gesture_x", text='{"status": "ok"}'),
        HistoryItem("function_call_output", call_id="c1", text='{"people": 6}'),
        HistoryItem("message", role="user", images=[b"\xff\xd8jpeg"]),
    ]
    contents = GeminiTeacher.to_contents(history)
    assert [c.role for c in contents] == ["user", "model", "user"]
    response_part, image_part = contents[2].parts
    assert response_part.function_response.name == "classroom_scan"
    assert response_part.function_response.response == {"people": 6}
    assert image_part.inline_data.mime_type == "image/jpeg"


def test_running_tool_gets_a_placeholder_so_children_can_keep_talking() -> None:
    from junin_bridge.llm import GeminiTeacher

    history = [
        HistoryItem("function_call", call_id="t1", name="activity_timer", arguments='{"seconds": 120}'),
        HistoryItem("message", role="user", text="Profe, ¿cómo se escribe allin?"),
    ]
    contents = GeminiTeacher.to_contents(history)
    assert [c.role for c in contents] == ["model", "user"]
    placeholder, question = contents[1].parts
    assert placeholder.function_response.response == {"status": "still running"}
    assert question.text.startswith("Profe")


@pytest.mark.parametrize(
    "heard, command",
    [
        ("Reachy, pausa por favor.", "pause"),
        ("Richi, silencio un momento", "pause"),
        ("Reachy, continúa.", "resume"),
        ("Richy, seguimos", "resume"),
        ("Allillanchu Reachy", None),
        ("Espera, no entiendo", None),
    ],
)
def test_teacher_control_phrases(heard: str, command: str | None) -> None:
    from junin_bridge.session import teacher_command

    assert teacher_command(heard) == command


async def test_paused_reachy_neither_answers_nor_keeps_what_it_hears() -> None:
    sent: list[dict[str, Any]] = []

    async def send(event: dict[str, Any]) -> None:
        sent.append(event)

    stt = FakeSTT("Reachy, pausa")
    languages = {"es": LanguageVoice("es", "es", FallbackSTT([stt]), FallbackTTS([FakeTTS("es", [])]))}
    teacher = ScriptedTeacher([[TextChunk("Seguimos.")]])
    session = RealtimeSession(send, languages, teacher, LoudnessDetector())
    session.language = "es"
    audio = np.zeros(1600, dtype=np.int16)

    await session._transcribe_and_answer(audio, "i1")
    assert session.paused
    stt.text = "Mi papá se llama Juan"
    await session._transcribe_and_answer(audio, "i2")
    heard = [e["transcript"] for e in sent if e["type"] == "conversation.item.input_audio_transcription.completed"]
    assert heard == ["Reachy, pausa", ""]
    assert session.history == [] and teacher.seen == []

    stt.text = "Reachy, continúa"
    await session._transcribe_and_answer(audio, "i3")
    await asyncio.sleep(0.05)
    assert not session.paused
    assert "resumed" in teacher.seen[0][-1].text
    await session.close()


def test_offline_language_file_never_uses_a_cloud_service() -> None:
    from junin_bridge.languages import DEFAULT_LANGUAGES_FILE

    languages = load_languages(DEFAULT_LANGUAGES_FILE.with_name("languages_offline.toml"))
    assert set(languages) == {"qu", "cni", "auto", "es", "en", "fr"}
    for voice in languages.values():
        assert set(voice.stt.name.split("+")) <= {"omnilingual", "mms"}
        assert voice.tts.name == "mms"
