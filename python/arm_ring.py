"""팔 돌리기 그림 마무리: 두 영상의 키 차이를 맞추고, 회전 방향 점선 원을 모든 장면에 똑같이 그림(몸 바깥에만).

영상 모델은 점선 원을 장면마다 다르게 그리므로, 원 없이 영상을 만들고 여기서 마지막에 넣음.
사용: vidcut.py arm_circles 를 돌린 직후 한 번만  python -B arm_ring.py
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as nd

ANIM = Path(__file__).resolve().parent.parent / "img" / "anim"
K = 4  # 선이 계단지지 않게 크게 그려 줄임


def body(a: np.ndarray) -> np.ndarray:
    """가장 큰 선 덩어리(사람)의 안쪽까지 채운 영역."""
    lab, _ = nd.label(nd.binary_dilation(a.min(axis=2) < 200, iterations=3), np.ones((3, 3)))
    big = lab == np.bincount(lab.ravel())[1:].argmax() + 1
    return nd.binary_fill_holes(big)


def ring(cx: float, cy: float, r: float) -> np.ndarray:
    """앞으로 도는 방향(위→앞→아래) 화살표가 달린 점선 원의 진하기(0~1)."""
    im = Image.new("L", (800 * K, 600 * K))
    d = ImageDraw.Draw(im)
    box = [(v * K) for v in (cx - r, cy - r, cx + r, cy + r)]
    for t in range(120, 408, 6):
        d.arc(box, t, t + 3.6, fill=255, width=2 * K)
    p = lambda ang, rad: ((cx + rad * math.cos(math.radians(ang))) * K, (cy + rad * math.sin(math.radians(ang))) * K)
    d.polygon([p(417, r), p(408, r - 6), p(408, r + 6)], fill=255)
    return np.asarray(im.resize((800, 600), Image.LANCZOS), np.float32) / 255


def settle(f: np.ndarray, t: float) -> np.ndarray:
    """다리는 그대로 두고 위로 갈수록 내림(t=1이면 허리 3px, 머리 8px). 둘째 영상 끝 장이 그만큼 커져 있음."""
    src = np.interp(np.arange(600), [0, 127, 318, 415, 600], [-8 * t, 127 - 8 * t, 318 - 3 * t, 415, 600]).clip(0, 599)
    lo = src.astype(int)
    w = (src - lo)[:, None, None]
    return f[lo] * (1 - w) + f[np.minimum(lo + 1, 599)] * w


if __name__ == "__main__":
    fs = sorted(ANIM.glob("arm_circles-*.webp"), key=lambda p: int(p.stem.split("-")[1]))
    fr = [np.asarray(Image.open(p).convert("RGB"), np.float32) for p in fs]
    fr = [settle(f, max(0, k - 23) / 8) for k, f in enumerate(fr)]  # 25번째 장부터 둘째 영상
    feet = np.min([f[540:].min(axis=2) for f in fr], axis=0) < 150
    fx = np.where(feet.any(axis=0))[0][0]
    m = ring(fx + 47, 201, 119)
    for p, f in zip(fs, fr):
        a = (m * ~body(f))[..., None]
        Image.fromarray((f * (1 - a) + 55 * a).astype(np.uint8)).save(p, quality=82, method=6)
    print(len(fs), "장, 원 중심", fx + 47)
