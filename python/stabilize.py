"""동작 그림 고정·중간 장 추가.

1. 고정: 칸마다 다시 그려져 흔들리는 '안 움직이는 부분'을 1번 칸 그림으로 덮음.
   움직이는 부분(팔·다리·손잡이)만 그 칸 그림을 씀.
2. 중간 장: 이웃한 두 칸 사이를 광류(optical flow)로 밀어 만든 그림을 끼움.
   두 그림을 반투명으로 섞지 않음(섞으면 팔이 두 개로 보이는 잔상) — 가까운 쪽 한 장만 밀어 씀.

사용: python -B stabilize.py <id> [<id> ...] [--mid N] [--preview 폴더]
  결과는 img/anim/<id>-1.webp … 를 덮어씀(--preview 면 그 폴더에 gif만). 원본 칸은 result/anim_key 에서 읽음.
  take5.py 가 새 그림을 넣을 때 자동으로 부름.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ANIM = ROOT / "img" / "anim"
KEY = ROOT / "result" / "anim_key"  # Gemini 원본 칸(make_anim3 결과) 보관. make_anim3 가 다시 돌면 지움
CYC = {"arm_circles", "treadmill", "elliptical", "stair_climber", "stationary_bike"}  # 끝→처음으로 이어지는 원 동작
FRAMES = 22  # 목표 장수(8칸이면 칸 사이 2장씩)
MAX_FLOW = 100  # px. 이보다 크게 옮겨 가는 칸 사이는 중간 장을 만들지 않음(허리 펴기·어깨 돌리기에서 몸이 녹아 보였음)
BAD_MID = 0.25  # 끝까지 밀었을 때 남는 차이가 이 비율을 넘으면 그 사이는 중간 장 없이 넘어감
MIN_GAIN = 0.005  # 크기를 맞췄을 때 기계 겹침이 이만큼 좋아져야 크기를 바꿈
FEET = {"dumbbell_rdl"}  # 기계가 없고 몸 전체가 움직이는 동작: 발 위치로 맞춤
_of = Path(__file__).with_name("anim8_order.json")
ORDER = json.loads(_of.read_text("utf-8")) if _of.exists() else {}
NO_MID = {"thoracic_rotation", "treadmill"}  # 걷기는 두 다리가 엇갈려 광류가 다리를 섞어 버림 → 고정만

# 눈으로 보고 뺀 장(1부터): 다리가 녹거나 손이 끊긴 중간 장. 원본 칸이나 FRAMES·BAD_MID 를 바꾸면 번호도 다시 봐야 함
DROP = {"bodyweight_squat": {2}, "cable_woodchop": {5}, "hanging_leg_raise": {22}, "leg_extension": {7, 8}, "leg_swing_front": {10, 12},
        "pec_deck_fly": {16}, "standing_quad": {2, 3, 4}, "upper_trap_stretch": {7, 11, 12}}


def frames_of(d: Path, id_: str) -> list[Path]:
    """d 안의 <id>-<번호>.webp 를 번호 순서로."""
    fs = [p for p in d.glob(f"{id_}-*.webp") if p.stem.rsplit("-", 1)[1].isdigit() and p.stem.rsplit("-", 1)[0] == id_]
    return sorted(fs, key=lambda p: int(p.stem.rsplit("-", 1)[1]))


def _star(R: int, q: float = 0.7) -> tuple[np.ndarray, np.ndarray]:
    """Gemini 반짝이 워터마크 모양(네 갈래 별)과 그 바깥 띠."""
    yy, xx = np.mgrid[-R - 12:R + 13, -R - 12:R + 13]
    d = (np.abs(xx) / R) ** q + (np.abs(yy) / R) ** q
    return (d <= 1).astype(np.float32), ((d > 1.15) & (d <= 1.6)).astype(np.float32)


def unwatermark(a: np.ndarray) -> np.ndarray:
    """Gemini 8칸 그림 오른쪽 아래 칸에 찍힌 반투명 흰 별(알파 약 0.3)을 역합성으로 지움.

    검은 바탕 위에선 회색(약 77) 별로 보이고 흰 바탕 위에선 안 보임. 못 찾으면 그대로 돌려줌.
    """
    g = a.min(axis=2)
    B = ((g > 60) & (g < 98) & (a.max(axis=2) - g < 30)).astype(np.float32)
    best = (0.25, 0, 0, 0)
    for R in range(26, 47, 2):
        t, r = _star(R)
        s = cv2.filter2D(B, -1, t / t.sum()) - cv2.filter2D(B, -1, r / r.sum())
        y, x = np.unravel_index(np.argmax(s), s.shape)
        if s[y, x] > best[0]:
            best = (float(s[y, x]), R, x, y)
    _, R0, x0, y0 = best
    if not R0:
        return a
    P = 70  # 별 주변 조각만 다룸
    ty, tx = max(y0 - P, 0), max(x0 - P, 0)
    pa = a[ty:y0 + P, tx:x0 + P]
    pg, pB = g[ty:y0 + P, tx:x0 + P], B[ty:y0 + P, tx:x0 + P]
    yy, xx = np.mgrid[0:pa.shape[0], 0:pa.shape[1]].astype(np.float32)

    def remove(R, q, cx, cy, sig):
        t = ((np.abs(xx - cx) / R) ** q + (np.abs(yy - cy) / R) ** q <= 1).astype(np.float32)
        if not ((t > 0) & (pB > 0)).any():
            return None, 1e9
        al = cv2.GaussianBlur(t, (0, 0), sig) * (float(np.median(pg[(t > 0) & (pB > 0)])) / 255)
        out = np.clip((pa - al[..., None] * 255) / (1 - al[..., None]), 0, 255)
        o = out.min(axis=2)
        near = cv2.dilate(t, np.ones((9, 9), np.uint8)) > 0
        return out, float((near & (o > 25) & (o < 200) & (out.max(axis=2) - o < 30)).sum())  # 남은 회색 테두리 수

    # 별 크기·모양·중심·번짐을 남은 회색이 가장 적게 맞춤(첫 판은 외곽선이 남았음)
    fit = (None, 1e9)
    for R in range(R0 - 3, R0 + 4):
        for q in (0.6, 0.65, 0.7, 0.75, 0.8):
            for dy in range(-3, 4):
                for dx in range(-3, 4):
                    for sig in (0.7, 1.2):
                        r = remove(R, q, x0 - tx + dx, y0 - ty + dy, sig)
                        if r[1] < fit[1]:
                            fit = r
    a = a.copy()
    a[ty:y0 + P, tx:x0 + P] = fit[0]
    return a


def load(id_: str) -> list[np.ndarray]:
    """원본 칸을 읽음. 처음이면 img/anim 의 지금 그림을 원본으로 보관해 두고 씀(두 번 돌려도 중간 장이 또 끼지 않게)."""
    if not frames_of(KEY, id_):
        KEY.mkdir(parents=True, exist_ok=True)
        for p in frames_of(ANIM, id_):
            a = unwatermark(np.asarray(Image.open(p).convert("RGB")).astype(np.float32))
            Image.fromarray(a.round().astype(np.uint8)).save(KEY / p.name, quality=82, method=6)
    fs = frames_of(KEY, id_)
    if len(fs) < 2:
        raise SystemExit(f"{id_}: 그림이 2장 미만")
    return [np.asarray(Image.open(p).convert("RGB")).astype(np.float32) for p in fs]


def gray(a: np.ndarray) -> np.ndarray:
    """빨강 칠도 '내용'으로 보이게: 채널 최솟값(흰 바탕=255, 선·빨강=낮음)."""
    return a.min(axis=2)


def _solid(a: np.ndarray) -> np.ndarray:
    """검게 칠한 덩어리(기계·매트)만 남긴 반 크기 그림."""
    g = cv2.erode((gray(a) < 110).astype(np.float32), np.ones((7, 7), np.uint8))
    return cv2.resize(cv2.GaussianBlur(g, (0, 0), 3), None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)


def rescale(f: np.ndarray, ref: np.ndarray) -> tuple[np.ndarray, bool]:
    """f 의 크기·위치를 기계 덩어리 기준으로 ref 에 맞춤.

    Gemini 는 아랫줄(5~8칸)을 윗줄보다 최대 9% 작거나 크게 그려, 중간에서 기계·몸이 갑자기 커졌다 작아졌음.
    돌려주는 참/거짓 = 기계로 맞췄는지(아니면 stabilize 가 몸으로 맞춤).
    """
    h, w = f.shape[:2]
    R = _solid(ref)
    if R.sum() < 700:
        return f, False
    hh, hw = R.shape
    FR, nr = np.fft.rfft2(R, (2 * hh, 2 * hw)), np.sqrt((R ** 2).sum())

    def put(z: float, dx: float = 0, dy: float = 0) -> np.ndarray:
        M = np.float32([[z, 0, w / 2 * (1 - z) + dx], [0, z, h / 2 * (1 - z) + dy]])
        return cv2.warpAffine(f, M, (w, h), flags=cv2.INTER_AREA if z < 1 else cv2.INTER_CUBIC, borderValue=(255, 255, 255)).clip(0, 255)

    def score(z: float) -> tuple[float, float, int, int]:
        F = _solid(put(z))
        c = np.fft.irfft2(FR * np.conj(np.fft.rfft2(F, (2 * hh, 2 * hw))), (2 * hh, 2 * hw))
        y, x = np.unravel_index(c.argmax(), c.shape)
        return (float(c.max() / (nr * np.sqrt((F ** 2).sum()) + 1e-6)), z,
                2 * int(x - 2 * hw if x > hw else x), 2 * int(y - 2 * hh if y > hh else y))

    rough = [score(z) for z in (0.88, 0.91, 0.94, 0.97, 1.0, 1.03, 1.06, 1.09, 1.12)]
    z0 = max(rough)[1]
    best = max(rough + [score(z0 + k) for k in (-0.02, -0.01, 0.01, 0.02)])
    if best[0] - rough[4][0] < MIN_GAIN or abs(best[1] - 1) < 0.015:
        best = rough[4]
    if best[0] < 0.7:  # 기계 자체가 크게 움직여 겹치지 않음(힙 어브덕션 등)
        return f, False
    return put(*best[1:]), True


def feet(f: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """맨 아래 6%(발)의 바닥 높이와 가로 가운데가 같아지게 옮김."""
    def at(a):
        ys, xs = np.nonzero(gray(a) < 150)
        lo = xs[ys > ys.max() - (ys.max() - ys.min()) * 0.06]
        return (lo.min() + lo.max()) / 2, ys.max()
    (xr, yr), (xf, yf) = at(ref), at(f)
    return shift(f, np.float32([[1, 0, xf - xr], [0, 1, yf - yr]]))


def moving_mask(frames: list[np.ndarray]) -> np.ndarray:
    """어느 칸에서든 크게 달라지는 곳 = 움직이는 부분(0~1, 가장자리 부드럽게).

    선 하나가 1~2px 다시 그려진 차이는 흐리면 작아지고, 팔이 옮겨 간 차이는 크게 남음.
    """
    base = cv2.GaussianBlur(gray(frames[0]), (0, 0), 6)
    ds = [np.abs(cv2.GaussianBlur(gray(f), (0, 0), 6) - base) for f in frames[1:]]
    d = np.maximum.reduce(ds)
    m = (d > 22).astype(np.uint8)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (41, 41)))
    m = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (31, 31)))
    return np.clip(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 6), 0, 1)[..., None]


def _ecc(f: np.ndarray, ref: np.ndarray, sigma: float, w: np.ndarray, mask: np.ndarray | None) -> np.ndarray:
    # 반 크기로 맞춤(4배 빠름, 소수점 이동까지 구해서 정확도는 같음)
    g = lambda a: cv2.resize(cv2.GaussianBlur(255 - gray(a), (0, 0), sigma) / 255, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    if mask is not None:
        mask = cv2.resize(mask, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_NEAREST)
    half = w.copy()
    half[:, 2] /= 2
    try:
        _, half = cv2.findTransformECC(g(ref), g(f), half, cv2.MOTION_TRANSLATION,
                                       (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 100, 1e-4), mask, 1)
    except cv2.error:
        return w
    half[:, 2] *= 2
    return half


def find_shift(f: np.ndarray, ref: np.ndarray, static: np.ndarray | None = None,
               w: np.ndarray | None = None, cap: float = 40) -> np.ndarray:
    """f 를 ref 에 겹치는 평행 이동(2x3 행렬). static(안 움직이는 곳 마스크)이 있으면 그곳만 보고 맞춤.

    회전·확대까지 풀면 팔이 크게 움직이는 칸에서 몸 전체가 비틀려 이동만 씀.
    """
    # 큰 어긋남은 make_anim3 고정점(ANCHOR)이 이미 맞춰 둠 → 여기선 몇~수십 px 잔흔들림만
    w0 = np.eye(2, 3, dtype=np.float32) if w is None else w
    w = w0
    for sigma in (10, 3):
        w = _ecc(f, ref, sigma, w, static)
    return w if np.abs(w[:, 2]).max() <= cap else w0


def shift(f: np.ndarray, w: np.ndarray) -> np.ndarray:
    """find_shift 결과대로 옮김(빈 곳은 흰색)."""
    h, ww = f.shape[:2]
    return cv2.warpAffine(f, w, (ww, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))


def stabilize(frames: list[np.ndarray], caps: list[float] | None = None) -> tuple[list[np.ndarray], np.ndarray]:
    """칸을 1번 칸에 겹친 뒤, 안 움직이는 부분을 1번 칸으로 통일.

    1차: 그림 전체로 맞춤 → 움직이는 곳 찾기 → 2차: 안 움직이는 곳만 보고 다듬음.
    """
    ref = frames[0]
    caps = caps or [40] * (len(frames) - 1)
    ws = [find_shift(f, ref, cap=c) for f, c in zip(frames[1:], caps)]
    al = [ref] + [shift(f, w) for f, w in zip(frames[1:], ws)]
    static = ((moving_mask(al)[..., 0] < 0.5) * 255).astype(np.uint8)
    if static.mean() > 25:
        ws = [find_shift(f, ref, static, w, c) for f, w, c in zip(frames[1:], ws, caps)]
        al = [ref] + [shift(f, w) for f, w in zip(frames[1:], ws)]
    m = moving_mask(al)
    return [ref] + [m * f + (1 - m) * ref for f in al[1:]], m


def _prep(a: np.ndarray) -> np.ndarray:
    ink = (gray(a) < 200).astype(np.uint8)
    dt = cv2.distanceTransform(1 - ink, cv2.DIST_L2, 5)
    return np.clip(255 - dt * 4, 0, 255).astype(np.uint8)


def _flow(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    # DIS: 가는 선이 수십 px 옮겨 가도 따라감(Farneback 은 거의 0으로 나와 중간 장이 앞 장과 같았음)
    return cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(_prep(a), _prep(b), None)


def _warp(img: np.ndarray, f: np.ndarray, t: float) -> np.ndarray:
    h, w = img.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    return cv2.remap(img, gx + t * f[..., 0], gy + t * f[..., 1], cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)


def _dist(a: np.ndarray, b: np.ndarray) -> float:
    """두 칸이 얼마나 다른지(선 떨림은 흐려서 뺌)."""
    return float(np.abs(cv2.GaussianBlur(gray(a), (0, 0), 6) - cv2.GaussianBlur(gray(b), (0, 0), 6)).mean())


def mids(a: np.ndarray, b: np.ndarray, n: int, m: np.ndarray) -> list[np.ndarray]:
    """a→b 사이 n장. 앞 절반은 a를 앞으로 밀고, 뒤 절반은 b를 뒤로 밀어 씀(섞지 않음)."""
    if n <= 0:
        return []
    fba, fab = _flow(b, a), _flow(a, b)
    mag = np.hypot(fba[..., 0], fba[..., 1])[m[..., 0] > 0.5]
    # 움직임이 너무 크거나, 끝까지 밀어도 다음 칸과 안 닮으면(찢어지고 녹은 그림) 중간 장을 만들지 않음
    if mag.size and np.percentile(mag, 99.9) > MAX_FLOW or _dist(_warp(a, fba, 1), b) > max(BAD_MID * _dist(a, b), 1.2):
        return []
    out = []
    for k in range(1, n + 1):
        t = k / (n + 1)
        w = _warp(a, fba, t) if t <= 0.5 else _warp(b, fab, 1 - t)
        out.append(m * w + (1 - m) * a)  # 안 움직이는 부분은 그대로
    return out


def keys(id_: str) -> tuple[list[np.ndarray], np.ndarray]:
    """원본 칸의 크기·위치를 맞추고 고정까지 끝낸 칸들."""
    fr = load(id_)
    fit = [(feet(f, fr[0]), True) if id_ in FEET else rescale(f, fr[0]) for f in fr[1:]]
    # 기계로 맞춘 칸은 8px 안에서만 더 다듬음(몸 움직임에 끌려 벽·기계가 밀리던 것 방지)
    return stabilize([fr[0]] + [f for f, _ in fit], [8 if ok else 40 for _, ok in fit])


def run(id_: str, n_mid: int | None = None) -> list[np.ndarray]:
    """고정 + 중간 장을 끼운 전체 장 목록. n_mid 없으면 많이 움직이는 칸 사이에 더 많이 넣어 속도를 고르게 함(합계 FRAMES 쯤)."""
    st, m = keys(id_)
    cyc = id_ in CYC
    even = n_mid is None and not cyc and id_ not in NO_MID
    if even:  # 앞 칸과 거의 같은 칸은 뺌(잠깐 멈춘 것처럼 보임). 첫·마지막 칸은 남김
        total = sum(_dist(a, b) for a, b in zip(st, st[1:]))
        kept = [st[0]]
        for a in st[1:-1]:
            if _dist(kept[-1], a) > 0.04 * total:
                kept.append(a)
        st = kept + [st[-1]]
    pairs = list(zip(st, st[1:])) + ([(st[-1], st[0])] if cyc else [])  # 원 동작은 마지막 → 첫 칸 사이도 채움
    if even:
        d = np.array([_dist(a, b) for a, b in pairs])
        ns = [min(6, max(0, round((FRAMES - 1) * x / d.sum()) - 1)) for x in d]
    else:
        ns = [n_mid if n_mid is not None else 0 if id_ in NO_MID else 2] * len(pairs)
    out = [st[0]]
    for (a, b), n in zip(pairs, ns):
        out += mids(a, b, n, m) + [b]
    if even:
        out = [f for k, f in enumerate(out, 1) if k not in DROP.get(id_, ())]
    return out[:-1] if cyc else out

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="+")
    ap.add_argument("--mid", type=int)
    ap.add_argument("--preview")
    a = ap.parse_args()
    for id_ in a.ids:
        fr = [Image.fromarray(f.clip(0, 255).astype(np.uint8)) for f in run(id_, a.mid)]
        if a.preview:
            p = Path(a.preview)
            p.mkdir(parents=True, exist_ok=True)
            small = [f.resize((400, 300)) for f in fr]
            seq = small + small[::-1][1:-1]
            seq[0].save(p / f"{id_}.gif", save_all=True, append_images=seq[1:], duration=1900 // len(small), loop=0)
            continue
        for f in frames_of(ANIM, id_):
            f.unlink()
        for k, f in enumerate(fr, 1):
            f.save(ANIM / f"{id_}-{k}.webp", quality=82, method=6)
        print(id_, len(fr))


if __name__ == "__main__":
    main()
