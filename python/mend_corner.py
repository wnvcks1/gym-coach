"""마지막 칸의 지워진 발 되살리기.

make_anim3.load 가 Gemini 별표 자리(그림 오른쪽 아래 6% x 10%)를 통째로 비워 8번 칸의 발·기계 다리가 같이 사라졌음.
원본 시트에서 그 구석만 다시 떠 와 result/anim_key 의 8번 칸에 붙임. 여러 번 돌려도 결과가 같음.

사용: python -B mend_corner.py <전후 비교 그림 경로> [<id> ...]   (id 가 없으면 원본 시트가 있는 운동 전부) → 이어서 stabilize.py <id>
"""
import sys
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from PIL import Image

import stabilize as S

SRC = S.ROOT / "result" / "gemini_anim3"


def mend(id_: str) -> tuple[str, str, np.ndarray | None, np.ndarray | None]:
    """한 운동의 별표 칸을 고침. (id, 결과 글, 고치기 전, 고친 뒤)"""
    cv2.setNumThreads(1)
    o = S.ORDER.get(id_)
    fs = S.frames_of(S.KEY, id_)
    p = fs[o.index(8)] if o and 8 in o else fs[-1]
    key = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
    raw = np.asarray(Image.open(SRC / f"{id_}-tri.png").convert("RGB")).astype(np.float32)
    H, W = raw.shape[:2]
    x0 = int(W * 0.70)
    part = raw[:, x0:]
    ys, xs = np.nonzero(S.gray(key) < 200)
    y1, y2, xa, xb = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    tpl = cv2.GaussianBlur(255 - S.gray(key)[y1:y2, xa:xb], (0, 0), 3)
    tpl = cv2.resize(tpl, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    ph = np.nonzero((S.gray(part) < 200).any(1))[0]
    guess = (y2 - y1) / (ph.max() - ph.min() + 1)  # 내용 높이 비율 근처만 찾음

    def at(z: float) -> tuple[float, float, int, int]:
        g = cv2.resize(cv2.GaussianBlur(255 - S.gray(part), (0, 0), 3 / z), None, fx=z / 2, fy=z / 2, interpolation=cv2.INTER_AREA)
        g = cv2.copyMakeBorder(g, 60, 60, 60, 60, cv2.BORDER_CONSTANT, value=0)
        if g.shape[0] < tpl.shape[0] or g.shape[1] < tpl.shape[1]:
            return 0.0, z, 0, 0
        _, v, _, (x, y) = cv2.minMaxLoc(cv2.matchTemplate(g, tpl, cv2.TM_CCOEFF_NORMED))
        return v, z, 2 * (x - 60), 2 * (y - 60)

    best = max(at(guess * k) for k in np.arange(0.90, 1.105, 0.01))
    best = max(best, *(at(best[1] * k) for k in (0.9925, 0.995, 0.9975, 1.0025, 1.005, 1.0075)))
    v, z, px, py = best
    if v < 0.8:
        return id_, f"안 맞음 {v:.2f}", None, None
    M = np.float32([[z, 0, xa - px], [0, z, y1 - py]])
    corner = np.zeros((H, W), np.float32)
    corner[int(H * 0.9):, int(W * 0.94):] = 1
    c = cv2.warpAffine(corner[:, x0:], M, (800, 600))
    new = cv2.warpAffine(part, M, (800, 600), flags=cv2.INTER_CUBIC, borderValue=(255,) * 3).clip(0, 255)
    w = S.find_shift(new, key, ((cv2.dilate(c, np.ones((9, 9))) < 0.1) * 255).astype(np.uint8), cap=6)  # 구석 말고 나머지로 다듬음
    new = S.shift(new, w)
    c = (cv2.warpAffine(c, w, (800, 600), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) > 0.5).astype(np.float32)[..., None]
    new = np.where(new > 235, 255, new)  # 원본 바탕의 옅은 얼룩
    lost = int(((S.gray(new) < 170) & (c[..., 0] > 0) & (S.gray(key) > 220)).sum())
    if lost < 40:
        return id_, f"지워진 것 없음({lost})", None, None
    out = new * c + key * (1 - c)
    Image.fromarray(out.round().astype(np.uint8)).save(p, quality=90, method=6)
    return id_, f"맞음 {v:.2f} 되살린 점 {lost}", key, out


if __name__ == "__main__":
    ids = sys.argv[2:] or sorted({p.stem[:-4] for p in SRC.glob("*-tri.png") if S.frames_of(S.KEY, p.stem[:-4])} - S.CYC - {"thoracic_rotation"})
    rows = []
    with ProcessPoolExecutor(4) as ex:
        for i, msg, a, b in ex.map(mend, ids):
            print(i, msg, flush=True)
            if b is not None:
                rows.append((i, a, b))
    s = np.full((300 * max(1, (len(rows) + 2) // 3), 2400, 3), 255, np.uint8)
    for n, (i, a, b) in enumerate(rows):
        t = cv2.resize(np.hstack([a, b]).clip(0, 255).astype(np.uint8), (800, 300), interpolation=cv2.INTER_AREA)
        cv2.putText(t, i, (5, 14), 0, 0.45, (200, 0, 0), 1)
        s[300 * (n // 3):300 * (n // 3) + 300, 800 * (n % 3):800 * (n % 3) + 800] = t
    Image.fromarray(s).save(sys.argv[1])
