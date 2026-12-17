from dataclasses import dataclass
from functools import lru_cache
from io import BytesIO
from threading import Lock
from typing import Protocol

from app.core.config import get_settings


@dataclass
class GeneratedImage:
    content: bytes
    metadata: dict


class ImageGenerationService(Protocol):
    def generate(self, prompt: str, negative_prompt: str, seed: int) -> GeneratedImage: ...


class MockImageGenerationService:
    def generate(self, prompt: str, negative_prompt: str, seed: int) -> GeneratedImage:
        from PIL import Image, ImageDraw

        image = Image.new("RGB", (512, 512), "#ece8dc")
        draw = ImageDraw.Draw(image)
        draw.ellipse((170, 90, 342, 310), fill="#bcc8bd")
        draw.rounded_rectangle((110, 315, 402, 475), radius=90, fill="#bcc8bd")
        draw.text((145, 25), "MOCK - WORKFLOW PLACEHOLDER", fill="#173d2d")
        draw.text((175, 485), f"Seed: {seed}", fill="#173d2d")
        buffer = BytesIO()
        image.save(buffer, format="PNG")
        return GeneratedImage(buffer.getvalue(), {"mode": "mock", "model": "placeholder", "width": 512, "height": 512})


class DiffusionImageGenerationService:
    def __init__(self) -> None:
        self._pipeline = None
        self._lock = Lock()

    def generate(self, prompt: str, negative_prompt: str, seed: int) -> GeneratedImage:
        import torch
        from diffusers import StableDiffusionPipeline

        settings = get_settings()
        if settings.diffusion_device not in {"cpu", "cuda"}:
            raise ValueError("DIFFUSION_DEVICE must be cpu or cuda")
        if settings.diffusion_dtype not in {"float32", "float16", "bfloat16"}:
            raise ValueError("Unsupported DIFFUSION_DTYPE")
        if settings.diffusion_device == "cpu" and settings.diffusion_dtype == "float16":
            raise ValueError("Use float32 for CPU diffusion")
        if not settings.diffusion_model_id:
            raise ValueError("Set DIFFUSION_MODEL_ID")
        if any(size < 128 or size > 1024 or size % 8 for size in (settings.diffusion_width, settings.diffusion_height)):
            raise ValueError("Diffusion dimensions must be multiples of 8 between 128 and 1024")
        if not 1 <= settings.diffusion_steps <= 150:
            raise ValueError("Diffusion steps must be between 1 and 150")
        with self._lock:
            if self._pipeline is None:
                pipeline = StableDiffusionPipeline.from_pretrained(
                    settings.diffusion_model_id, torch_dtype=getattr(torch, settings.diffusion_dtype),
                    use_safetensors=True,
                ).to(settings.diffusion_device)
                pipeline.enable_attention_slicing()
                self._pipeline = pipeline
            result = self._pipeline(
                prompt=prompt, negative_prompt=negative_prompt,
                generator=torch.Generator(device="cpu").manual_seed(seed),
                height=settings.diffusion_height, width=settings.diffusion_width,
                num_inference_steps=settings.diffusion_steps,
                guidance_scale=settings.diffusion_guidance_scale,
            )
            if result.nsfw_content_detected and any(result.nsfw_content_detected):
                raise ValueError("The model declined this output; review the description and try again")
            output = BytesIO()
            result.images[0].save(output, format="PNG")
            return GeneratedImage(output.getvalue(), {
                "mode": "real", "model": settings.diffusion_model_id,
                "width": settings.diffusion_width, "height": settings.diffusion_height,
                "steps": settings.diffusion_steps, "device": settings.diffusion_device,
                "dtype": settings.diffusion_dtype, "guidance_scale": settings.diffusion_guidance_scale,
            })


@lru_cache
def get_image_service() -> ImageGenerationService:
    return MockImageGenerationService() if get_settings().mock_mode else DiffusionImageGenerationService()
