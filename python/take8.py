"""Gemini 8칸(2줄×4칸) 캡처를 넣어 img/anim/<id>-1..8.webp 로 변환함. anim8_ids.json 에 id 를 올린 뒤 take5.py 를 부름.

칸 순서는 책 읽는 순서(윗줄 → 아랫줄) 그대로. 오른쪽 아래 Gemini 회색 별표는 넣기 전에 지움.

    python take8.py <id> <캡처.png> [칸 순서 예: 1,5,2,3,6,4,7,8]

Gemini 가 아랫줄을 조금 되돌려 그렸으면 순서를 주어 몸 위치 순으로 다시 세움(anim8_order.json 에 적어 두면 make_anim3 가 그 순서로 저장).
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

H = Path(__file__).parent


k = sys.argv[1]
f = H / "anim8_ids.json"
ids = json.loads(f.read_text("utf-8")) if f.exists() else []
if k not in ids:
    f.write_text(json.dumps(ids + [k]) + "\n", "utf-8")
fo = H / "anim8_order.json"
orders = json.loads(fo.read_text("utf-8")) if fo.exists() else {}
if len(sys.argv) > 3:
    orders[k] = [int(v) for v in sys.argv[3].split(",")]
    assert sorted(orders[k]) == list(range(1, 9)), orders[k]
else:
    orders.pop(k, None)
fo.write_text(json.dumps(orders) + "\n", "utf-8")
cap = Image.open(sys.argv[2]).convert("RGB")
g = np.asarray(cap, dtype=float).mean(2) / 255
y0, x0 = int(g.shape[0] * 0.75), int(g.shape[1] * 0.86)
c = g[y0:, x0:]
cap = np.asarray(cap).copy()  # 오른쪽 아래 Gemini 회색 별표만 지움: 검은 선·기계(0.45 아래)와 빨강(채도 있음)은 남김
sat = np.ptp(cap[y0:, x0:].astype(int), axis=2)
cap[y0:, x0:][(c > 0.45) & (c < 0.97) & (sat < 25)] = 255  
clean = H.parent / "result" / "gemini_anim3" / f"{k}-cap.png"
Image.fromarray(cap).save(clean)
r = subprocess.run([sys.executable, "-B", str(H / "take5.py"), k, str(clean)], cwd=H)
clean.unlink()
if r.returncode:
    sys.exit(r.returncode)
print("done")
