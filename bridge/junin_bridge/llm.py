"""The teacher model: Gemini with the app's tools, streamed so speech can start on the first sentence."""

import json
import logging
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Protocol

logger = logging.getLogger(__name__)


@dataclass
class HistoryItem:
    """One conversation item, kept in the realtime protocol's vocabulary."""

    type: str  # "message" | "function_call" | "function_call_output"
    role: str = "user"
    text: str = ""
    images: list[bytes] = field(default_factory=list)
    call_id: str = ""
    name: str = ""
    arguments: str = "{}"


@dataclass
class TextChunk:
    """Streamed reply text."""

    text: str


@dataclass
class ToolCall:
    """A tool the model wants the app to run."""

    name: str
    arguments: str
    call_id: str


class TeacherModel(Protocol):
    """Anything that can stream a reply from instructions, tools and history."""

    def stream(
        self, instructions: str, tools: list[dict[str, Any]], history: list[HistoryItem]
    ) -> AsyncIterator[TextChunk | ToolCall]:
        """Yield reply text and tool calls as they arrive."""
        ...


class GeminiTeacher:
    """Gemini Flash: fast enough for conversation, the strongest Google model family on Quechua text."""

    def __init__(self, model: str | None = None) -> None:
        """Pick the model from JUNIN_LLM_MODEL unless given."""
        from google import genai

        self.model = model or os.getenv("JUNIN_LLM_MODEL", "gemini-2.5-flash")
        self._client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])

    @staticmethod
    def to_contents(history: list[HistoryItem]) -> list[Any]:
        """Convert history to Gemini contents.

        Gemini needs every function call answered in the very next turn, but the app's tools finish later
        (a 2-minute activity timer, a 10-second classroom scan) while children keep talking. So each result is
        moved up next to its call, and a call still running is answered with a "running" placeholder.
        """
        from google.genai import types

        outputs = {item.call_id: item.text for item in history if item.type == "function_call_output"}
        contents: list[types.Content] = []

        def add(role: str, parts: list[types.Part]) -> None:
            if not parts:
                return
            if contents and contents[-1].role == role:
                contents[-1].parts = [*(contents[-1].parts or []), *parts]
            else:
                contents.append(types.Content(role=role, parts=parts))

        def response_part(call: HistoryItem) -> types.Part:
            text = outputs.get(call.call_id)
            try:
                response = json.loads(text) if text is not None else {"status": "still running"}
            except json.JSONDecodeError:
                response = {"result": text}
            if not isinstance(response, dict):
                response = {"result": response}
            return types.Part(
                function_response=types.FunctionResponse(id=call.call_id, name=call.name, response=response)
            )

        index = 0
        while index < len(history):
            item = history[index]
            if item.type == "function_call":
                calls = []
                while index < len(history) and history[index].type == "function_call":
                    calls.append(history[index])
                    index += 1
                add(
                    "model",
                    [
                        types.Part(
                            function_call=types.FunctionCall(
                                id=call.call_id, name=call.name, args=json.loads(call.arguments or "{}")
                            )
                        )
                        for call in calls
                    ],
                )
                add("user", [response_part(call) for call in calls])
                continue
            if item.type == "message":
                parts = [types.Part.from_text(text=item.text)] if item.text else []
                parts += [types.Part.from_bytes(data=image, mime_type="image/jpeg") for image in item.images]
                add("model" if item.role == "assistant" else "user", parts)
            index += 1  # function_call_output items were placed next to their calls (or are gesture results)
        if not contents or contents[-1].role == "model":
            # Gemini answers a user turn; this happens for the greeting and after a proactive check.
            contents.append(types.Content(role="user", parts=[types.Part.from_text(text="(continue)")]))
        return contents

    async def stream(
        self, instructions: str, tools: list[dict[str, Any]], history: list[HistoryItem]
    ) -> AsyncIterator[TextChunk | ToolCall]:
        """Stream Gemini's reply."""
        from google.genai import types

        declarations = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool.get("description", ""),
                parameters_json_schema=tool.get("parameters") or {"type": "object", "properties": {}},
            )
            for tool in tools
        ]
        config = types.GenerateContentConfig(
            system_instruction=instructions,
            tools=[types.Tool(function_declarations=declarations)] if declarations else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            thinking_config=types.ThinkingConfig(thinking_budget=0),
            temperature=0.7,
        )
        stream = await self._client.aio.models.generate_content_stream(
            model=self.model, contents=self.to_contents(history), config=config
        )
        async for chunk in stream:
            for candidate in chunk.candidates or []:
                for part in (candidate.content.parts if candidate.content else None) or []:
                    if part.function_call is not None:
                        yield ToolCall(
                            name=part.function_call.name or "",
                            arguments=json.dumps(part.function_call.args or {}),
                            call_id=part.function_call.id or f"call_{uuid.uuid4().hex[:12]}",
                        )
                    elif part.text and not part.thought:
                        yield TextChunk(part.text)
