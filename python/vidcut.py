"""Gemini 영상에서 잘라 온 장면 모음(가로 cols x 세로 2)을 앱용 동작 그림으로 만듦.

영상은 카메라가 고정돼 기계·몸통이 안 흔들리므로 위치 맞춤은 하지 않고, 전체 장면의 바깥 테두리를 한 번에 가운데로 옮김.
사용: python -B vidcut.py <id> <cols> <모음1.png> [<모음2.png> ...] [--rev] [--drop 1,2] [--scale 1.0] [--rows 1]
  원본 모음은 result/vid_sheet/<id>-n.png 로 보관, 결과는 img/anim/<id>-1.webp ... 를 덮어씀.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ANIM, SHEET = ROOT / "img" / "anim", ROOT / "result" / "vid_sheet"
W, H = 800, 600
ROW = 367.5 / 734  # 화면을 높이 734로 찍는데 장면 한 줄은 367.5


def cells(p: Path, cols: float, rows: int = 2) -> list[np.ndarray]:
    """모음 한 장을 장면별로 자르고 옅은 회색 얼룩을 흰색으로."""
    im = Image.open(p).convert("RGB")
    w, h = im.width / cols, im.height * (1 / rows if rows != 2 or im.height == 750 else ROW)
    size = (int(w) - 2, int(h) - 2)
    out = []
    for r in range(rows):
        for c in range(round(cols)):
            x, y = c * w + 1, r * h + 1  # 소수점 위치 그대로 잘라야 줄이 바뀔 때 그림이 1px 튀지 않음
            box = (x, y, min(x + size[0], im.width), min(y + size[1], im.height))
            a = np.asarray(im.resize(size, Image.BICUBIC, box=box)).astype(np.float32)
            out.append(np.clip((a - 12) * 255 / (238 - 12), 0, 255))
    return out


def uncable(f: np.ndarray, x: int, y: int) -> None:
    """(x, y)에서 아래로 내려가는 가는 줄 하나를 굵은 물체를 만날 때까지 지움."""
    while y < f.shape[0]:
        row = np.where(f[y, x - 9:x + 6].min(axis=1) < 170)[0] + x - 9
        if not len(row):
            return
        run = [int(row[np.abs(row - x).argmin()])]
        while f[y, run[0] - 1].min() < 170:
            run.insert(0, run[0] - 1)
        while run[-1] + 1 < f.shape[1] and f[y, run[-1] + 1].min() < 170:
            run.append(run[-1] + 1)
        if len(run) > 7:
            return
        f[y, run[0] - 2:run[-1] + 3] = 255
        x, y = (run[0] + run[-1]) // 2, y + 1


def unpink(f: np.ndarray, box: tuple[int, int, int, int]) -> None:
    """box 안의 분홍 근육색만 흰색으로(검은 선은 밝기를 그대로 둠)."""
    x0, y0, x1, y1 = box
    p = f[y0:y1, x0:x1]
    r = p[..., 0]
    k = r - p[..., 1:].min(axis=2) > 12
    p[k] = np.clip(r[k] * 1.05, 0, 255)[:, None]


def bbox(fr: list[np.ndarray]) -> tuple[int, int, int, int]:
    """모든 장면을 합친 그림 영역(x0, y0, x1, y1)."""
    ink = np.min([f.min(axis=2) for f in fr], axis=0) < 150
    ys, xs = np.where(ink.any(axis=1))[0], np.where(ink.any(axis=0))[0]
    return xs[0], ys[0], xs[-1] + 1, ys[-1] + 1


def run(id_: str, cols: float, sheets: list[Path], rev: bool, drop: set[int], scale: float,
        cable: tuple[int, int] | None = None, pink: tuple[int, ...] | None = None, rows: int = 2,
        dup: list[list[int]] = (), still: list[list[int]] = (),
        ink: list[list[int]] = ()) -> int:
    SHEET.mkdir(parents=True, exist_ok=True)
    for k, p in enumerate(sheets, 1):
        if p.parent != SHEET:
            shutil.copy(p, SHEET / f"{id_}-{k}.png")
    fr = [f for p in sheets for f in cells(p, cols, rows)]
    fr = [f for k, f in enumerate(fr, 1) if k not in drop]
    fr = fr[::-1] if rev else fr
    for f in fr if cable else []:
        uncable(f, *cable)
    for f in fr if pink else []:
        unpink(f, pink)
    for f in fr:
        for a, b, c, d, dy in dup:
            f[b:d, a:c] = f[b + dy:d + dy, a:c].copy()
    for f in fr:
        for a, b, c, d in ink:
            p = f[b:d, a:c]
            p[p.max(axis=2) < 130] = 0
    for f in fr[1:]:
        for a, b, c, d in still:
            f[b:d, a:c] = fr[0][b:d, a:c]
    x0, y0, x1, y1 = bbox(fr)
    s = min((H - 24) / (y1 - y0), (W - 24) / (x1 - x0)) * scale
    size = (round((x1 - x0) * s), round((y1 - y0) * s))
    out = []
    for f in fr:
        c = Image.new("RGB", (W, H), "white")
        part = Image.fromarray(f[y0:y1, x0:x1].astype(np.uint8)).resize(size, Image.LANCZOS)
        c.paste(part, ((W - size[0]) // 2, (H - size[1]) // 2))
        out.append(c)
    for p in ANIM.glob(f"{id_}-*.webp"):
        if p.stem[len(id_) + 1:].isdigit():
            p.unlink()
    for k, c in enumerate(out, 1):
        c.save(ANIM / f"{id_}-{k}.webp", quality=82, method=6)
    g = [np.asarray(c.convert("L").resize((200, 150)), np.float32) for c in out]
    d = [float(np.abs(b - a).mean()) for a, b in zip(g, g[1:])]
    print(id_, len(out), "장", size, "장면 사이 변화", " ".join(f"{v:.1f}" for v in d))
    return len(out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("cols", type=float)
    ap.add_argument("sheets", nargs="+", type=Path)
    ap.add_argument("--rev", action="store_true")
    ap.add_argument("--drop", default="")
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--uncable", default="", help="지울 줄이 시작하는 장면 안 위치 x,y")
    ap.add_argument("--unpink", default="", help="잘못 칠해진 분홍색을 지울 장면 안 영역 x0,y0,x1,y1")
    ap.add_argument("--rows", type=int, default=2, help="모음 한 장의 세로 줄 수")
    ap.add_argument("--dup", default="", help="Gemini 별표 지우기: x0,y0,x1,y1,dy 영역을 dy만큼 떨어진 곳으로 덮음(여러 개는 ;)")
    ap.add_argument("--still", default="", help="안 움직이는 x0,y0,x1,y1 영역을 첫 장으로 고정(여러 개는 ;)")
    ap.add_argument("--ink", default="", help="검은 물체 위 Gemini 별표 지우기: x0,y0,x1,y1 안의 짙은 회색을 검게(여러 개는 ;)")
    a = ap.parse_args()
    boxes = lambda s: [[int(v) for v in b.split(",")] for b in s.split(";") if b]
    run(a.id, a.cols, a.sheets, a.rev, {int(x) for x in a.drop.split(",") if x}, a.scale,
        tuple(int(v) for v in a.uncable.split(",")) if a.uncable else None,
        tuple(int(v) for v in a.unpink.split(",")) if a.unpink else None, a.rows,
        boxes(a.dup), boxes(a.still), boxes(a.ink))
