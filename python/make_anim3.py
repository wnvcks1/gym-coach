"""Gemini 3칸(시작·중간·끝, 팔 돌리기는 4칸) 그림을 img/anim/<id>-1..n.webp 로 변환함. 주동근 연한 빨강은 살림.

입력: result/gemini_anim3/<id>-tri.png (한 장 안에 칸이 가로로 나란히)
칸마다 위치가 조금씩 어긋나므로 1번 칸 기준으로 선 겹침을 맞춘 뒤 같은 크기로 함께 자름.

사용: python make_anim3.py [id ...]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from anim3_prompt import P, panels
from make_anim import OUT, ROOT

SRC = ROOT / "result" / "gemini_anim3"
RED = np.array([244, 160, 160], np.float32) / 255  # 프롬프트에 준 색


def load(p: Path) -> tuple[np.ndarray, np.ndarray]:
    """(선 진하기, 빨강 세기) 두 배열. 둘 다 0~1. 오른쪽 아래 Gemini 별표는 지움."""
    im = Image.open(p).convert("RGB")
    if im.width > 2040:
        im = im.resize((2040, round(im.height * 2040 / im.width)), Image.LANCZOS)
    x = np.asarray(im, np.float32) / 255
    r, g, b = x[..., 0], x[..., 1], x[..., 2]
    red = np.clip((r - (g + b) / 2 - 0.08) / 0.25, 0, 1) * (r > 0.55)
    ink = 1 - (0.299 * r + 0.587 * g + 0.114 * b)
    ink[red > 0.05] = np.clip(1 - g[red > 0.05] / 0.63, 0, 1)  # 빨강 위의 검은 선은 살리고 빨강 자체는 선으로 안 봄
    ink[ink < 0.25] = 0
    h, w = ink.shape
    ink[int(h * 0.9):, int(w * 0.94):] = 0
    red[int(h * 0.9):, int(w * 0.94):] = 0
    return ink, red


def split(ink: np.ndarray, red: np.ndarray, n: int) -> list[tuple[np.ndarray, np.ndarray]]:
    """n 칸으로 똑같이 나눔. 칸 경계를 넘는 덩어리는 더 많이 걸친 칸에만 남김."""
    h, w = ink.shape
    cw = w // n
    lab, _ = ndimage.label((ink > 0) | (red > 0.05))
    owner = {}
    for k in range(1, n):
        for c in np.unique(lab[:, k * cw - 1:k * cw + 1]):
            if c and c not in owner:
                cols = np.nonzero(lab == c)[1] // cw
                owner[c] = np.bincount(cols, minlength=n).argmax()
    out = []
    for i in range(n):
        a, r, L = ink[:, i * cw:(i + 1) * cw].copy(), red[:, i * cw:(i + 1) * cw].copy(), lab[:, i * cw:(i + 1) * cw]
        for c, o in owner.items():
            if o != i:
                m = L == c
                a[m] = 0; r[m] = 0
        out.append((a, r))
    return out


def shift(a: np.ndarray, b: np.ndarray, r: int | None) -> tuple[int, int]:
    """b 를 (dy, dx) 옮겼을 때 a 와 선이 가장 많이 겹치는 위치(1px 단위). 안 움직이는 몸통·기구가 겹침을 좌우해서 그쪽이 맞춰짐.

    Args:
        r: 찾는 범위(px). None 이면 제한 없음
    """
    h, w = a.shape[0] + b.shape[0], a.shape[1] + b.shape[1]
    c = np.fft.irfft2(np.fft.rfft2(a, (h, w)) * np.conj(np.fft.rfft2(b, (h, w))), (h, w))
    dy = np.where(np.arange(h) > h // 2, np.arange(h) - h, np.arange(h))
    dx = np.where(np.arange(w) > w // 2, np.arange(w) - w, np.arange(w))
    if r is not None:
        c[np.abs(dy) > r, :] = -np.inf
        c[:, np.abs(dx) > r] = -np.inf
    y, x = np.unravel_index(np.argmax(c), c.shape)
    return int(dy[y]), int(dx[x])


def steady(a0: np.ndarray, b0: np.ndarray, r: int, ny: int = 6, nx: int = 3) -> tuple[int, int]:
    """안 움직이는 부분끼리 맞는 위치.

    그림을 격자 칸으로 나눠 칸마다 맞는 위치를 구하고(선을 살짝 흐려 평행선끼리 잘못 맞는 것 방지),
    선이 가장 많이 동의하는 위치를 고름. 팔만 도는 동작이면 다리·몸통 칸이, 다리만 흔드는 동작이면
    머리·몸통 칸이 이김. 전체 겹침으로 맞추면 움직이는 팔다리에 끌려 몸통이 떨렸음.
    """
    a, b = ndimage.gaussian_filter(a0, 3), ndimage.gaussian_filter(b0, 3)
    ys, xs = np.nonzero(a0 > 0.25)
    cy = np.linspace(ys.min(), ys.max() + 1, ny + 1).astype(int)
    cx = np.linspace(xs.min(), xs.max() + 1, nx + 1).astype(int)
    votes = []
    for y0, y1 in zip(cy[:-1], cy[1:]):
        for x0, x1 in zip(cx[:-1], cx[1:]):
            w = float(a0[y0:y1, x0:x1].sum())
            if w < 20:
                continue
            ly, hy, lx, hx = max(0, y0 - r), min(b.shape[0], y1 + r), max(0, x0 - r), min(b.shape[1], x1 + r)
            dy, dx = shift(a[y0:y1, x0:x1], b[ly:hy, lx:hx], r)
            votes.append((dy + y0 - ly, dx + x0 - lx, w))
    best = max(votes, key=lambda v: (sum(w for y, x, w in votes if abs(y - v[0]) <= 3 and abs(x - v[1]) <= 3), v[2]))
    return int(best[0]), int(best[1])


def compose(frames: list[tuple[np.ndarray, np.ndarray]], fixed: bool, w: int = 800, h: int = 600, pad: float = 0.06) -> list[Image.Image]:
    """1번 칸 기준으로 나머지를 맞추고 함께 잘라 w×h 흰 캔버스 가운데에 같은 배율로 넣음."""
    base = frames[0][0]
    offs = [(0, 0)]
    for a, _ in frames[1:]:
        offs.append(steady(base, a, round(base.shape[1] * 0.3)))
    y0 = min(o[0] for o in offs); x0 = min(o[1] for o in offs)
    H = max(o[0] + f[0].shape[0] for o, f in zip(offs, frames)) - y0
    W = max(o[1] + f[0].shape[1] for o, f in zip(offs, frames)) - x0
    cv = np.zeros((len(frames), 2, H, W), np.float32)
    for i, ((a, r), (dy, dx)) in enumerate(zip(frames, offs)):
        cv[i, 0, dy - y0:dy - y0 + a.shape[0], dx - x0:dx - x0 + a.shape[1]] = a
        cv[i, 1, dy - y0:dy - y0 + a.shape[0], dx - x0:dx - x0 + a.shape[1]] = r
    ys, xs = np.nonzero(cv[:, 0].max(0) > 0.25)
    cv = cv[:, :, ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    s = min(w * (1 - 2 * pad) / cv.shape[3], h * (1 - 2 * pad) / cv.shape[2])
    out = []
    for a, r in cv:
        rgb = (1 - r[..., None] * (1 - RED)) * (1 - a[..., None])
        g = Image.fromarray((rgb * 255).clip(0, 255).astype(np.uint8), "RGB")
        g = g.resize((round(g.width * s), round(g.height * s)), Image.LANCZOS)
        c = Image.new("RGB", (w, h), "white")
        c.paste(g, ((w - g.width) // 2, (h - g.height) // 2))
        out.append(c)
    return out


def convert(i: str) -> int:
    """한 종목 변환. 저장한 장 수를 돌려줌."""
    n = panels(i)
    frames = split(*load(SRC / f"{i}-tri.png"), n)
    eq = P[i][0]
    free = not eq or "band" in eq or "dumbbell" in eq  # 고정된 물체가 없는 동작은 칸 좌표 그대로
    ims = compose(frames, fixed=free)
    for old in OUT.glob(f"{i}-[0-9].webp"):
        old.unlink()
    for k, im in enumerate(ims, 1):
        im.save(OUT / f"{i}-{k}.webp", quality=82, method=6)
    return len(ims)


if __name__ == "__main__":
    t = np.zeros((10, 60), np.float32); z = np.zeros_like(t)
    t[2:8, 2:10] = t[2:8, 22:30] = t[2:8, 42:50] = 1
    t[5, 15:23] = 1  # 1번 칸 물체가 경계를 넘음 → 2번 칸에서 지워짐(2번 칸 덩어리와 붙어 있으면 2번 칸 소유)
    parts = split(t, z, 3)
    assert len(parts) == 3 and parts[2][0].sum() == 48 and parts[0][0].sum() == 48 and parts[1][0].sum() == 48 + 2
    ids = sys.argv[1:] or sorted(p.name[:-8] for p in SRC.glob("*-tri.png"))
    for i in ids:
        print(i, convert(i))
