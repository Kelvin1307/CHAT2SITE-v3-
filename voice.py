"""Voice input and output adapters for Chat2Site."""

import asyncio
import os
import tempfile
from pathlib import Path

from dotenv import load_dotenv
from groq import Groq
import edge_tts

load_dotenv()


def _groq_api_key() -> str:
    key = os.getenv("GROQ_API_KEY2") or os.getenv("GROQ_API_KEY")
    if not key:
        raise RuntimeError("GROQ_API_KEY2 is required for voice transcription.")
    return key


def transcribe_audio(uploaded_audio) -> str:
    """Transcribe one Streamlit audio upload with Groq Whisper."""
    audio_bytes = uploaded_audio.getvalue()
    if not audio_bytes:
        return ""

    model = os.getenv("VOICE_STT_MODEL", "whisper-large-v3-turbo")
    filename = getattr(uploaded_audio, "name", "voice_input.wav")
    content_type = getattr(uploaded_audio, "type", None) or "audio/wav"
    client = Groq(api_key=_groq_api_key())
    result = client.audio.transcriptions.create(
        file=(filename, audio_bytes, content_type),
        model=model,
        response_format="text",
    )
    return (getattr(result, "text", None) or str(result)).strip()


def _synthesize_with_edge_tts(text: str) -> bytes:
    voice_name = os.getenv("VOICE_TTS_VOICE", "en-US-JennyNeural")
    output_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as output:
            output_path = Path(output.name)
        communicator = edge_tts.Communicate(text, voice_name)
        asyncio.run(communicator.save(str(output_path)))
        return output_path.read_bytes()
    finally:
        if output_path and output_path.exists():
            output_path.unlink()


def synthesize_speech(text: str) -> bytes:
    """Create one spoken assistant response, or fail for the caller to fall back to text."""
    if not text.strip():
        return b""
    provider = os.getenv("VOICE_TTS_PROVIDER", "edge-tts").lower()
    if provider != "edge-tts":
        raise RuntimeError(f"Unsupported voice TTS provider: {provider}")
    return _synthesize_with_edge_tts(text)
