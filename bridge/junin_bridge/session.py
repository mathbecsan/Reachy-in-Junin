"""One realtime conversation: turn detection, transcription, the teacher model and speech, per websocket."""

import asyncio
import base64
import json
import logging
import os
import re
import time
import unicodedata
import uuid
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

import numpy as np

from junin_bridge.expressive import SentenceSplitter, parse_tagged_sentence, tag_instructions
from junin_bridge.languages import LanguageVoice
from junin_bridge.llm import HistoryItem, TeacherModel, TextChunk, ToolCall
from junin_bridge.speech import PCM, SAMPLE_RATE

logger = logging.getLogger(__name__)

EXPRESS_TOOL = "express"
_AUDIO_CHUNK_SAMPLES = SAMPLE_RATE // 4  # 250 ms per audio delta
_PREROLL_CHUNKS = 10  # keep ~300 ms before speech onset so first syllables are not cut


# Speech recognition rarely spells the robot's name right, so accept the usual misspellings.
_NAME = r"(reachy|richi|richy|richie|ritchie|rechi|rishi)"
_PAUSE_RE = re.compile(rf"\b{_NAME}\b.*\b(pausa|silencio|espera|callate|alto|stop|pause|wait|quiet)\b")
_RESUME_RE = re.compile(rf"\b{_NAME}\b.*\b(continua|continuamos|sigue|seguimos|despierta|vuelve|continue|resume)\b")


def _env_float(name: str, default: float) -> float:
    return float(os.getenv(name, str(default)))


def teacher_command(transcript: str) -> str | None:
    """Return "pause" or "resume" when the teacher addresses Reachy with one of the control phrases."""
    plain = unicodedata.normalize("NFKD", transcript.lower()).encode("ascii", "ignore").decode()
    plain = re.sub(r"[^a-z ]+", " ", plain)
    if _RESUME_RE.search(plain):
        return "resume"
    if _PAUSE_RE.search(plain):
        return "pause"
    return None


class SpeechDetector(Protocol):
    """Streaming voice activity detection on 16 kHz PCM."""

    def process(self, audio: PCM, sample_rate: int) -> bool:
        """Return whether someone is speaking now."""
        ...


class EnergyDetector:
    """Adaptive-threshold fallback when Silero (from the conversation app) is not importable."""

    def __init__(self, ratio: float = 3.0) -> None:
        """Start with a quiet-room noise floor."""
        self.noise_floor = 200.0
        self.ratio = ratio
        self._speaking_until = 0.0

    def process(self, audio: PCM, sample_rate: int) -> bool:
        """Speech when energy rises well above the slowly tracked noise floor, held 400 ms."""
        rms = float(np.sqrt(np.mean(audio.astype(np.float32) ** 2))) if audio.size else 0.0
        now = time.monotonic()
        if rms > self.noise_floor * self.ratio:
            self._speaking_until = now + 0.4
        else:
            self.noise_floor = 0.95 * self.noise_floor + 0.05 * max(rms, 50.0)
        return now < self._speaking_until


def make_detector() -> SpeechDetector:
    """Reuse the conversation app's Silero VAD when installed alongside, else the energy fallback."""
    try:
        from reachy_mini_conversation_app.audio.local_vad import SileroVAD

        silero = SileroVAD()

        class _Silero:
            def process(self, audio: PCM, sample_rate: int) -> bool:
                return silero.process(audio, sample_rate)

        return _Silero()
    except (ImportError, OSError, ValueError) as exc:
        logger.warning("Silero VAD unavailable (%s); using energy-based detection", exc)
        return EnergyDetector()


Send = Callable[[dict[str, Any]], Awaitable[None]]


class RealtimeSession:
    """Speaks the subset of the OpenAI Realtime protocol the Reachy Mini conversation app uses."""

    def __init__(
        self,
        send: Send,
        languages: dict[str, LanguageVoice],
        teacher: TeacherModel,
        detector: SpeechDetector | None = None,
    ) -> None:
        """Wire the outgoing event sink, language voices and teacher model."""
        self._send = send
        self.languages = languages
        self.teacher = teacher
        self.detector = detector or make_detector()
        self.instructions = ""
        self.tools: list[dict[str, Any]] = []
        self.language = os.getenv("JUNIN_DEFAULT_LANGUAGE", "es")
        self.history: list[HistoryItem] = []
        self.end_of_turn_s = _env_float("JUNIN_END_OF_TURN_S", 0.6)  # children pause to find words
        self.barge_in_min_s = _env_float("JUNIN_BARGE_IN_MIN_S", 0.5)  # ignore Reachy's own echo
        self.proactive_s = _env_float("JUNIN_PROACTIVE_S", 240.0)
        self._preroll: deque[PCM] = deque(maxlen=_PREROLL_CHUNKS)
        self._utterance: list[PCM] = []
        self._in_speech = False
        self._speech_announced = False
        self._silence_s = 0.0
        self._speech_s = 0.0
        self._response_task: asyncio.Task[None] | None = None
        self._response_id: str | None = None
        self._playback_until = 0.0
        self._last_activity = time.monotonic()
        self._proactive_task: asyncio.Task[None] | None = None
        self._running_calls: set[str] = set()
        self._turn_tasks: set[asyncio.Task[None]] = set()
        self.paused = False
        # Children's words stay out of the logs unless a study protocol with consent asks for them.
        self.log_transcripts = os.getenv("JUNIN_LOG_TRANSCRIPTS", "false").lower() == "true"

    async def send(self, event: dict[str, Any]) -> None:
        """Emit one server event with a fresh event id."""
        await self._send({"event_id": f"event_{uuid.uuid4().hex[:16]}", **event})

    @property
    def voice(self) -> LanguageVoice:
        """Voice for the session language, falling back to Spanish."""
        return self.languages.get(self.language) or self.languages["es"]

    async def start(self) -> None:
        """Announce the session and start the proactive classroom timer."""
        await self.send({"type": "session.created", "session": self._session_view()})
        if self.proactive_s > 0:
            self._proactive_task = asyncio.create_task(self._proactive_loop())

    async def close(self) -> None:
        """Cancel background work."""
        for task in (self._response_task, self._proactive_task, *self._turn_tasks):
            if task is not None:
                task.cancel()

    def _session_view(self) -> dict[str, Any]:
        return {
            "type": "realtime",
            "object": "realtime.session",
            "id": "sess_junin",
            "instructions": self.instructions,
            "audio": {"input": {"transcription": {"language": self.language}}},
        }

    async def handle(self, event: dict[str, Any]) -> None:
        """Dispatch one client event."""
        kind = event.get("type")
        if kind == "session.update":
            self._update_session(event.get("session") or {})
            await self.send({"type": "session.updated", "session": self._session_view()})
        elif kind == "input_audio_buffer.append":
            audio = np.frombuffer(base64.b64decode(event.get("audio", "")), dtype=np.int16)
            await self._on_audio(audio)
        elif kind == "input_audio_buffer.clear":
            self._utterance.clear()
            self._in_speech = False
        elif kind == "conversation.item.create":
            await self._add_item(event.get("item") or {})
        elif kind == "response.create":
            await self._start_response()
        elif kind == "response.cancel":
            await self._cancel_response()
        else:
            logger.debug("Ignoring client event %s", kind)

    def _update_session(self, session: dict[str, Any]) -> None:
        if "instructions" in session:
            self.instructions = session["instructions"] or ""
        if "tools" in session:
            self.tools = [
                {"name": t["name"], "description": t.get("description", ""), "parameters": t.get("parameters")}
                for t in session["tools"] or []
                if t.get("type", "function") == "function"
            ]
        language = (((session.get("audio") or {}).get("input") or {}).get("transcription") or {}).get("language")
        if language and (language != "auto" or "auto" in self.languages):
            if language not in self.languages:
                logger.warning("No voice configured for %r; speaking Spanish", language)
            self.language = language
        logger.info("Session language=%s voice=%s/%s", self.language, self.voice.stt.name, self.voice.tts.name)

    async def _add_item(self, item: dict[str, Any]) -> None:
        item_id = item.get("id") or f"item_{uuid.uuid4().hex[:12]}"
        if item.get("type") == "function_call_output":
            self._running_calls.discard(item["call_id"])
            self.history.append(HistoryItem("function_call_output", call_id=item["call_id"], text=item["output"]))
        elif item.get("type") == "message":
            text_parts, images = [], []
            for part in item.get("content") or []:
                if part.get("type") in ("input_text", "text"):
                    text_parts.append(part.get("text", ""))
                elif part.get("type") == "input_image":
                    images.append(base64.b64decode(part["image_url"].split(",", 1)[-1]))
            role = item.get("role", "user")
            self.history.append(HistoryItem("message", role=role, text="\n".join(text_parts), images=images))
        await self.send({"type": "conversation.item.created", "item": {**item, "id": item_id}})

    async def _on_audio(self, audio: PCM) -> None:
        if audio.size == 0:
            return
        duration = audio.size / SAMPLE_RATE
        speaking = self.detector.process(audio, SAMPLE_RATE)
        if speaking and not self._in_speech:
            self._in_speech = True
            self._speech_announced = False
            self._speech_s = 0.0
            self._utterance = list(self._preroll)
        if self._in_speech:
            self._utterance.append(audio)
            self._speech_s += duration if speaking else 0.0
            if not self._speech_announced and self._may_interrupt():
                self._speech_announced = True
                await self.send({"type": "input_audio_buffer.speech_started", "audio_start_ms": 0, "item_id": ""})
                await self._cancel_response()
            self._silence_s = 0.0 if speaking else self._silence_s + duration
            if self._silence_s >= self.end_of_turn_s:
                await self._end_turn()
        else:
            self._preroll.append(audio)

    def _may_interrupt(self) -> bool:
        """While Reachy is talking, only sustained speech counts, so its own voice cannot interrupt it."""
        reachy_talking = self._response_task is not None or time.monotonic() < self._playback_until
        return not reachy_talking or self._speech_s >= self.barge_in_min_s

    async def _end_turn(self) -> None:
        utterance = np.concatenate(self._utterance) if self._utterance else np.zeros(0, dtype=np.int16)
        announced = self._speech_announced
        self._in_speech = False
        self._utterance = []
        self._silence_s = 0.0
        if not announced:
            return  # Reachy's echo or a short noise while it talked
        item_id = f"item_{uuid.uuid4().hex[:12]}"
        await self.send({"type": "input_audio_buffer.speech_stopped", "audio_end_ms": 0, "item_id": item_id})
        await self.send({"type": "input_audio_buffer.committed", "item_id": item_id, "previous_item_id": None})
        self._last_activity = time.monotonic()
        # Offline recognition can take seconds; run it aside so the app's microphone stream keeps flowing.
        task = asyncio.create_task(self._transcribe_and_answer(utterance, item_id))
        self._turn_tasks.add(task)
        task.add_done_callback(self._turn_tasks.discard)

    async def _transcribe_and_answer(self, utterance: PCM, item_id: str) -> None:
        transcript = await self.voice.stt.transcribe(utterance)
        if self.log_transcripts:
            logger.info("Heard (%s): %s", self.language, transcript)
        else:
            logger.info("Heard (%s): %d characters", self.language, len(transcript))
        command = teacher_command(transcript)
        if self.paused and command != "resume":
            transcript = ""  # while paused nothing said in the room is shown, kept or answered
        await self.send(
            {
                "type": "conversation.item.input_audio_transcription.completed",
                "item_id": item_id,
                "content_index": 0,
                "transcript": transcript,
            }
        )
        if command == "pause" and not self.paused:
            self.paused = True
            await self._cancel_response()
            logger.info("Paused by the teacher")
            if any(tool["name"] == EXPRESS_TOOL for tool in self.tools):
                await self._emit_call("resp_pause", EXPRESS_TOOL, json.dumps({"gesture": "nod"}))
            return
        if command == "resume" and self.paused:
            self.paused = False
            logger.info("Resumed by the teacher")
            transcript = "[The teacher resumed the session. Say one short sentence to the group and continue.]"
        if transcript and not self.paused:
            self.history.append(HistoryItem("message", role="user", text=transcript))
            await self._start_response()

    async def _start_response(self) -> None:
        if self._response_task is not None:
            await self.send(
                {
                    "type": "error",
                    "error": {
                        "type": "invalid_request_error",
                        "code": "conversation_already_has_active_response",
                        "message": "Conversation already has an active response",
                    },
                }
            )
            return
        self._response_id = f"resp_{uuid.uuid4().hex[:12]}"
        self._response_task = asyncio.create_task(self._respond(self._response_id))

    async def _cancel_response(self) -> None:
        task, response_id = self._response_task, self._response_id
        if task is None:
            return
        task.cancel()
        self._response_task = None
        self._playback_until = 0.0
        await self.send(
            {"type": "response.done", "response": {"id": response_id, "status": "cancelled", "output": []}}
        )

    def _full_instructions(self) -> str:
        if not any(tool["name"] == EXPRESS_TOOL for tool in self.tools):
            return self.instructions
        return f"{self.instructions}\n\n{tag_instructions(self.language)}"

    async def _respond(self, response_id: str) -> None:
        item_id = f"item_{uuid.uuid4().hex[:12]}"
        base = {"response_id": response_id, "item_id": item_id, "output_index": 0, "content_index": 0}
        await self.send(
            {"type": "response.created", "response": {"id": response_id, "status": "in_progress", "output": []}}
        )
        spoken: list[str] = []
        output: list[dict[str, Any]] = []
        language = self.language
        splitter = SentenceSplitter()
        express = any(tool["name"] == EXPRESS_TOOL for tool in self.tools)

        async def speak(sentence: str) -> None:
            nonlocal language
            for segment in parse_tagged_sentence(sentence, language):
                language = segment.language
                if segment.gesture and express:
                    await self._emit_call(response_id, EXPRESS_TOOL, json.dumps({"gesture": segment.gesture}))
                if not segment.text:
                    continue
                voice = self.languages.get(segment.language) or self.voice
                audio = await voice.tts.synthesize(segment.text)
                spoken.append(segment.text)
                await self.send(
                    {"type": "response.output_audio_transcript.delta", **base, "delta": segment.text + " "}
                )
                for start in range(0, audio.size, _AUDIO_CHUNK_SAMPLES):
                    chunk = audio[start : start + _AUDIO_CHUNK_SAMPLES]
                    await self.send(
                        {"type": "response.output_audio.delta", **base, "delta": base64.b64encode(chunk).decode()}
                    )
                self._playback_until = max(self._playback_until, time.monotonic()) + audio.size / SAMPLE_RATE

        try:
            async for event in self.teacher.stream(self._full_instructions(), self.tools, list(self.history)):
                if isinstance(event, ToolCall):
                    self.history.append(
                        HistoryItem("function_call", call_id=event.call_id, name=event.name, arguments=event.arguments)
                    )
                    output.append({"type": "function_call", "call_id": event.call_id, "name": event.name})
                    self._running_calls.add(event.call_id)
                    await self._emit_call(response_id, event.name, event.arguments, event.call_id)
                elif isinstance(event, TextChunk):
                    for sentence in splitter.feed(event.text):
                        await speak(sentence)
            for sentence in splitter.flush():
                await speak(sentence)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Response failed")
            await self.send({"type": "error", "error": {"type": "server_error", "code": "", "message": str(exc)}})
        transcript = " ".join(spoken)
        if transcript:
            self.history.append(HistoryItem("message", role="assistant", text=transcript))
            output.append({"type": "message", "role": "assistant", "id": item_id})
            await self.send({"type": "response.output_audio.done", **base})
            await self.send({"type": "response.output_audio_transcript.done", **base, "transcript": transcript})
        self._response_task = None
        self._last_activity = time.monotonic()
        await self.send(
            {
                "type": "response.done",
                "response": {"id": response_id, "status": "completed", "output": output, "metadata": None},
            }
        )

    async def _emit_call(self, response_id: str, name: str, arguments: str, call_id: str | None = None) -> None:
        await self.send(
            {
                "type": "response.function_call_arguments.done",
                "response_id": response_id,
                "item_id": f"item_{uuid.uuid4().hex[:12]}",
                "output_index": 0,
                "call_id": call_id or f"gesture_{uuid.uuid4().hex[:12]}",
                "name": name,
                "arguments": arguments,
            }
        )

    async def _proactive_loop(self) -> None:
        """After a long quiet stretch, let Reachy look around the classroom and re-engage the group."""
        while True:
            await asyncio.sleep(5.0)
            quiet_for = time.monotonic() - max(self._last_activity, self._playback_until)
            busy = self._in_speech or self._response_task is not None or self._running_calls
            if self.paused or busy or quiet_for < self.proactive_s:
                continue
            self._last_activity = time.monotonic()
            self.history.append(
                HistoryItem(
                    "message",
                    role="user",
                    text=(
                        f"[classroom note, not a child speaking: it has been quiet for {int(quiet_for // 60)} "
                        "minutes. If students are writing or the teacher is talking, stay silent: reply with "
                        "nothing. Otherwise turn to look at the group (classroom_scan) and say one short, warm "
                        "sentence that invites them back.]"
                    ),
                )
            )
            await self._start_response()
