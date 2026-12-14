"""Programmatically generate the multi-resolution Windows application icon.

Draws a crisp Deep Basalt-Slate (#12131A) rounded badge featuring overlapping
Electric Violet (#8B5CF6) and Vivid Coral (#FB7185) file sheets with an
Emerald (#34D399) disk-sweep reclamation arc, exported to assets/app_icon.ico
at 16x16, 32x32, 48x48, and 256x256 resolutions.
"""

from __future__ import annotations

import os
from pathlib import Path
from PIL import Image, ImageDraw

BG_BASALT = (18, 19, 26, 255)        # #12131A
SURFACE = (27, 29, 41, 255)          # #1B1D29
BORDER = (44, 48, 68, 255)           # #2C3044
VIOLET = (139, 92, 246, 255)         # #8B5CF6
VIOLET_LIGHT = (167, 139, 250, 255)
CORAL = (251, 113, 133, 255)         # #FB7185
EMERALD = (52, 211, 153, 255)        # #34D399
WHITE = (248, 250, 252, 255)         # #F8FAFC


def _render_icon(size: int) -> Image.Image:
    """Render the icon at a supersampled 4x canvas and downsample cleanly."""
    scale = 4
    dim = size * scale
    img = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(dim * 0.06)
    radius = int(dim * 0.22)

    # Outer basalt badge with subtle structural border
    draw.rounded_rectangle(
        [pad, pad, dim - pad, dim - pad],
        radius=radius,
        fill=BG_BASALT,
        outline=BORDER,
        width=max(2, dim // 48),
    )

    # Inner elevated panel glow
    inner_pad = int(dim * 0.11)
    draw.rounded_rectangle(
        [inner_pad, inner_pad, dim - inner_pad, dim - inner_pad],
        radius=int(radius * 0.78),
        fill=SURFACE,
    )

    # Back duplicate sheet (Vivid Coral - represents duplicate waste)
    b_left = int(dim * 0.22)
    b_top = int(dim * 0.20)
    b_right = int(dim * 0.62)
    b_bottom = int(dim * 0.66)
    sheet_r = max(2, int(dim * 0.06))
    draw.rounded_rectangle(
        [b_left, b_top, b_right, b_bottom],
        radius=sheet_r,
        fill=CORAL,
    )

    # Front kept master sheet (Electric Violet - represents kept original)
    f_left = int(dim * 0.36)
    f_top = int(dim * 0.30)
    f_right = int(dim * 0.78)
    f_bottom = int(dim * 0.78)
    draw.rounded_rectangle(
        [f_left, f_top, f_right, f_bottom],
        radius=sheet_r,
        fill=VIOLET,
        outline=BG_BASALT,
        width=max(2, dim // 42),
    )

    # Subtle document hash lines on the front violet sheet
    line_w = max(2, dim // 36)
    for idx, frac_y in enumerate((0.44, 0.54, 0.64)):
        y = int(dim * frac_y)
        x1 = int(dim * 0.44)
        x2 = int(dim * (0.70 if idx < 2 else 0.61))
        draw.line([(x1, y), (x2, y)], fill=WHITE, width=line_w)

    # Disk-sweep / reclamation arc in bottom-right corner (Emerald)
    arc_box = [
        int(dim * 0.56),
        int(dim * 0.56),
        int(dim * 0.87),
        int(dim * 0.87),
    ]
    draw.ellipse(arc_box, fill=BG_BASALT, outline=EMERALD, width=max(2, dim // 32))

    # Crisp checkmark inside emerald reclamation badge
    c1 = (int(dim * 0.64), int(dim * 0.72))
    c2 = (int(dim * 0.70), int(dim * 0.78))
    c3 = (int(dim * 0.80), int(dim * 0.66))
    draw.line([c1, c2, c3], fill=EMERALD, width=max(2, dim // 32), joint="curve")

    return img.resize((size, size), Image.Resampling.LANCZOS)


def generate_icon(output_path: Path | None = None) -> Path:
    """Generate multi-resolution .ico file and return its path."""
    project_root = Path(__file__).resolve().parent.parent
    target = output_path or (project_root / "assets" / "app_icon.ico")
    target.parent.mkdir(parents=True, exist_ok=True)

    sizes = [16, 32, 48, 256]
    base_img = _render_icon(256)
    base_img.save(
        target,
        format="ICO",
        sizes=[(s, s) for s in sizes],
    )
    return target


if __name__ == "__main__":
    out = generate_icon()
    print(f"Generated icon: {out} ({os.path.getsize(out)} bytes)")
