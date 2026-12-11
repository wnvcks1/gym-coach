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

H = Path(__file__).parent
SRC = H.parent / "result" / "gemini_anim3"
k, cap = sys.argv[1], Path(sys.argv[2])
dst = SRC / f"{k}-tri.png"
old = SRC / "old" / f"{k}-tri.png"
old.parent.mkdir(exist_ok=True)
if dst.exists() and not old.exists():
    shutil.move(dst, old)
Image.open(cap).convert("RGB").save(dst)
f = H / "anim5_ids.json"
ids = json.loads(f.read_text("utf-8")) if f.exists() else []
if k not in ids:
    ids.append(k)
    f.write_text(json.dumps(ids) + "\n", "utf-8")
r = subprocess.run([sys.executable, "-B", str(H / "make_anim3.py"), k], capture_output=True, text=True, encoding="utf-8", cwd=H)
if r.returncode:
    raise SystemExit(r.stderr[-800:])
ims = [Image.open(H.parent / "img" / "anim" / f"{k}-{i}.webp").convert("RGB") for i in range(1, 6)]
red = [int(((np.asarray(a).astype(int)[..., 0] - np.asarray(a).astype(int)[..., 1]) > 40).sum()) for a in ims]
w, h = ims[0].size
out = Image.new("RGB", (w * 5, h), "white")
for i, a in enumerate(ims):
    out.paste(a, (i * w, 0))
(SRC / "strip").mkdir(exist_ok=True)
out.resize((w * 5 // 2, h // 2)).save(SRC / "strip" / f"{k}.png")
print(r.stdout.strip(), "red", red)