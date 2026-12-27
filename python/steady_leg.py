"""레그 익스텐션 흔들림 제거: 3장마다 1.8px 밀린 것을 되돌리고, 안 움직이는 상체·의자는 첫 장 것으로 고정.

사용: python -B steady_leg.py  (result/before_v47/ 에 옮겨 둔 원래 그림을 읽어 img/anim 을 덮어씀)
"""
import shutil
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import shift

ROOT = Path(__file__).resolve().parent.parent
ANIM, OLD = ROOT / "img" / "anim", ROOT / "result" / "before_v47"
ID, N = "leg_extension", 24
DX = [0, 0.2, 1.8]  # 의자 밑판으로 잰 가로 밀림. 모음 그림의 칸 번호(1~3)마다 같음

OLD.mkdir(parents=True, exist_ok=True)
for k in range(1, N + 1):
    if not (OLD / f"{ID}-{k}.webp").exists():
        shutil.copy(ANIM / f"{ID}-{k}.webp", OLD)
fr = [np.asarray(Image.open(OLD / f"{ID}-{k}.webp").convert("RGB")).astype(np.float32) for k in range(1, N + 1)]
fr = [shift(f, (0, -DX[k % 3], 0), order=3, mode="nearest") if DX[k % 3] else f for k, f in enumerate(fr)]
x = np.arange(800, dtype=np.float32)
still = np.interp(x, [335, 375], [1, 0])[None, :, None]  # 허벅지 중간에서 자연스럽게 이어짐
for k, f in enumerate(fr, 1):
    a = np.clip(fr[0] * still + f * (1 - still), 0, 255)
    Image.fromarray(a.round().astype(np.uint8)).save(ANIM / f"{ID}-{k}.webp", quality=90, method=6)
