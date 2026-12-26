"""완성된 동작 그림을 머리 위치 기준으로 가운데 맞추거나, 주춤하는 장면을 빼고 번호를 다시 매김.

사용: python -B recenter.py <id> [--head] [--skip 14,15]
  --head: 모든 장면의 머리 가로 위치를 화면 가운데(400)로. 몸이 옆으로 흘러가는 동작용.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image

ANIM = Path(__file__).resolve().parent.parent / "img" / "anim"


def head_x(im: Image.Image) -> float:
    """그림 맨 위 45px(머리)의 가로 중심."""
    g = np.asarray(im.convert("L")) < 150
    top = int(np.where(g.any(axis=1))[0][0])
    xs = np.where(g[top:top + 45].any(axis=0))[0]
    return (xs[0] + xs[-1]) / 2


def run(id_: str, head: bool, skip: set[int]) -> None:
    n = len([p for p in ANIM.glob(f"{id_}-*.webp") if p.stem[len(id_) + 1:].isdigit()])
    fr = [Image.open(ANIM / f"{id_}-{k}.webp").convert("RGB") for k in range(1, n + 1) if k not in skip]
    if head:
        out = []
        for f in fr:
            c = Image.new("RGB", f.size, "white")
            c.paste(f, (round(f.width / 2 - head_x(f)), 0))
            out.append(c)
        fr = out
    for k in range(1, n + 1):
        (ANIM / f"{id_}-{k}.webp").unlink()
    for k, f in enumerate(fr, 1):
        f.save(ANIM / f"{id_}-{k}.webp", quality=88, method=6)
    print(id_, n, "->", len(fr), "머리 위치", [round(head_x(f)) for f in fr])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--head", action="store_true")
    ap.add_argument("--skip", default="")
    a = ap.parse_args()
    run(a.id, a.head, {int(x) for x in a.skip.split(",") if x})
