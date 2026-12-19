"""Per-language speech chains read from languages.toml (or JUNIN_LANGUAGES_FILE)."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from junin_bridge.speech import (
    ElevenLabsSTT,
    ElevenLabsTTS,
    FallbackSTT,
    FallbackTTS,
    GeminiSTT,
    GoogleSTT,
    GoogleTTS,
    MmsSTT,
    MmsTTS,
    OmnilingualSTT,
    SpeechToText,
    TextToSpeech,
)

DEFAULT_LANGUAGES_FILE = Path(__file__).with_name("languages.toml")


@dataclass
class LanguageVoice:
    """Everything the bridge needs to hear and speak one language."""

    code: str
    name: str
    stt: FallbackSTT
    tts: FallbackTTS


def _build_stt(entry: dict[str, Any], code: str, name: str) -> SpeechToText:
    provider = entry["provider"]
    if provider == "elevenlabs":
        return ElevenLabsSTT(entry.get("language", code), entry.get("model", "scribe_v2"))
    if provider == "google":
        return GoogleSTT(entry["language"], entry.get("model", "default"))
    if provider == "gemini":
        return GeminiSTT(code, name, entry.get("model", "gemini-2.5-flash"))
    if provider == "omnilingual":
        return OmnilingualSTT(entry["code"], entry.get("model", "omniASR_LLM_1B"))
    if provider == "mms":
        return MmsSTT(entry.get("code", code), entry.get("model", "facebook/mms-1b-all"))
    raise ValueError(f"Unknown STT provider {provider!r} for {code}")


def _build_tts(entry: dict[str, Any], code: str) -> TextToSpeech:
    provider = entry["provider"]
    if provider == "elevenlabs":
        return ElevenLabsTTS(entry.get("language", code), entry.get("voice_id"), entry.get("model", "eleven_v3"))
    if provider == "google":
        return GoogleTTS(entry["language"], entry.get("voice"))
    if provider == "mms":
        return MmsTTS(entry["model"], float(entry.get("speaking_rate", 0.9)))
    raise ValueError(f"Unknown TTS provider {provider!r} for {code}")


def load_languages(path: Path | None = None) -> dict[str, LanguageVoice]:
    """Build every configured language's fallback chains."""
    path = path or Path(os.getenv("JUNIN_LANGUAGES_FILE", DEFAULT_LANGUAGES_FILE))
    table = tomllib.loads(path.read_text(encoding="utf-8"))["languages"]
    return {
        code: LanguageVoice(
            code=code,
            name=spec["name"],
            stt=FallbackSTT([_build_stt(e, code, spec["name"]) for e in spec["stt"]]),
            tts=FallbackTTS([_build_tts(e, code) for e in spec["tts"]]),
        )
        for code, spec in table.items()
    }
