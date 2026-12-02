"""앱 아이콘(덤벨)을 SVG 와 PNG 192·512 로 만듦. 사용: python make_icons.py"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent.parent / "icons"
BG, BAR, PLATE = "#0d1116", "#eef2f5", "#ff7a2f"

# 512 기준 좌표. 가운데 손잡이 + 양쪽 원판 2장씩 (마스커블 안전영역 80% 안)
SHAPES = [
    ("bar", (150, 236, 362, 276), 10),
    ("plate", (96, 156, 146, 356), 18),
    ("plate", (366, 156, 416, 356), 18),
    ("plate", (146, 186, 182, 326), 14),
    ("plate", (330, 186, 366, 326), 14),
]


def png(size: int) -> None:
    """PNG 아이콘 저장.

    Args:
        size: 한 변 픽셀
    """
    k = size / 512
    im = Image.new("RGB", (size, size), BG)
    d = ImageDraw.Draw(im)
    for kind, (x0, y0, x1, y1), r in SHAPES:
        d.rounded_rectangle((x0 * k, y0 * k, x1 * k, y1 * k), radius=r * k, fill=BAR if kind == "bar" else PLATE)
    im.save(OUT / f"icon-{size}.png")


def svg() -> None:
    """SVG 아이콘 저장."""
    rects = "".join(
        f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" rx="{r}" fill="{BAR if kind == "bar" else PLATE}"/>'
        for kind, (x0, y0, x1, y1), r in SHAPES
    )
    (OUT / "icon.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" fill="{BG}"/>{rects}</svg>\n',
        encoding="utf-8",
    )


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    png(192)
    png(512)
    svg()
    print("아이콘 3개 생성")
