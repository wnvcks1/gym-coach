"""Gemini 로 그린 시작·끝 자세 그림을 img/anim/<id>-1.webp, -2.webp 로 변환함.

입력(result/gemini_anim/):
  <id>-pair.png       한 장 안에 왼쪽=시작, 오른쪽=끝 자세 (있으면 이쪽 우선)
  <id>-1.png, -2.png  같은 대화에서 고쳐 그린 두 장(같은 화면 배치로 캡처)
두 장 캡처와 맨몸 동작 두 칸은 좌표를 그대로 씀(맨몸은 선 겹침으로 맞추면 몸통에 붙어 발이 어긋남).
벽·기둥·기구가 있는 두 칸은 Gemini 가 칸 위치를 조금씩 어긋나게 그려서 선 겹침으로 맞춤.

사용: python make_gemini_anim.py
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

from make_anim import OUT, ROOT, compose

SRC = ROOT / "result" / "gemini_anim"
EQUIP = {k: v[0] for k, v in json.loads((ROOT / "python" / "anim_prompts.json").read_text("utf-8")).items()}


def load(p: Path) -> np.ndarray:
    """선 진하기 배열(0=흰색). 옅은 회색 얼룩과 오른쪽 아래 Gemini 별표는 지움."""
    im = Image.open(p).convert("L")
    if im.width > 1020:  # 원본 다운로드(2752px)와 화면 캡처(1020px) 크기 맞춤
        im = im.resize((1020, round(im.height * 1020 / im.width)), Image.LANCZOS)
    a = 1 - np.asarray(im, np.float32) / 255
    a[a < 0.25] = 0
    h, w = a.shape
    a[int(h * 0.92):, int(w * 0.92):] = 0
    return a


def split(a: np.ndarray, gap: int = 8) -> tuple[np.ndarray, np.ndarray]:
    """두 칸 그림을 정확히 반으로 나눔. 가운데 세로 구분선(가는 선)만 지우고 벽·기둥은 남김."""
    h, w = a.shape
    c = w // 2
    a = a.copy()
    band = a[:, c - gap:c + gap]
    band[:, (band > 0.25).sum(0) > h * 0.6] = 0
    # 한 칸의 기구가 가운데선을 넘어 옆 칸에 조각으로 남는 것: 덩어리 중 작은 쪽 조각을 지움
    lab, _ = ndimage.label(a > 0)
    for k in np.unique(lab[:, c - 1:c + 1]):
        m = lab == k
        l, r = m[:, :c].sum(), m[:, c:].sum()
        if k and l and r:
            side = a[:, :c] if l < r else a[:, c:]
            side[(m[:, :c] if l < r else m[:, c:])] = 0
    return a[:, :c], a[:, c:2 * c]


def main() -> None:
    """result/gemini_anim 의 모든 종목을 변환."""
    OUT.mkdir(parents=True, exist_ok=True)
    for i in sorted({p.name.rsplit("-", 1)[0] for p in SRC.glob("*.png")}):
        pair = SRC / f"{i}-pair.png"
        a, b = split(load(pair)) if pair.exists() else (load(SRC / f"{i}-1.png"), load(SRC / f"{i}-2.png"))
        free = not EQUIP[i] or "band" in EQUIP[i] or "dumbbell" in EQUIP[i]  # 고정된 물체가 없는 동작
        for n, im in enumerate(compose(a, b, search=True, fixed=not pair.exists() or free), 1):
            im.save(OUT / f"{i}-{n}.webp", quality=82, method=6)
        print(i)


if __name__ == "__main__":
    t = np.zeros((10, 40), np.float32)
    t[2:8, 2:12] = t[2:8, 28:38] = 1
    t[:, 20] = 1  # 구분선
    t[:, 5] = 1  # 벽(남아야 함)
    l, r = split(t)
    assert l[:, 5].sum() == 10 and l[:, 15:].sum() == 0 and r.sum() == 60
    t = np.zeros((10, 40), np.float32)
    t[2:8, 2:16] = t[2:8, 28:38] = 1
    t[4, 16:23] = 1  # 왼쪽 칸 물체가 가운데선을 넘음 → 오른쪽 조각만 지워짐
    l, r = split(t)
    assert l[4, 16:20].sum() == 4 and r[:, :8].sum() == 0 and r.sum() == 60
    main()
