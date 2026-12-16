"""Everkinetic 그림(시작·끝 자세 2장)을 받아 겹쳐 맞춘 뒤 img/anim/<id>-1.webp, -2.webp 로 저장함.

앱은 두 장을 겹쳐 놓고 투명도를 바꿔 동작을 보여줌(안내 화면은 계속 반복, 세트 중엔 박자에 맞춤).
그림 출처: https://github.com/everkinetic/data (CC BY-SA 4.0)

사용: python make_anim.py
"""
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC, OUT = ROOT / "result" / "everkinetic", ROOT / "img" / "anim"
RAW = "https://raw.githubusercontent.com/everkinetic/data/master/src/"

# 앱 종목 id → Everkinetic 번호. 'ai' 는 시작·끝 그림이 images-ai 폴더에만 있는 것
MAP = {
    "chest_press_machine": "0066", "pec_deck_fly": "0047ai", "incline_chest_press_machine": "0084ai",
    "shoulder_press_machine": "0003ai", "seated_cable_row": "0025", "assisted_pullup_dip_machine": "0087",
    "cable_triceps_pushdown": "0205", "cable_machine_biceps_curl": "0253", "leg_press": "0127",
    "leg_extension": "0142", "leg_curl": "0119",
    "smith_machine_squat": "0124", "hip_abduction_machine": "0156", "hip_adduction_machine": "0157",
    "calf_raise_machine": "0282", "glute_kickback": "0112", "dumbbell_rdl": "0107",
    "back_extension": "0103", "glute_bridge": "0109", "pushup_plus": "0077",
    "dumbbell_lateral_raise": "0018",  # 12/16 레터럴 레이즈 머신 없음 → 덤벨
}
# images-ai 그림은 F/S 중 어느 쪽이 시작 자세인지 종목마다 다름(눈으로 확인)
AI_ORDER = {"0047": ("S", "F"), "0084": ("S", "F"), "0003": ("S", "F")}
# 몸이 통째로 움직이는 종목은 위쪽(철봉)만 보고 맞춤
TOP_ONLY = {"assisted_pullup_dip_machine"}


def fetch(ek: str) -> list[Path]:
    """시작·끝 그림 2장을 result/everkinetic 에 받아 둠(있으면 재사용)."""
    SRC.mkdir(parents=True, exist_ok=True)
    num = ek[:4]
    if ek.endswith("ai"):
        names = [(f"{num}-{s}.png", f"images-ai/{num}-{s}.ai.png") for s in AI_ORDER[num]]
    else:
        names = [(f"{num}-{s}.png", f"exercises/{num}/{num}-{s}.png") for s in ("relaxation", "tension")]
    out = []
    for local, remote in names:
        p = SRC / local
        if not p.exists():
            req = urllib.request.Request(RAW + remote, headers={"User-Agent": "gym-coach-img/1.0"})
            p.write_bytes(urllib.request.urlopen(req, timeout=30).read())
        out.append(p)
    return out


def ink(p: Path) -> np.ndarray:
    """흰 바탕 위 선 진하기(0=흰색, 1=검정) 배열."""
    im = Image.open(p).convert("RGBA")
    bg = Image.new("RGBA", im.size, "white")
    bg.alpha_composite(im)
    return 1 - np.asarray(bg.convert("L"), dtype=np.float32) / 255


def shift(a: np.ndarray, b: np.ndarray, k: int = 4) -> tuple[int, int, float]:
    """b 를 (dy, dx) 만큼 옮겼을 때 a 와 선이 가장 많이 겹치는 위치(기구·바닥처럼 안 움직이는 부분 기준).

    Returns:
        (dy, dx, 겹침 점수 0~1)
    """
    sa, sb = a[::k, ::k], b[::k, ::k]
    h, w = sa.shape[0] + sb.shape[0], sa.shape[1] + sb.shape[1]
    corr = np.fft.irfft2(np.fft.rfft2(sa, (h, w)) * np.conj(np.fft.rfft2(sb, (h, w))), (h, w))
    dy, dx = np.unravel_index(np.argmax(corr), corr.shape)
    score = float(corr[dy, dx] / np.sqrt((sa ** 2).sum() * (sb ** 2).sum()))
    dy = dy - h if dy > h // 2 else dy
    dx = dx - w if dx > w // 2 else dx
    return int(dy * k), int(dx * k), score


def scaled(b: np.ndarray, s: float) -> np.ndarray:
    """선 그림 배열을 s 배로 늘이거나 줄임."""
    im = Image.fromarray((b * 255).astype(np.uint8))
    return np.asarray(im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS), np.float32) / 255


def align(a: np.ndarray, b: np.ndarray, top: bool, search: bool) -> tuple[np.ndarray, int, int]:
    """b 를 a 에 맞춤. search 면 배율이 다른 원본(images-ai)이라 배율까지 찾음.

    Returns:
        (배율 맞춘 b, dy, dx)
    """
    best = None
    for s in np.linspace(0.8, 1.2, 21) if search else [1.0]:
        bs = scaled(b, s) if abs(s - 1) > 1e-6 else b
        if top:
            dy, dx, sc = shift(a[: a.shape[0] // 6], bs[: bs.shape[0] // 6])
        else:
            dy, dx, sc = shift(a, bs)
        if best is None or sc > best[0] + 0.01 * (abs(s - 1) < 1e-6):  # 비슷하면 원래 배율 유지
            best = (sc, bs, dy, dx, s)
    print(f"  배율 {best[4]:.2f} 점수 {best[0]:.2f}")
    return best[1], best[2], best[3]


def compose(a: np.ndarray, b: np.ndarray, top: bool = False, search: bool = False, w: int = 800, h: int = 600, pad: float = 0.06, fixed: bool = False) -> list[Image.Image]:
    """두 그림을 같은 좌표에 놓고 함께 잘라 w×h 흰 캔버스 가운데에 같은 배율로 맞춤. fixed 면 이미 같은 좌표라 맞추기 생략."""
    b, dy, dx = (b, 0, 0) if fixed else align(a, b, top, search)
    y0, x0 = min(0, dy), min(0, dx)
    H, W = max(a.shape[0], dy + b.shape[0]) - y0, max(a.shape[1], dx + b.shape[1]) - x0
    cv = np.zeros((2, H, W), np.float32)
    cv[0, -y0:-y0 + a.shape[0], -x0:-x0 + a.shape[1]] = a
    cv[1, dy - y0:dy - y0 + b.shape[0], dx - x0:dx - x0 + b.shape[1]] = b
    ys, xs = np.nonzero(cv.max(0) > 0.25)
    cv = cv[:, ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    s = min(w * (1 - 2 * pad) / cv.shape[2], h * (1 - 2 * pad) / cv.shape[1])
    out = []
    for f in cv:
        g = Image.fromarray((255 - f * 255).clip(0, 255).astype(np.uint8))
        g = g.resize((round(g.width * s), round(g.height * s)), Image.LANCZOS)
        c = Image.new("L", (w, h), 255)
        c.paste(g, ((w - g.width) // 2, (h - g.height) // 2))
        out.append(c)
    return out


def main() -> None:
    """MAP 의 모든 종목을 변환."""
    OUT.mkdir(parents=True, exist_ok=True)
    for app_id, ek in MAP.items():
        print(app_id)
        a, b = (ink(p) for p in fetch(ek))
        for n, im in enumerate(compose(a, b, app_id in TOP_ONLY, ek.endswith("ai")), 1):
            im.save(OUT / f"{app_id}-{n}.webp", quality=82, method=6)
    print(f"{len(MAP)}종목")


if __name__ == "__main__":
    main()
