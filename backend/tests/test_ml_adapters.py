"""Exercise real adapter orchestration with lightweight stand-ins, never downloaded models."""
import sys
from types import SimpleNamespace

from PIL import Image

from app.core.config import get_settings
from app.ml.image_generation import DiffusionImageGenerationService
from app.ml.speech import WhisperSpeechService


def test_whisper_adapter_uses_cpu_settings_and_caches_model(tmp_path, monkeypatch):
    calls = []
    transcriptions = []
    class Whisper:
        @classmethod
        def from_pretrained(cls, model, **kwargs):
            calls.append((model, kwargs))
            return cls()
        def to(self, device):
            assert device == get_settings().whisper_device
            return self
        def eval(self):
            pass
        def generate(self, **kwargs):
            transcriptions.append(kwargs)
            return [[1]]
    class Processor:
        @classmethod
        def from_pretrained(cls, model):
            return cls()
        def __call__(self, samples, **kwargs):
            import torch
            assert samples.dtype.name == "float32"
            assert samples.tolist() == [-1.0, 0.0, 0.5]
            assert kwargs["truncation"] is False
            assert kwargs["padding"] == "max_length"
            return SimpleNamespace(input_features=torch.zeros(1, 80, 3000), attention_mask=torch.ones(1, 3000))
        def batch_decode(self, tokens, **kwargs):
            return [" A young man with brown eyes. "]
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(WhisperForConditionalGeneration=Whisper, WhisperProcessor=Processor))
    service = WhisperSpeechService()
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    normalized = tmp_path / "normalized.wav"
    def normalize(_):
        import struct
        import wave
        with wave.open(str(normalized), "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(struct.pack("<hhh", -32768, 0, 16384))
        return normalized
    monkeypatch.setattr(service, "_normalize", normalize)
    assert service.transcribe(audio) == "A young man with brown eyes."
    service.transcribe(audio)
    assert len(calls) == 1
    import torch
    assert calls[0] == ("openai/whisper-" + get_settings().whisper_model, {"torch_dtype": torch.float32, "use_safetensors": True})
    assert all(options["return_timestamps"] is True for options in transcriptions)
    assert not normalized.exists()


def test_whisper_load_failure_logs_cause_and_cleans_wav(tmp_path, monkeypatch, caplog):
    import pytest
    from app.core.audio_errors import AudioProcessingError

    def fail(*args, **kwargs):
        raise ImportError("native dependency blocked by Application Control")
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace(
        WhisperProcessor=SimpleNamespace(from_pretrained=fail), WhisperForConditionalGeneration=object))
    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    normalized = tmp_path / "normalized.wav"
    normalized.write_bytes(b"audio")
    service = WhisperSpeechService()
    monkeypatch.setattr(service, "_normalize", lambda _: normalized)
    with pytest.raises(AudioProcessingError) as raised:
        service.transcribe(audio)
    assert raised.value.code == "WHISPER_MODEL_LOAD_FAILED"
    assert isinstance(raised.value.__cause__, ImportError)
    assert "native dependency blocked" in caplog.text
    assert not normalized.exists()


def test_whisper_transcription_failure_preserves_code(tmp_path, monkeypatch, caplog):
    import pytest
    from app.core.audio_errors import AudioProcessingError

    audio = tmp_path / "audio.wav"
    audio.write_bytes(b"audio")
    normalized = tmp_path / "normalized.wav"
    normalized.write_bytes(b"invalid WAV")
    service = WhisperSpeechService()
    service._model = object()
    monkeypatch.setattr(service, "_normalize", lambda _: normalized)
    with pytest.raises(AudioProcessingError) as raised:
        service.transcribe(audio)
    assert raised.value.code == "WHISPER_TRANSCRIPTION_FAILED"
    assert raised.value.__cause__ is not None
    assert "Transcription failed" in caplog.text
    assert not normalized.exists()


def test_diffusion_adapter_passes_prompts_seed_and_settings(monkeypatch):
    calls = {}
    class Generator:
        def __init__(self, device):
            calls["generator_device"] = device
        def manual_seed(self, seed):
            calls["seed"] = seed
            return self
    class Pipeline:
        @classmethod
        def from_pretrained(cls, model, **kwargs):
            calls["model"] = model
            calls["load"] = kwargs
            return cls()
        def to(self, device):
            calls["device"] = device
            return self
        def enable_attention_slicing(self):
            pass
        def __call__(self, **kwargs):
            calls["inference"] = kwargs
            return SimpleNamespace(images=[Image.new("RGB", (64, 64))], nsfw_content_detected=[False])
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(Generator=Generator, float32="float32"))
    monkeypatch.setitem(sys.modules, "diffusers", SimpleNamespace(StableDiffusionPipeline=Pipeline))
    result = DiffusionImageGenerationService().generate("confirmed prompt", "negative constraints", 12345)
    assert result.content.startswith(b"\x89PNG")
    assert calls["seed"] == 12345
    assert calls["inference"]["prompt"] == "confirmed prompt"
    assert calls["inference"]["negative_prompt"] == "negative constraints"
    assert calls["inference"]["num_inference_steps"] == get_settings().diffusion_steps
    assert calls["inference"]["guidance_scale"] == get_settings().diffusion_guidance_scale
    assert result.metadata["guidance_scale"] == get_settings().diffusion_guidance_scale
    assert result.metadata["mode"] == "real"
