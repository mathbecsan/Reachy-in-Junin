"""Speech-to-text and text-to-speech providers, chained per language with offline fallbacks."""

import asyncio
import base64
import io
import logging
import os
import wave
from functools import lru_cache
from typing import Any, Protocol

import httpx
import numpy as np
from numpy.typing import NDArray

logger = logging.getLogger(__name__)

SAMPLE_RATE = 16000
PCM = NDArray[np.int16]
_HTTP_TIMEOUT = httpx.Timeout(20.0, connect=5.0)


class SpeechToText(Protocol):
    """Turns one finished utterance into text."""

    name: str

    async def transcribe(self, audio: PCM) -> str:
        """Return the transcript of 16 kHz mono PCM audio."""
        ...


class TextToSpeech(Protocol):
    """Turns one sentence into audio."""

    name: str

    async def synthesize(self, text: str) -> PCM:
        """Return 16 kHz mono PCM audio for ``text``."""
        ...


def to_wav(audio: PCM) -> bytes:
    """Wrap PCM samples in a WAV container for upload."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(SAMPLE_RATE)
        wav.writeframes(audio.tobytes())
    return buffer.getvalue()


def from_wav(data: bytes) -> PCM:
    """Read a mono 16-bit WAV, resampling to 16 kHz when needed."""
    with wave.open(io.BytesIO(data), "rb") as wav:
        rate = wav.getframerate()
        samples = np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16)
    return resample(samples, rate)


def resample(samples: PCM, rate: int) -> PCM:
    """Linear resample to 16 kHz; good enough for speech playback on Reachy's speaker."""
    if rate == SAMPLE_RATE or samples.size == 0:
        return samples
    positions = np.linspace(0, samples.size - 1, int(samples.size * SAMPLE_RATE / rate))
    return np.interp(positions, np.arange(samples.size), samples).astype(np.int16)


def _require_env(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value


class ElevenLabsSTT:
    """ElevenLabs Scribe batch transcription."""

    name = "elevenlabs"

    def __init__(self, language: str, model: str = "scribe_v2") -> None:
        """Keep the language hint and model id."""
        self.language = language
        self.model = model

    async def transcribe(self, audio: PCM) -> str:
        """Upload the utterance and return Scribe's text."""
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.post(
                "https://api.elevenlabs.io/v1/speech-to-text",
                headers={"xi-api-key": _require_env("ELEVENLABS_API_KEY")},
                data={"model_id": self.model, "tag_audio_events": "false"}
                | ({"language_code": self.language} if self.language else {}),
                files={"file": ("utterance.wav", to_wav(audio), "audio/wav")},
            )
            response.raise_for_status()
            return str(response.json().get("text", "")).strip()


class GoogleSTT:
    """Google Cloud Speech-to-Text v1 with an API key."""

    name = "google"

    def __init__(self, language: str, model: str = "default") -> None:
        """Keep the BCP-47 language code and model."""
        self.language = language
        self.model = model

    async def transcribe(self, audio: PCM) -> str:
        """Send the utterance inline and join the best alternatives."""
        body = {
            "config": {
                "encoding": "LINEAR16",
                "sampleRateHertz": SAMPLE_RATE,
                "languageCode": self.language,
                "model": self.model,
                "alternativeLanguageCodes": ["es-PE"],
            },
            "audio": {"content": base64.b64encode(audio.tobytes()).decode()},
        }
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.post(
                "https://speech.googleapis.com/v1/speech:recognize",
                params={"key": _require_env("GOOGLE_API_KEY")},
                json=body,
            )
            response.raise_for_status()
            results = response.json().get("results", [])
        return " ".join(r["alternatives"][0]["transcript"] for r in results if r.get("alternatives")).strip()


class GeminiSTT:
    """Gemini audio understanding, prompted to transcribe a child speaking one language mixed with Spanish."""

    name = "gemini"

    def __init__(self, language: str, language_name: str, model: str = "gemini-2.5-flash") -> None:
        """Keep the language and the transcription model."""
        self.language = language
        self.language_name = language_name
        self.model = model

    async def transcribe(self, audio: PCM) -> str:
        """Ask Gemini for a verbatim transcript, empty when nothing intelligible was said."""
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=_require_env("GOOGLE_API_KEY"))
        response = await client.aio.models.generate_content(
            model=self.model,
            contents=[
                types.Part.from_bytes(data=to_wav(audio), mime_type="audio/wav"),
                (
                    f"Transcribe exactly what the child says. They mostly speak {self.language_name} and may mix in "
                    "Spanish. Write each language in its usual spelling (Quechua: official Peruvian alphabet). "
                    "Do not translate. Output only the transcript, or nothing if no words are spoken."
                ),
            ],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        return (response.text or "").strip()


@lru_cache(maxsize=1)
def _mms_asr(model_id: str) -> tuple[Any, Any]:
    from transformers import AutoProcessor, Wav2Vec2ForCTC

    return AutoProcessor.from_pretrained(model_id), Wav2Vec2ForCTC.from_pretrained(model_id)


class MmsSTT:
    """Meta MMS speech recognition running locally, with the per-language adapter (works offline)."""

    name = "mms"

    def __init__(self, code: str, model: str = "facebook/mms-1b-all") -> None:
        """Keep the ISO 639-3 adapter code and the base checkpoint."""
        self.code = code
        self.model = model

    def _run(self, audio: PCM) -> str:
        import torch

        processor, model = _mms_asr(self.model)
        processor.tokenizer.set_target_lang(self.code)
        model.load_adapter(self.code)
        inputs = processor(audio.astype(np.float32) / 32768.0, sampling_rate=SAMPLE_RATE, return_tensors="pt")
        with torch.no_grad():
            logits = model(**inputs).logits
        return str(processor.decode(torch.argmax(logits, dim=-1)[0])).strip()

    async def transcribe(self, audio: PCM) -> str:
        """Run CTC decoding in a worker thread."""
        return await asyncio.to_thread(self._run, audio)


@lru_cache(maxsize=1)
def _omnilingual(model_card: str) -> Any:
    from omnilingual_asr.models.inference.pipeline import ASRInferencePipeline

    return ASRInferencePipeline(model_card=model_card)


class OmnilingualSTT:
    """Meta Omnilingual ASR (Apache-2.0), the only recognizer that lists Asháninka (cni_Latn); runs offline."""

    name = "omnilingual"

    def __init__(self, code: str, model: str = "omniASR_LLM_1B") -> None:
        """Keep the language id (e.g. cni_Latn, quy_Latn, qvw_Latn) and model card."""
        self.code = code
        self.model = model

    def _run(self, audio: PCM) -> str:
        pipeline = _omnilingual(self.model)
        result = pipeline.transcribe(
            [{"waveform": audio.astype(np.float32) / 32768.0, "sample_rate": SAMPLE_RATE}],
            lang=[self.code],
            batch_size=1,
        )
        return str(result[0]).strip()

    async def transcribe(self, audio: PCM) -> str:
        """Run the model in a worker thread."""
        return await asyncio.to_thread(self._run, audio)


class ElevenLabsTTS:
    """ElevenLabs text-to-speech straight to 16 kHz PCM."""

    name = "elevenlabs"

    def __init__(self, language: str, voice_id: str | None = None, model: str = "eleven_v3") -> None:
        """Keep language, voice and model."""
        self.language = language
        self.voice_id = voice_id or os.getenv("ELEVENLABS_VOICE_ID", "")
        self.model = model

    async def synthesize(self, text: str) -> PCM:
        """Request raw PCM for one sentence."""
        if not self.voice_id:
            raise RuntimeError("ELEVENLABS_VOICE_ID is not set")
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.post(
                f"https://api.elevenlabs.io/v1/text-to-speech/{self.voice_id}",
                params={"output_format": "pcm_16000"},
                headers={"xi-api-key": _require_env("ELEVENLABS_API_KEY")},
                json={"text": text, "model_id": self.model, "language_code": self.language},
            )
            response.raise_for_status()
            return np.frombuffer(response.content, dtype=np.int16)


class GoogleTTS:
    """Google Cloud Text-to-Speech with an API key."""

    name = "google"

    def __init__(self, language: str, voice: str | None = None) -> None:
        """Keep the BCP-47 language and optional voice name."""
        self.language = language
        self.voice = voice

    async def synthesize(self, text: str) -> PCM:
        """Return LINEAR16 audio for one sentence."""
        voice: dict[str, str] = {"languageCode": self.language}
        if self.voice:
            voice["name"] = self.voice
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.post(
                "https://texttospeech.googleapis.com/v1/text:synthesize",
                params={"key": _require_env("GOOGLE_API_KEY")},
                json={
                    "input": {"text": text},
                    "voice": voice,
                    "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": SAMPLE_RATE},
                },
            )
            response.raise_for_status()
            return from_wav(base64.b64decode(response.json()["audioContent"]))


@lru_cache(maxsize=4)
def _mms_tts(model_id: str) -> tuple[Any, Any]:
    from transformers import AutoTokenizer, VitsModel

    return AutoTokenizer.from_pretrained(model_id), VitsModel.from_pretrained(model_id)


class MmsTTS:
    """Meta MMS-TTS (VITS) running locally; one small checkpoint per language, works offline."""

    name = "mms"

    def __init__(self, model: str, speaking_rate: float = 0.9) -> None:
        """Keep the checkpoint id; a slightly slow rate helps children follow."""
        self.model = model
        self.speaking_rate = speaking_rate

    def _run(self, text: str) -> PCM:
        import torch

        tokenizer, model = _mms_tts(self.model)
        model.speaking_rate = self.speaking_rate
        inputs = tokenizer(text, return_tensors="pt")
        with torch.no_grad():
            waveform = model(**inputs).waveform[0].numpy()
        samples = (np.clip(waveform, -1.0, 1.0) * 32767).astype(np.int16)
        return resample(samples, int(model.config.sampling_rate))

    async def synthesize(self, text: str) -> PCM:
        """Run VITS in a worker thread."""
        return await asyncio.to_thread(self._run, text)


class FallbackSTT:
    """Try each recognizer in order; the next one covers a missing key or a dropped connection."""

    def __init__(self, providers: list[SpeechToText]) -> None:
        """Keep providers in preference order."""
        self.providers = providers
        self.name = "+".join(p.name for p in providers)

    async def transcribe(self, audio: PCM) -> str:
        """Return the first successful transcript."""
        for provider in self.providers:
            try:
                return await provider.transcribe(audio)
            except Exception as exc:  # noqa: BLE001  providers fail differently (HTTP, auth, missing model)
                logger.warning("STT %s failed, trying next: %s", provider.name, exc)
        return ""


class FallbackTTS:
    """Try each voice in order so Reachy keeps talking when the internet drops."""

    def __init__(self, providers: list[TextToSpeech]) -> None:
        """Keep providers in preference order."""
        self.providers = providers
        self.name = "+".join(p.name for p in providers)

    async def synthesize(self, text: str) -> PCM:
        """Return audio from the first provider that answers."""
        for provider in self.providers:
            try:
                return await provider.synthesize(text)
            except Exception as exc:  # noqa: BLE001  providers fail differently (HTTP, auth, missing model)
                logger.warning("TTS %s failed, trying next: %s", provider.name, exc)
        return np.zeros(0, dtype=np.int16)
