"""Gemini 3칸(시작·중간·끝, 팔 돌리기는 4칸) 그림을 img/anim/<id>-1..n.webp 로 변환함. 주동근 연한 빨강은 살림.

입력: result/gemini_anim3/<id>-tri.png (한 장 안에 칸이 가로로 나란히)
칸마다 위치가 조금씩 어긋나므로 1번 칸 기준으로 선 겹침을 맞춘 뒤 같은 크기로 함께 자름.

사용: python make_anim3.py [id ...]
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from anim3_prompt import GRID, P, panels
from make_anim import OUT, ROOT

SRC = ROOT / "result" / "gemini_anim3"
RED = np.array([244, 160, 160], np.float32) / 255  # 프롬프트에 준 색


def load(p: Path) -> tuple[np.ndarray, np.ndarray]:
    """(선 진하기, 빨강 세기) 두 배열. 둘 다 0~1. 오른쪽 아래 Gemini 별표는 지움."""
    im = Image.open(p).convert("RGB")
    if im.width > 3000:  # 2줄 8칸을 한 줄로 이은 그림(약 2900px)은 줄이지 않음: 칸당 폭이 255px로 떨어져 흐려짐
        im = im.resize((3000, round(im.height * 3000 / im.width)), Image.LANCZOS)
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
    if any(min(np.bincount(np.nonzero(lab == c)[1] // cw, minlength=n)[k - 1:k + 1]) >= 200
           for k in range(1, n) for c in np.unique(lab[:, k * cw - 1:k * cw + 1]) if c):
        g = groups(lab, n)  # 팔·발이 옆 칸까지 뻗음 → 똑같이 자르면 잘려서 덩어리로 나눔
        if g is not None:
            return [(np.where(g == i, ink, 0)[:, x0:x1], np.where(g == i, red, 0)[:, x0:x1])
                    for i in range(n) for x0, x1 in [_xr(g == i)]]
    out = []
    for i in range(n):
        a, r, L = ink[:, i * cw:(i + 1) * cw].copy(), red[:, i * cw:(i + 1) * cw].copy(), lab[:, i * cw:(i + 1) * cw]
        for c, o in owner.items():
            if o != i:
                m = L == c
                a[m] = 0; r[m] = 0
        out.append((a, r))
    return out


def _xr(m: np.ndarray) -> tuple[int, int]:
    xs = np.nonzero(m.any(0))[0]
    return int(xs.min()), int(xs.max()) + 1


def groups(lab: np.ndarray, n: int) -> np.ndarray | None:
    """큰 덩어리(사람·기구)를 가로 위치 순으로 늘어놓고 가장 넓은 빈틈 n-1 곳에서 끊어 n 칸으로 묶음.
    작은 조각은 가장 가까운 큰 덩어리 칸으로. 칸 번호 배열(-1 = 빈 곳)을 돌려줌. 큰 덩어리가 n 개보다 적으면 None."""
    area = np.bincount(lab.ravel()); area[0] = 0
    big = np.nonzero(area >= area.sum() * 0.02)[0]
    if len(big) < n:
        return None
    cx = ndimage.center_of_mass(np.ones_like(lab), lab, big)
    order = big[np.argsort([c[1] for c in cx])]
    xs = sorted(c[1] for c in cx)
    cuts = sorted(np.argsort(np.diff(xs))[-(n - 1):]) if n > 1 else []
    gid = np.zeros(area.size, int) - 1
    k = 0
    for j, c in enumerate(order):
        gid[c] = k
        if k < n - 1 and j == cuts[k]:
            k += 1
    bigmask = np.isin(lab, big)
    _, (iy, ix) = ndimage.distance_transform_edt(~bigmask, return_indices=True)
    near = lab[iy, ix]
    for c in np.nonzero(area)[0]:
        if gid[c] < 0:
            y, x = np.argwhere(lab == c)[0]
            gid[c] = gid[near[y, x]]
    g = gid[lab]
    g[lab == 0] = -1
    return g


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




def feet(a0: np.ndarray, b0: np.ndarray) -> tuple[int, int]:
    """발(그림 맨 아래 8%)의 바닥 높이·가로 중심이 같아지는 위치."""
    def foot(x: np.ndarray) -> tuple[int, float]:
        ys, xs = np.nonzero(x > 0.25)
        lo = ys.max() - (ys.max() - ys.min()) * 0.08
        return int(ys.max()), float(xs[ys >= lo].mean())
    (ya, xa), (yb, xb) = foot(a0), foot(b0)
    return ya - yb, round(xa - xb)


def solid(a0: np.ndarray, b0: np.ndarray) -> tuple[int, int]:
    """검게 칠한 덩어리(벽 등)의 무게중심이 같아지는 위치. 칠한 면은 선 겹침으로는 좌우가 잘 안 맞음."""
    (ya, xa), (yb, xb) = (ndimage.center_of_mass(ndimage.minimum_filter(x, 7) > 0.5) for x in (a0, b0))
    return round(ya - yb), round(xa - xb)


def base(a0: np.ndarray, b0: np.ndarray) -> tuple[int, int]:
    """기계 받침(검게 칠한 덩어리의 맨 아래 6%)의 바닥 높이·가로 중심이 같아지는 위치. 페달·손잡이가 도는 유산소 기계용."""
    def foot(x: np.ndarray) -> tuple[int, float]:
        ys, xs = np.nonzero(ndimage.minimum_filter(x, 7) > 0.5)
        keep = xs <= xs.min() + (xs.max() - xs.min()) * 0.6  # 왼쪽 60%만: 마지막 칸 오른쪽 아래 Gemini 표시가 받침에 붙어 잡히던 것 방지
        ys, xs = ys[keep], xs[keep]
        bot = np.percentile(ys, 99.5)
        band = (ys >= bot - (bot - ys.min()) * 0.06) & (ys <= bot)
        if not band.any():  # 받침이 얇아 99.5% 선과 맨 아래 사이에 점이 없을 때
            band = ys >= bot - (bot - ys.min()) * 0.06
        return int(bot), float(xs[band].min())  # 받침 왼쪽 끝
    (ya, xa), (yb, xb) = foot(a0), foot(b0)
    return ya - yb, round(xa - xb)


ANCHOR = {"bodyweight_squat": feet, "band_pull_apart": feet, "arm_circles": feet, "treadmill": base, "elliptical": base, "stair_climber": base, "stationary_bike": base, "glute_kickback": solid, "standing_quad": base, "hip_abduction_machine": feet, "hip_adduction_machine": feet, "calf_raise_machine": base, "wall_calf": solid,  # 몸이 움직이거나 팔이 넓게 벌어져도 발은 그대로
          "leg_swing_front": solid, "glute_bridge": solid, "pushup_plus": solid, "doorway_chest_stretch": solid, "walking_lunge": feet, "overhead_triceps": feet, "dumbbell_lateral_raise": feet}  # 벽·매트가 그대로


# 버릴 칸(0부터): 어브덕션 첫 칸은 기계 크기가 달라 튐, 앞차기 2번 칸은 다리가 뒤로 가 순서가 꼬임
DROP = {"hip_abduction_machine": (0,), "leg_swing_front": (1,)}


def layered(frames: list[tuple[np.ndarray, np.ndarray]]) -> list[tuple[np.ndarray, np.ndarray]]:
    """기계·몸통 고정 레이어 합성. 1번 칸의 기계를 배경으로 깔고, 칸마다 사람만 오려 몸통이 1번 칸과 겹치게 옮겨 얹음.

    Gemini가 칸마다 기계 모양·사람 위치를 조금씩 다르게 그려 기계와 몸이 같이 흔들리던 것 방지. 팔다리만 움직임.
    기계 = 검게 칠한 덩어리(+둘레 6px), 사람 = 나머지 선. 사람 윤곽 안을 흰색으로 채워 뒤 기계를 가림.
    """
    H = max(a.shape[0] for a, _ in frames); W = max(a.shape[1] for a, _ in frames)
    pad = lambda x: np.pad(x, ((0, H - x.shape[0]), (0, W - x.shape[1])))
    cut = []
    for a, r in frames:
        a, r = pad(a), pad(r)
        mach = ndimage.binary_dilation(ndimage.minimum_filter(a, 7) > 0.5, iterations=6) & (a > 0) & (r < 0.05)
        pin = np.where(mach, 0, a)
        lab, _ = ndimage.label(ndimage.binary_dilation(pin > 0, iterations=4))
        area = np.bincount(lab.ravel()); area[0] = 0
        pin[lab != area.argmax()] = 0  # 사람 = 가장 큰 선 덩어리. 기계 테두리·받침 부스러기는 버림
        sil = ndimage.binary_fill_holes(ndimage.binary_closing(pin > 0, iterations=3))
        cut.append((np.where(mach, a, 0), pin, r, sil))
    bg = cut[0][0]
    # 1번 칸 발에 가려 비어 있던 벨트는 같은 줄의 가장 가까운 벨트 픽셀로 메움(벨트는 가로로 곧음)
    hole = ndimage.binary_dilation(cut[0][3], iterations=4)
    py = np.nonzero(cut[0][1].any(1))[0]
    hole[:py.max() - int((py.max() - py.min()) * 0.1)] = False  # 발밑만
    _, (iy, ix) = ndimage.distance_transform_edt(hole, sampling=(1e6, 1), return_indices=True)
    bg = bg[iy, ix]
    ys = np.nonzero(cut[0][1].any(1))[0]
    top = slice(ys.min(), ys.min() + int((ys.max() - ys.min()) * 0.5))  # 머리~엉덩이: 몸통 기준
    ref = np.zeros_like(bg); ref[top] = cut[0][1][top]
    rb = ndimage.gaussian_filter(ref, 2)
    out = []
    for _, pin, r, sil in cut:
        best = None
        for z in np.linspace(0.92, 1.08, 9):  # 칸마다 사람 크기가 조금씩 달라 크기도 맞춤
            zp = ndimage.zoom(pin, z, order=1)[:H, :W]; zp = np.pad(zp, ((0, H - zp.shape[0]), (0, W - zp.shape[1])))
            q = np.zeros_like(zp); yq = np.nonzero(zp.any(1))[0]; n = top.stop - top.start
            q[yq.min():yq.min() + n] = zp[yq.min():yq.min() + n]
            dy, dx = shift(rb, ndimage.gaussian_filter(q, 2), round(W * 0.15))
            sc = float((rb * ndimage.shift(ndimage.gaussian_filter(q, 2), (dy, dx), order=0)).sum()) / np.sqrt(float((q ** 2).sum()) + 1e-6)
            if best is None or sc > best[0]:
                best = (sc, z, dy, dx)
        _, z, dy, dx = best
        def mv(x):
            x = ndimage.zoom(x.astype(np.float32), z, order=1)[:H, :W]
            return ndimage.shift(np.pad(x, ((0, H - x.shape[0]), (0, W - x.shape[1]))), (dy, dx), order=0)
        pin, r, sil = mv(pin), mv(r), mv(sil) > 0.5
        out.append((np.maximum(np.where(sil, 0, bg), pin), r))
    return out


LAYER = {"treadmill"}


def compose(frames: list[tuple[np.ndarray, np.ndarray]], fixed: bool, w: int = 800, h: int = 600, pad: float = 0.06, anchor=None) -> list[Image.Image]:
    """1번 칸 기준으로 나머지를 맞추고 함께 잘라 w×h 흰 캔버스 가운데에 같은 배율로 넣음."""
    base = frames[0][0]
    offs = [(0, 0)]
    for a, _ in frames[1:]:
        offs.append((anchor or (lambda p, q: steady(p, q, round(p.shape[1] * 0.3))))(base, a))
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


def rows_same_size(frames: list[tuple[np.ndarray, np.ndarray]], eq: bool) -> list[tuple[np.ndarray, np.ndarray]]:
    """2줄 8칸 그림의 아랫줄(5~8칸)을 윗줄 크기에 맞춤. Gemini 는 줄마다 2~3% 다른 크기로 그려 번갈아 끼우면 기계·몸이 커졌다 작아졌다 함.

    기계가 있으면 검게 칠한 덩어리 높이, 없으면 선 전체 높이의 줄별 중앙값으로 비율을 잼.
    """
    def hgt(a: np.ndarray) -> int:
        ys = np.nonzero((ndimage.minimum_filter(a, 7) > 0.5) if eq else (a > 0.25))[0]
        return int(ys.max() - ys.min()) if len(ys) else 0
    hs = [hgt(a) for a, _ in frames]
    top, bot = np.median(hs[:4]), np.median(hs[4:])
    z = top / bot if bot else 1.0
    if abs(z - 1) < 0.01 or abs(z - 1) > 0.15:
        return frames
    return frames[:4] + [(ndimage.zoom(a, z, order=1), ndimage.zoom(r, z, order=1)) for a, r in frames[4:]]


_fo = Path(__file__).parent / "anim8_order.json"
ORDER = json.loads(_fo.read_text("utf-8")) if _fo.exists() else {}


def convert(i: str) -> int:
    """한 종목 변환. 저장한 장 수를 돌려줌."""
    n = panels(i)
    frames = [f for k, f in enumerate(split(*load(SRC / f"{i}-tri.png"), n)) if k not in (() if GRID.get(i) == (2, 4) else DROP.get(i, ()))]  # 8칸 새 그림엔 옛 버릴 칸 규칙 안 씀
    eq = P[i][0]
    free = not eq or "band" in eq or "dumbbell" in eq  # 고정된 물체가 없는 동작은 칸 좌표 그대로
    if i in LAYER:
        frames = layered(frames)
    if GRID.get(i) == (2, 4) and len(frames) == 8 and i not in LAYER:
        frames = rows_same_size(frames, bool(eq))
    anc = ANCHOR.get(i) or (base if GRID.get(i) == (2, 4) and eq and not free else None)  # 8칸 기계 종목: 몸이 아니라 기계 받침을 고정
    ims = compose(frames, fixed=free, anchor=(lambda p, q: (0, 0)) if i in LAYER else anc)
    if i in ORDER:  # Gemini 가 아랫줄을 조금 되돌려 그린 종목: 몸 위치 순으로 다시 세움(take8.py 가 적음)
        ims = [ims[j - 1] for j in ORDER[i]]
    # 중간 장까지 지움(stabilize.py 가 -22 까지 만듦). 보관된 원본 칸도 지워 stabilize 가 새 그림을 원본으로 삼게 함
    for d in (OUT, OUT.parent.parent / "result" / "anim_key"):
        for old in d.glob(f"{i}-*.webp"):
            if old.stem[len(i) + 1:].isdigit():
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
    t = np.zeros((10, 90), int)
    t[2:9, 2:8] = 1; t[2:9, 32:38] = 2; t[2:9, 62:68] = 3
    t[4, 8:40] = 1  # 1번 사람 팔이 2번 칸까지 뻗음
    t[0, 34] = 4  # 작은 조각 → 가까운 2번 사람 칸
    g = groups(t, 3)
    assert (g[4, 8:40] == 0).all() and g[0, 34] == 1 and g[3, 64] == 2
    ids = sys.argv[1:] or sorted(p.name[:-8] for p in SRC.glob("*-tri.png"))
    for i in ids:
        print(i, convert(i))
