"""Wan2.2 영상 한 편에 나란히 넣은 세 동작을 앱용 그림으로 나눔(앱에는 안 넣고 result/wan5/ 에만 저장).

모음 그림은 가로 312px 칸 4개. result/vid_sheet/wan5-<r|l|t>-<n>.png 로 보관돼 있음.
사용: python -B wan5.py
"""
from __future__ import annotations

import base64
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

from vidcut import H, ROOT, SHEET, W, bbox

# 케이블 21장면에서 줄 끝 까만 공의 높이(그림에서 읽은 값) = 동작 진행 정도
BALL = [205, 205, 209, 217, 230, 246, 264, 280, 290, 293, 294, 291, 283, 271, 254, 238, 224, 217, 208, 204, 208]
OUT = ROOT / "result" / "wan5"
CW = 312


def load(tag: str, n: int) -> list[np.ndarray]:
    """모음에서 앞 n칸을 읽고 옅은 회색 얼룩을 흰색으로."""
    fr = []
    for p in sorted(SHEET.glob(f"wan5-{tag}-*.png")):
        a = np.asarray(Image.open(p).convert("RGB")).astype(np.float32)
        a = np.clip((a - 12) * 255 / (238 - 12), 0, 255)
        fr += [a[1:-2, k * CW:(k + 1) * CW].copy() for k in range(4)]
    return fr[:n]


def shift(f: np.ndarray, dx: np.ndarray) -> np.ndarray:
    """화소마다 dx만큼 오른쪽으로 옮김(소수점 가능)."""
    y, x = np.mgrid[0:f.shape[0], 0:f.shape[1]].astype(np.float32)
    return np.stack([map_coordinates(f[..., c], [y, x - dx], order=1, cval=255.0) for c in range(3)], -1)


def offset(ref: np.ndarray, f: np.ndarray, box: tuple[int, int, int, int], r: int = 40) -> float:
    """box 안에서 f를 몇 px 옮기면 ref와 가장 잘 겹치는지(0.5px 단위)."""
    x0, y0, x1, y1 = box
    a, b = (np.pad(255 - q[y0:y1, x0:x1].min(axis=2), ((0, 0), (r + 1, r + 1))) for q in (ref, f))

    def err(d: float) -> float:
        m = (np.roll(b, int(np.floor(d)), 1) + np.roll(b, int(np.ceil(d)), 1)) / 2
        return float(((a - m) ** 2).mean())

    best = min(range(-r, r + 1), key=err)
    return min((best - .5, best, best + .5), key=err)


def save(id_: str, fr: list[np.ndarray]) -> None:
    """전체 장면의 바깥 테두리를 한 번에 가운데로 옮겨 저장."""
    x0, y0, x1, y1 = bbox(fr)
    s = min((H - 24) / (y1 - y0), (W - 24) / (x1 - x0))
    size = (round((x1 - x0) * s), round((y1 - y0) * s))
    for p in OUT.glob(f"{id_}-*.webp"):
        p.unlink()
    g = []
    for k, f in enumerate(fr, 1):
        c = Image.new("RGB", (W, H), "white")
        c.paste(Image.fromarray(f[y0:y1, x0:x1].astype(np.uint8)).resize(size, Image.LANCZOS),
                ((W - size[0]) // 2, (H - size[1]) // 2))
        c.save(OUT / f"{id_}-{k}.webp", quality=82, method=6)
        g.append(np.asarray(c.convert("L").resize((200, 150)), np.float32))
    print(id_, len(fr), "장", size, "장면 사이 변화", " ".join(f"{np.abs(b - a).mean():.1f}" for a, b in zip(g, g[1:])))


def rdl() -> None:
    """앞쪽 발이 화면에서 미끄러지지 않게 발 기준으로 장면을 옮김."""
    fr = load("r", 24)
    pad = 40
    # 발은 돌면서 움직여 겹쳐 맞추면 틀림 -> 뒤꿈치 왼쪽 끝을 기준으로 함
    heel = [float(np.where((f[535:560, 40:].min(axis=2) < 130).any(axis=0))[0][0]) for f in fr]
    dx = [heel[-1] - h for h in heel]
    print("데드리프트 발 이동", dx)
    wide = [np.pad(f, ((0, 0), (pad, pad), (0, 0)), constant_values=255) for f in fr]
    save("dumbbell_rdl", [shift(f, np.full(f.shape[:2], d, np.float32)) for f, d in zip(wide, dx)])


def lunge() -> None:
    """머리 가운데가 늘 같은 자리에 오게 옮김(Chan: 몸이 앞으로 나오니 가운데로 정렬)."""
    fr, pad = load("l", 24), 80
    mid = []
    for f in fr:
        ink = f.min(axis=2) < 130
        top = int(np.where(ink.any(axis=1))[0][0])
        x = np.where(ink[top:top + 45].any(axis=0))[0]
        mid.append((x[0] + x[-1]) / 2)
    print("런지 머리 위치", mid)
    wide = [np.pad(f, ((0, 0), (pad, pad), (0, 0)), constant_values=255) for f in fr]
    save("walking_lunge", [shift(f, np.full(f.shape[:2], np.mean(mid) - m, np.float32)) for f, m in zip(wide, mid)])


def cable() -> None:
    """내리는 장면과 올리는 장면을 손잡이 높이순으로 합치고, 사람 몸만 같은 자리로 맞춤(기계는 원래 고정)."""
    fr = load("t", 21)
    out = []
    for f, ball in zip(fr, BALL, strict=True):
        top, leg = offset(fr[0], f, (0, 80, 130, 165), 12), offset(fr[0], f, (0, 395, 150, 560), 12)
        y, x = np.mgrid[0:f.shape[0], 0:f.shape[1]].astype(np.float32)
        d = np.interp(y, [165, 395], [top, leg]) * np.interp(x, [130, 165], [1, 0])
        out.append((ball, top, leg, shift(f, d)))
    print("케이블 (공 높이, 머리, 다리)", [(k, *o[:3]) for k, o in enumerate(out)])
    out.sort(key=lambda o: o[0])
    save("cable_triceps_pushdown", [o[3] for o in out])


NAMES = {"leg_press": "레그프레스 (기계)", "leg_curl": "레그컬 (기계)", "cable_triceps_pushdown": "케이블 삼두 (케이블 기계)",
         "dumbbell_rdl": "덤벨 루마니안 데드리프트 (덤벨)", "walking_lunge": "워킹 런지 (맨몸)"}


def page() -> None:
    """지금 앱 그림과 새 그림을 나란히 움직이는 비교 화면(wan5_compare.html)."""
    def imgs(folder: Path, id_: str) -> str:
        n = len([p for p in folder.glob(f"{id_}-*.webp") if p.stem[len(id_) + 1:].isdigit()])
        return "".join(f'<img alt="" src="data:image/webp;base64,{base64.b64encode((folder / f"{id_}-{k}.webp").read_bytes()).decode()}">'
                       for k in range(1, n + 1))

    body = ""
    for id_, name in NAMES.items():
        new = imgs(OUT, id_)
        right = f'<figure><div class="v">{new}</div><figcaption>Wan2.2 · {new.count("<img")}장</figcaption></figure>' if new else \
            '<figure><div class="v wait">아직 안 만듦<br>(오늘 무료 사용량 끝)</div><figcaption>Wan2.2</figcaption></figure>'
        old = imgs(ROOT / "img" / "anim", id_)
        body += f'<h2>{name}</h2><div class="row"><figure><div class="v">{old}</div><figcaption>지금 앱 · {old.count("<img")}장</figcaption></figure>{right}</div>'
    (ROOT / "python" / "wan5_compare.html").write_text(f"""<!DOCTYPE html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>동작 그림 비교</title><style>
body{{font-family:'Malgun Gothic',sans-serif;max-width:1000px;margin:0 auto;padding:16px;color:#223}}
h1{{font-size:22px}}h2{{font-size:17px;margin:26px 0 8px;border-left:6px solid #adcdea;padding-left:10px}}
.row{{display:grid;grid-template-columns:1fr 1fr;gap:10px}}figure{{margin:0;border:1px solid #adcdea;border-radius:10px;overflow:hidden}}
.v{{position:relative;aspect-ratio:4/3;background:#fff}}.v img{{position:absolute;inset:0;width:100%;height:100%;visibility:hidden}}.v img.on{{visibility:visible}}
.wait{{display:flex;align-items:center;justify-content:center;text-align:center;color:#678}}figcaption{{background:#cfe5f6;padding:6px;text-align:center;font-weight:700;font-size:14px}}
button{{position:sticky;top:8px;z-index:2;font-size:16px;padding:8px 18px;border:1px solid #adcdea;border-radius:8px;background:#cfe5f6}}
</style><h1>지금 앱 그림 ↔ Wan2.2 그림</h1><button id="b">멈춤</button>{body}<script>
const V=[...document.querySelectorAll('.v:not(.wait)')].map(v=>[...v.children]);let run=true,t=0,last=0;
/** 5.4초에 한 번 갔다 오게 모든 그림을 넘김 */
function draw(now){{if(run)t+=now-last;last=now;const p=t%5400/2700,q=p<1?p:2-p;
for(const f of V){{const k=Math.round(q*(f.length-1));f.forEach((e,i)=>e.classList.toggle('on',i===k))}}requestAnimationFrame(draw)}}
requestAnimationFrame(draw);b.onclick=()=>{{run=!run;b.textContent=run?'멈춤':'재생'}};
</script></html>""", encoding="utf-8")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rdl()
    lunge()
    cable()
    page()
