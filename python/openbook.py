"""오픈북 중간 칸: 위쪽 팔만 떼어 어깨를 중심으로 돌리고(1→2), 뒤로 넘어가며 짧아지게(3→5) 만듦. 바닥 팔·몸·매트는 안 건드림."""
import numpy as np, cv2, stabilize as S
from PIL import Image
SRC = S.KEY.parent / "openbook"  # 제미나이 원본 칸을 자리 맞춘 것(5번은 바닥 팔을 4번 칸 것으로 바꿈)
K = {k: np.asarray(Image.open(SRC / f"{k}.png").convert("RGB")).astype(np.float32) for k in (1, 2, 3, 5)}
k1, k2, k3, k5 = K[1], K[2], K[3], K[5]
# 1) 팔 조각(2번 칸)
poly = np.int32([[307, 234], [330, 262], [337, 262], [465, 110], [465, 60], [380, 60], [300, 200], [296, 228]])
P = np.zeros((600, 800), np.uint8); cv2.fillPoly(P, [poly], 1)
ink = ((k2.min(2) < 190) & (P > 0)).astype(np.uint8); cv2.line(ink, (306, 235), (333, 263), 1, 2)
ff = ink.copy(); m2 = np.zeros((602, 802), np.uint8); cv2.floodFill(ff, m2, (700, 100), 2)
sil = ((ff != 2) & (P > 0)).astype(np.float32); sil = cv2.morphologyEx(sil, cv2.MORPH_OPEN, np.ones((5, 5)))
# 2) 팔 없는 몸(2번 칸) + 1번 칸의 둥근 어깨
base = k2.copy()
E = np.zeros((600, 800), np.uint8); cv2.fillPoly(E, [np.int32([[250, 20], [480, 20], [480, 250], [385, 262], [334, 258], [334, 275], [318, 272], [300, 285], [250, 292]])], 1)
base[E > 0] = 255
sh = np.zeros((600, 800), np.float32); cv2.fillPoly(sh, [np.int32([[255, 240], [352, 240], [352, 266], [336, 272], [336, 300], [310, 303], [285, 303], [268, 292], [255, 296]])], 1)
sh = cv2.GaussianBlur(sh, (0, 0), .8)[..., None]
base = k1 * sh + base * (1 - sh)
base[256:267, 347:355] = 255  # 이어 붙인 자리에 남은 세로 점
pink = np.zeros((600, 800), np.float32); cv2.ellipse(pink, (311, 283), (24, 23), 0, 0, 360, 1, -1); pink = cv2.GaussianBlur(pink, (0, 0), 1)[..., None]
def arm(phi):
    M = cv2.getRotationMatrix2D((312, 272), -phi, 1)
    a = cv2.warpAffine(k2, M, (800, 600), flags=cv2.INTER_CUBIC, borderValue=(255,)*3).clip(0, 255)
    s = cv2.warpAffine(sil, M, (800, 600))[..., None]
    f = (base * (1 - s) + a * s)
    r = lambda x, y: (M @ np.float32([x, y, 1]))
    top, bot, st = r(308, 234), r(333, 263), np.float32([302, 254])
    # 어깨 위 선을 팔 윗선까지 이어 그림(안 이으면 팔이 어깨에서 떨어져 보임)
    c = np.float32([(st[0] + top[0]) / 2, min(st[1], top[1]) - (1 if phi > 70 else -3)])
    u = np.linspace(0, 1, 30)[:, None]; cur = (1-u)**2 * st + 2*u*(1-u) * c + u*u * top
    fill = np.zeros((600, 800), np.uint8); cv2.fillPoly(fill, [np.int32(np.vstack([cur, bot[None], [[318, 285]]]).round())], 1)
    f[fill > 0] = 255
    above = np.zeros((600, 800), np.uint8); cv2.fillPoly(above, [np.int32(np.vstack([cur, [[top[0], 200]], [[302, 200]]]).round())], 1)
    f[(above > 0) & (s[..., 0] < .5)] = 255
    f = k1 * pink + f * (1 - pink)
    f = np.ascontiguousarray(f.astype(np.float32)); cv2.polylines(f, [np.int32((cur * 16).round())], False, (30, 30, 30), 2, cv2.LINE_AA, 4)
    return f
rot = [arm(p) for p in (104, 96, 88, 80, 71, 62, 53, 44, 35, 26, 17, 8)]
# 3) 3번 → 5번: 팔이 뒤로 넘어가며 짧아짐
def shrink(s):
    f = k3.copy(); y0 = 262
    yy, xx = np.mgrid[0:600, 0:800].astype(np.float32)
    a = cv2.remap(k3, xx, np.where(yy < y0, y0 - (y0 - yy) / s, yy).astype(np.float32), cv2.INTER_CUBIC, borderValue=(255,)*3).clip(0, 255)
    f[0:y0, 268:350] = a[0:y0, 268:350]; return f
sk = [shrink(s) for s in (.92, .84, .76, .68, .6)]
seq = [k1] + rot + [k2, k3] + sk + [k5]
# 바닥 팔·매트 아래쪽은 3번 칸 그림 하나로 통일(1번 칸은 위쪽 손이 겹쳐 있어 그대로)
low = np.zeros((600, 800), np.float32); low[330:, :] = 1; low = cv2.GaussianBlur(low, (0, 0), 2)[..., None]
low5 = np.zeros((600, 800), np.float32); low5[378:, :] = 1; low5 = cv2.GaussianBlur(low5, (0, 0), 2)[..., None]
seq = [seq[0]] + [f if n <= 6 else k3 * (l := low5 if n == len(seq) - 1 else low) + f * (1 - l) for n, f in enumerate(seq[1:], 1)]
for n, f in enumerate(seq, 1):
    Image.fromarray(f.clip(0, 255).astype(np.uint8)).save(S.KEY / f"thoracic_rotation-{n}.webp", quality=90, method=6)
