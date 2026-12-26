import os
import subprocess
import sys

import pytest
from PIL import ImageDraw

from dynasty.config import RenderConfig
from dynasty.models import load_preset
from dynasty.render import render_frame


@pytest.mark.parametrize("size", [(320, 180), (181, 321), (641, 361)])
def test_short_timeline_intervals_are_drawable(monkeypatch, size):
    original = ImageDraw.ImageDraw.rounded_rectangle
    boxes = []

    def capture(draw, xy, *args, **kwargs):
        boxes.append(xy)
        return original(draw, xy, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "rounded_rectangle", capture)
    width, height = size
    cfg = RenderConfig(
        mode="split", aspect="9:16" if width < height else "16:9", width=width, height=height
    )
    document = load_preset("tudors")
    for progress in (0, 0.001, 0.4, 1):
        assert render_frame(document, cfg, progress=progress).size == size
    assert boxes
    for x0, y0, x1, y1 in boxes:
        assert all(isinstance(v, int) for v in (x0, y0, x1, y1))
        assert x0 <= x1 and y0 <= y1


def test_grain_matches_across_separate_processes():
    script = (
        "from dynasty.render import _background; import sys; "
        "sys.stdout.buffer.write(_background(63, 37, 'parchment', 0.1).tobytes())"
    )

    def background(seed):
        return subprocess.check_output(
            [sys.executable, "-c", script], env=dict(os.environ, PYTHONHASHSEED=seed)
        )

    first = background("42")
    assert len(first) == 63 * 37 * 3
    assert first == background("456")
