"""Photo super-resolution for reviewed exports. The bundled model runs locally."""
from pathlib import Path
from threading import Lock

from PIL import Image

# Production triage default. Wix specifies output widths, not an upscale limit.
MAX_ENLARGEMENT = 2
# OpenCV crashes when two threads create a model at the same time. One enlargement already uses every core.
ONE_AT_A_TIME = Lock()


def needs_master(width, target):
    return target > width * MAX_ENLARGEMENT


def upscale_photo(image, size):
    with ONE_AT_A_TIME:
        return _upscale(image, size)


def _upscale(image, size):
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise ValueError("FSRCNN needs opencv-contrib-python-headless and numpy. See SKILL.md.") from exc
    model = cv2.dnn_superres.DnnSuperResImpl_create()
    model.readModel(str(Path(__file__).resolve().parents[1] / "assets/FSRCNN_x2.pb"))
    model.setModel("fsrcnn", 2)
    rgb = image.convert("RGB")
    output = Image.new("RGB", (2 * rgb.width, 2 * rgb.height))
    # Overlap supplies neighboring pixels to the convolution at tile boundaries.
    tile, margin = 384, 16
    for y in range(0, rgb.height, tile):
        for x in range(0, rgb.width, tile):
            right, bottom = min(x + tile, rgb.width), min(y + tile, rgb.height)
            left, top = max(0, x - margin), max(0, y - margin)
            patch = rgb.crop((left, top, min(right + margin, rgb.width), min(bottom + margin, rgb.height)))
            bgr = cv2.cvtColor(np.asarray(patch), cv2.COLOR_RGB2BGR)
            enlarged = cv2.cvtColor(model.upsample(bgr), cv2.COLOR_BGR2RGB)
            center = Image.fromarray(enlarged).crop((2*(x-left), 2*(y-top), 2*(right-left), 2*(bottom-top)))
            output.paste(center, (2*x, 2*y))
    return output.resize(size, Image.Resampling.LANCZOS)
