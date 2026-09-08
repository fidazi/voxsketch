"""Exercise real adapter orchestration with lightweight stand-ins, never downloaded models."""
import sys
from types import SimpleNamespace

from PIL import Image

from app.core.config import get_settings
from app.ml.image_generation import DiffusionImageGenerationService
from app.ml.speech import WhisperSpeechService


def test_whisper_adapter_uses_config_and_consumes_segments(tmp_path, monkeypatch):
    calls = []
    class Whisper:
        def __init__(self, model, **kwargs):
            calls.append((model, kwargs))
        def transcribe(self, path, **kwargs):
            return iter([SimpleNamespace(text=" A young man "), SimpleNamespace(text="with brown eyes.")]), None
    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=Whisper))
    service = WhisperSpeechService()
    assert service.transcribe(tmp_path / "audio.wav") == "A young man with brown eyes."
    service.transcribe(tmp_path / "audio.wav")
    assert len(calls) == 1
    assert calls[0][1] == {"device": get_settings().whisper_device, "compute_type": get_settings().whisper_compute_type}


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
    assert result.metadata["mode"] == "real"
