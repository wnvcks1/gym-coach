"""완료 화면 전신 근육 지도 만들기.

Gemini가 그린 근육군 색칠표(result/body/chart.png, 앞·뒤 2명)에서 색마다 근육군 마스크를 뽑아
img/body/base.webp(색 뺀 바탕)와 img/body/<근육군>.webp(빨강 반투명 덧칠)로 저장함.

    python make_body.py
"""
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "result" / "body" / "chart.png"
OUT = ROOT / "img" / "body"
RED = (244, 160, 160)  # 연한 핑크(동작 그림과 같은 색)

# 근육군 → 색칠표에서 지정한 색(그림에서 실측한 값에 가깝게)
PAL = {
    "chest": (20, 70, 240), "shoulder": (250, 130, 20), "biceps": (30, 220, 20), "triceps": (140, 50, 220),
    "forearm": (150, 95, 55), "abs": (250, 235, 20), "oblique": (20, 230, 240), "quads": (245, 30, 220),
    "adductor": (30, 110, 45), "hipflexor": (245, 150, 185), "calves": (20, 150, 150), "hams": (30, 45, 145),
    "glutes": (230, 30, 30), "upperback": (135, 135, 45), "traps": (200, 165, 230), "lats": (170, 240, 60),
    "lowerback": (160, 160, 160),
}


def labels(rgb: np.ndarray) -> np.ndarray:
    """픽셀마다 가장 가까운 근육군 번호(-1 = 근육 아님). 회색(허리)은 넓고 고른 면만 인정해 선의 회색 번짐과 구분."""
    a = rgb.astype(np.float32)
    mx, mn = a.max(-1), a.min(-1)
    sat = (mx - mn) / np.maximum(mx, 1)
    names = list(PAL)
    pal = np.array([PAL[n] for n in names], np.float32)
    d = ((a[..., None, :] - pal) ** 2).sum(-1)
    lab = d.argmin(-1)
    ok = (sat > 0.28) & (d.min(-1) < 90 ** 2)
    gi = names.index("lowerback")
    gray = (sat < 0.08) & (mx > 140) & (mx < 200)
    gray = ndimage.binary_opening(gray, np.ones((7, 7)))
    lab = np.where(ok & (lab != gi), lab, -1)
    lab[gray] = gi
    return lab


def main() -> None:
    rgb = np.asarray(Image.open(SRC).convert("RGB"))
    ink = (rgb.min(-1) < 235)
    ys, xs = np.nonzero(ink[8:-8, 8:-8])
    y0, y1, x0, x1 = ys.min() + 8 - 10, ys.max() + 8 + 10, xs.min() + 8 - 10, xs.max() + 8 + 10
    rgb = rgb[y0:y1, x0:x1]
    lab = labels(rgb)
    OUT.mkdir(parents=True, exist_ok=True)
    names = list(PAL)
    fill = lab >= 0
    # 색 칠한 곳은 흰 바탕으로(선 근처 번짐도 같이 지우려고 살짝 넓힘), 검은 선은 남김
    wipe = ndimage.binary_dilation(fill, np.ones((3, 3))) & (rgb.max(-1) > 90)
    base = rgb.copy()
    base[wipe] = 250
    Image.fromarray(base).save(OUT / "base.webp", quality=90)
    for i, n in enumerate(names):
        m = ndimage.binary_closing(lab == i, np.ones((5, 5)))
        m = ndimage.binary_opening(m, np.ones((3, 3)))
        # 색 경계의 번짐(노랑+검정=올리브 등)이 다른 근육군으로 잡힌 작은 조각 제거
        cc, k = ndimage.label(m)
        size = ndimage.sum(m, cc, range(1, k + 1))
        m = np.isin(cc, 1 + np.nonzero(size >= 250)[0])
        if m.sum() < 50:
            raise ValueError(f"{n}: 색칠표에서 못 찾음")
        m = ndimage.binary_dilation(m, np.ones((3, 3))) & (rgb.max(-1) > 90)
        rgba = np.zeros((*m.shape, 4), np.uint8)
        rgba[..., :3] = RED
        rgba[..., 3] = (m * 215).astype(np.uint8)
        Image.fromarray(rgba).save(OUT / f"{n}.webp", lossless=True)
        print(n, int(m.sum()))
    print("size", base.shape[1], base.shape[0])


if __name__ == "__main__":
    main()