"""Inline tags the teacher model writes to steer Reachy's body and which voice says each sentence.

The model starts a sentence with at most one gesture tag and, when it switches language mid-reply,
a language tag, e.g. ``[celebrate] Allinmi! [es] ¡Muy bien!``. Tags never reach text-to-speech:
gesture tags become calls to the app's ``express`` tool, language tags pick the voice.
A fixed list keeps the model from bracketing real words (learned on Reachy Heartsong).
"""

import re
from dataclasses import dataclass

GESTURES: dict[str, str] = {
    "nod": "a small yes-nod, for agreeing or confirming an answer",
    "happy": "bright antennas and a lift of the head",
    "celebrate": "antennas wiggle and a little dance, for a correct answer or a finished task",
    "curious": "head tilts, antennas perk up, for asking a question",
    "think": "looks up and to the side, antennas slow, before explaining",
    "listen": "leans in toward the speaker, antennas still",
    "encourage": "gentle nods, for a wrong answer or a shy child",
    "wave": "antenna wave, for hello and goodbye",
    "look_paper": "looks down at the table, for writing activities",
    "surprised": "head back, antennas up",
    "point_left": "turns head to the left side of the group",
    "point_right": "turns head to the right side of the group",
}

LANGUAGE_TAGS = ("qu", "cni", "es", "en", "fr")

_TAG_RE = re.compile(r"\[([a-z_]+)\]\s*")
_SENTENCE_END_RE = re.compile(r"(?<=[.!?…])\s+|\n+")


@dataclass
class Segment:
    """One stretch of speech with its language and the gesture to play as it starts."""

    text: str
    language: str
    gesture: str | None = None


def parse_tagged_sentence(sentence: str, language: str) -> list[Segment]:
    """Split one sentence on its tags; unknown tags are dropped so they are never spoken."""
    segments: list[Segment] = []
    gesture: str | None = None
    position = 0
    current_language = language
    for match in _TAG_RE.finditer(sentence):
        before = sentence[position : match.start()].strip()
        if before:
            segments.append(Segment(before, current_language, gesture))
            gesture = None
        tag = match.group(1)
        if tag in GESTURES:
            gesture = tag
        elif tag in LANGUAGE_TAGS:
            current_language = tag
        position = match.end()
    rest = sentence[position:].strip()
    if rest:
        segments.append(Segment(rest, current_language, gesture))
    elif gesture is not None:
        segments.append(Segment("", current_language, gesture))
    return segments


class SentenceSplitter:
    """Accumulate streamed text and release complete sentences for low-latency speech."""

    def __init__(self) -> None:
        """Start with an empty buffer."""
        self._buffer = ""

    def feed(self, text: str) -> list[str]:
        """Add streamed text and return any sentences it completed."""
        self._buffer += text
        parts = _SENTENCE_END_RE.split(self._buffer)
        complete, self._buffer = parts[:-1], parts[-1]
        return [part.strip() for part in complete if part and part.strip()]

    def flush(self) -> list[str]:
        """Return what is left once the stream ends."""
        rest, self._buffer = self._buffer.strip(), ""
        return [rest] if rest else []


def tag_instructions(language: str) -> str:
    """Return the prompt section that teaches the model the tag vocabulary."""
    language = "es" if language == "auto" else language
    gestures = "\n".join(f"- [{name}] {meaning}" for name, meaning in GESTURES.items())
    return (
        "## HOW YOUR BODY AND VOICE FOLLOW YOUR WORDS\n"
        "You are embodied: start most sentences with ONE gesture tag from this list, so your body moves "
        "while you speak. Never invent other tags and never put real words in brackets.\n"
        f"{gestures}\n"
        f"Your main language now is [{language}]. When you switch language inside a reply, put the language "
        f"tag before the switched words ({', '.join(f'[{t}]' for t in LANGUAGE_TAGS)}), and switch back "
        "with the main language tag. Example: [celebrate] Allinmi! [es] ¡Muy bien! [qu] Kunanqa qillqasun."
    )
