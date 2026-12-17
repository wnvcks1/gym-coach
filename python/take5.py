"""Gemini 5칸 그림 캡처를 받아 넣고 img/anim/<id>-1..5.webp 로 변환함.

이전 원본(3·4칸)은 result/gemini_anim3/old/ 로 옮겨 둠(되돌리기용).
결과 확인용 띠 그림 result/gemini_anim3/strip/<id>.png 도 만듦.

    python take5.py <id> <캡처.png>
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from anim3_prompt import CUT, GRID, panels

H = Path(__file__).parent
SRC = H.parent / "result" / "gemini_anim3"
k, cap = sys.argv[1], Path(sys.argv[2])
dst = SRC / f"{k}-tri.png"
old = SRC / "old" / f"{k}-tri.png"
old.parent.mkdir(exist_ok=True)
if dst.exists() and not old.exists():
    shutil.move(dst, old)
im = Image.open(cap).convert("RGB")
if k in GRID:  # 2줄 격자 → 줄 사이 빈 가로줄에서 잘라 한 줄로 이어 붙임(make_anim3 는 가로 한 줄만 나눔)
    a = np.asarray(im.convert("L"))
    rows = a.shape[0]
    ink = (a < 200).sum(1)
    lo, hi = int(rows * 0.3), int(rows * 0.7)
    cut = lo + int(np.argmin(ink[lo:hi]))
    top, bot = im.crop((0, 0, im.width, cut)), im.crop((0, cut, im.width, rows))
    h2 = max(top.height, bot.height)
    row = Image.new("RGB", (im.width * 2, h2), "white")
    row.paste(top, (0, 0)); row.paste(bot, (im.width, 0))
    im = row
if k in CUT:  # 5칸 그림의 앞 CUT[k] 칸만
    x, d = im.width * CUT[k] // 5, im.width // 16
    col = (np.asarray(im.convert("L")) < 200).sum(0)
    x = x - d + int(np.argmin(col[x - d:x + d]))  # 경계 근처 빈 세로줄에서 자름
    im = im.crop((0, 0, x, im.height))
im.save(dst)
f = H / "anim5_ids.json"
ids = json.loads(f.read_text("utf-8")) if f.exists() else []
if k not in ids:
    ids.append(k)
    f.write_text(json.dumps(ids) + "\n", "utf-8")
r = subprocess.run([sys.executable, "-B", str(H / "make_anim3.py"), k], capture_output=True, text=True, encoding="utf-8", cwd=H)
if r.returncode:
    raise SystemExit(r.stderr[-800:])
ims = [Image.open(H.parent / "img" / "anim" / f"{k}-{i}.webp").convert("RGB") for i in range(1, int(r.stdout.split()[-1]) + 1)]
red = [int(((np.asarray(a).astype(int)[..., 0] - np.asarray(a).astype(int)[..., 1]) > 40).sum()) for a in ims]
w, h = ims[0].size
n = len(ims)
out = Image.new("RGB", (w * n, h), "white")
for i, a in enumerate(ims):
    out.paste(a, (i * w, 0))
(SRC / "strip").mkdir(exist_ok=True)
out.resize((w * n // 2, h // 2)).save(SRC / "strip" / f"{k}.png")
print(r.stdout.strip(), "red", red)
# 고정(안 움직이는 부분 통일) + 칸 사이 중간 장
s = subprocess.run([sys.executable, "-B", str(H / "stabilize.py"), k], capture_output=True, text=True, encoding="utf-8", cwd=H)
if s.returncode:
    raise SystemExit(s.stderr[-800:])
print(s.stdout.strip())