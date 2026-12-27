"""옛 동작 그림의 첫 장·끝 장 두 종목을 1280x720 한 장에 넣어 Gemini 영상 입력을 만듦(영상 1편 = 2종목).

사용: python -B pair_in.py <h|v> <id1> <id2>   h=좌우, v=위아래(누운 동작)
  → result/gem6/<id1>+<id2>-a.png(시작)·-b.png(끝). 바꾸기 전 그림은 result/before_v48/ 에 한 번만 복사하고 거기서 읽음.
"""
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ANIM, OLD, OUT = ROOT / "img/anim", ROOT / "result/before_v48", ROOT / "result/gem6"
VW, VH, PAD = 1280, 720, 24


def ends(id_: str) -> list[Image.Image]:
    """첫 장·끝 장을 같은 영역으로 잘라 돌려줌(기계 위치가 두 장에서 같아야 하므로 따로 맞추지 않음)."""
    if not (OLD / f"{id_}-1.webp").exists():
        OLD.mkdir(parents=True, exist_ok=True)
        for p in ANIM.glob(f"{id_}-*.webp"):
            shutil.copy(p, OLD / p.name)
    n = len([p for p in OLD.glob(f"{id_}-*.webp") if p.stem[len(id_) + 1:].isdigit()])
    ims = [Image.open(OLD / f"{id_}-{k}.webp").convert("RGB") for k in (1, n)]
    ink = np.min([np.asarray(i.convert("L")) for i in ims], axis=0) < 200
    ys, xs = np.where(ink.any(axis=1))[0], np.where(ink.any(axis=0))[0]
    box = (int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1)
    return [i.crop(box) for i in ims]


def main(way: str, *ids: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    w, h = (VW // 2, VH) if way == "h" else (VW, VH // 2)
    pages = [Image.new("RGB", (VW, VH), "white") for _ in range(2)]
    for k, id_ in enumerate(ids):
        pair = ends(id_)
        s = min((w - 2 * PAD) / pair[0].width, (h - 2 * PAD) / pair[0].height)
        size = (round(pair[0].width * s), round(pair[0].height * s))
        at = ((k * w if way == "h" else 0) + (w - size[0]) // 2, (k * h if way == "v" else 0) + (h - size[1]) // 2)
        for page, im in zip(pages, pair):
            page.paste(im.resize(size, Image.LANCZOS), at)
        print(id_, "크기", size, "자리", at, f"{s:.2f}배")
    for page, t in zip(pages, "ab"):
        page.save(OUT / f"{'+'.join(ids)}-{t}.png")


if __name__ == "__main__":
    main(*sys.argv[1:])
