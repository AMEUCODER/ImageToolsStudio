"""Background removal with edge-aware guided filtering and halo de-fringing."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageColor, ImageFilter

from engine.tool_kit import choice, color, slider, toggle, tool

_BG_PRESETS = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
}


def _box_blur(arr: np.ndarray, radius: int) -> np.ndarray:
    """Fast box blur on a 2D float32 array in [0, 1] using Pillow."""
    img = Image.fromarray((np.clip(arr, 0.0, 1.0) * 255.0).astype(np.uint8), mode="L")
    blurred = img.filter(ImageFilter.BoxBlur(radius))
    return np.asarray(blurred, dtype=np.float32) / 255.0


def guided_filter_mask(image: Image.Image, raw_mask: Image.Image, radius: int = 8, eps: float = 1e-3) -> np.ndarray:
    """Snap soft segmentation mask edges to luminance edges of the original image."""
    guide = np.asarray(image.convert("L"), dtype=np.float32) / 255.0
    src = np.asarray(raw_mask.resize(image.size, Image.Resampling.BILINEAR), dtype=np.float32) / 255.0

    mean_i = _box_blur(guide, radius)
    mean_p = _box_blur(src, radius)
    mean_ip = _box_blur(guide * src, radius)
    cov_ip = mean_ip - mean_i * mean_p

    mean_ii = _box_blur(guide * guide, radius)
    var_i = mean_ii - mean_i * mean_i

    a = cov_ip / (var_i + eps)
    b = mean_p - a * mean_i

    mean_a = _box_blur(a, radius)
    mean_b = _box_blur(b, radius)
    return np.clip(mean_a * guide + mean_b, 0.0, 1.0)


def refine_alpha(
    image: Image.Image,
    raw_mask: Image.Image,
    strength: float,
) -> np.ndarray:
    """Blend raw mask with edge-guided mask and tighten boundary contrast."""
    base = np.asarray(raw_mask.resize(image.size, Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    if strength <= 0.0:
        return base

    guided = guided_filter_mask(image, raw_mask, radius=max(3, int(round(4 + strength * 8))), eps=1e-3)
    alpha = (1.0 - strength) * base + strength * guided
    # Gently steepen the transition band so semi-transparent background haze drops out.
    gain = 1.0 + 1.5 * strength
    alpha = np.clip((alpha - 0.5) * gain + 0.5, 0.0, 1.0)
    return alpha


def defringe_foreground(rgb: np.ndarray, alpha: np.ndarray, radius: int = 3) -> np.ndarray:
    """Reduce background color spill on semi-transparent boundary pixels."""
    fg_estimate = rgb.copy()
    fg_pil = Image.fromarray(fg_estimate.astype(np.uint8), mode="RGB")
    # Dilate nearby interior foreground colors outward into the edge band.
    bleed = np.asarray(fg_pil.filter(ImageFilter.MaxFilter(radius * 2 + 1)), dtype=np.float32)
    edge_band = (alpha > 0.02) & (alpha < 0.92)
    blend = np.zeros_like(alpha, dtype=np.float32)
    blend[edge_band] = 1.0 - alpha[edge_band]
    out = rgb.astype(np.float32) * (1.0 - blend[..., None]) + bleed * blend[..., None]
    return np.clip(out, 0, 255).astype(np.uint8)


@tool(
    label="Background Remove",
    description="Remove or replace the background with edge-guided refinement and halo removal.",
    params=[
        choice("background", "Background", "transparent", ["transparent", "white", "black", "custom"]),
        color("custom_color", "Custom color", "#00ff88"),
        slider("edge_refine", "Edge refine", 0.7, 0.0, 1.0, step=0.05, help="Snap mask to image edges"),
        toggle("defringe", "Remove edge halo", True, help="Reduce background color spill on hair and edges"),
    ],
)
def background_remove(image: Image.Image, background: str, custom_color: str, edge_refine: float, defringe: bool, ctx) -> Image.Image:
    raw_mask = ctx.models.get("selfie_segmenter").mask(image)
    alpha = refine_alpha(image, raw_mask, edge_refine)

    rgb = np.asarray(image.convert("RGB"), dtype=np.uint8)
    if defringe:
        rgb = defringe_foreground(rgb, alpha)

    alpha_u8 = (np.clip(alpha, 0.0, 1.0) * 255.0).astype(np.uint8)
    rgba = np.dstack([rgb, alpha_u8])
    cutout = Image.fromarray(rgba, mode="RGBA")

    if background == "transparent":
        return cutout

    bg_rgb = _BG_PRESETS.get(background) or ImageColor.getrgb(custom_color)
    canvas = Image.new("RGB", image.size, bg_rgb)
    canvas.paste(cutout, mask=cutout.getchannel("A"))
    return canvas
