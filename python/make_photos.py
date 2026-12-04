"""result/gemini/<id>.png(Gemini 생성, 흰 배경) → img/<id>.jpg.

기구 둘레의 흰 여백을 잘라 가운데 두고 4:3 흰 바탕에 맞춘 뒤 회색조 800x600 으로 저장함.

사용: python make_photos.py
"""
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "result" / "gemini", ROOT / "img"


def fit(im: Image.Image, w: int = 800, h: int = 600, pad: float = 0.08) -> Image.Image:
    """흰 여백을 잘라내고 w×h 흰 캔버스 가운데에 놓음."""
    g = ImageOps.grayscale(im)
    g.paste(255, (int(g.width * 0.93), int(g.height * 0.9), g.width, g.height))  # 오른쪽 아래 Gemini 별 표시 지움
    g = g.point(lambda v: 255 if v > 215 else v)  # 연회색 스튜디오 바닥·배경을 흰색으로
    box = ImageOps.invert(g).point(lambda v: 255 if v > 18 else 0).getbbox()  # 거의 흰색이 아닌 영역
    if not box:
        raise SystemExit("빈 그림")
    g = g.crop(box)
    s = min(w * (1 - 2 * pad) / g.width, h * (1 - 2 * pad) / g.height)
    g = g.resize((round(g.width * s), round(g.height * s)), Image.LANCZOS)
    c = Image.new("L", (w, h), 255)
    c.paste(g, ((w - g.width) // 2, (h - g.height) // 2))
    return c


def main() -> None:
    """모든 생성 그림을 변환."""
    OUT.mkdir(exist_ok=True)
    fs = sorted(SRC.glob("*.png"))
    for f in fs:
        fit(Image.open(f).convert("RGB")).save(OUT / f"{f.stem}.jpg", quality=85)
    print(f"{len(fs)}장")


if __name__ == "__main__":
    main()
