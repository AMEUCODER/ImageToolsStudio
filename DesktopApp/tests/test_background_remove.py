import numpy as np
from PIL import Image

from engine.engine import Engine
from engine.tools.background_remove.tool import defringe_foreground, guided_filter_mask, refine_alpha


class _FakeMaskModel:
    def __init__(self, mask: Image.Image):
        self._mask = mask

    def mask(self, _image: Image.Image) -> Image.Image:
        return self._mask


def _sample_scene():
    # Dark subject on bright white background with a sharp vertical boundary at x=40.
    arr = np.full((60, 80, 3), 255, dtype=np.uint8)
    arr[:, :40] = (30, 40, 50)
    image = Image.fromarray(arr, mode="RGB")

    # Coarse blurry mask around x=40.
    mask_arr = np.zeros((60, 80), dtype=np.uint8)
    mask_arr[:, :36] = 255
    mask_arr[:, 36:44] = 128
    raw_mask = Image.fromarray(mask_arr, mode="L")
    return image, raw_mask


def test_guided_filter_and_refine_alpha_bounds():
    image, raw_mask = _sample_scene()
    guided = guided_filter_mask(image, raw_mask, radius=4)
    assert guided.shape == (60, 80)
    assert 0.0 <= float(guided.min()) and float(guided.max()) <= 1.0

    alpha = refine_alpha(image, raw_mask, strength=0.7)
    assert alpha[:, :30].mean() > 0.9
    assert alpha[:, 50:].mean() < 0.1


def test_defringe_foreground_preserves_shape_and_range():
    image, raw_mask = _sample_scene()
    alpha = refine_alpha(image, raw_mask, strength=0.7)
    rgb = np.asarray(image, dtype=np.uint8)
    cleaned = defringe_foreground(rgb, alpha)
    assert cleaned.shape == rgb.shape
    assert cleaned.dtype == np.uint8


def test_background_remove_outputs_rgba_and_solid(monkeypatch):
    image, raw_mask = _sample_scene()
    engine = Engine(device="cpu")
    monkeypatch.setattr(engine.models, "get", lambda name: _FakeMaskModel(raw_mask))

    out_rgba = engine.run("background_remove", image, {"background": "transparent"})
    assert out_rgba.mode == "RGBA"
    assert out_rgba.size == image.size

    out_custom = engine.run(
        "background_remove",
        image,
        {"background": "custom", "custom_color": "#112233", "defringe": True},
    )
    assert out_custom.mode == "RGB"
    assert out_custom.getpixel((75, 30)) == (0x11, 0x22, 0x33)
