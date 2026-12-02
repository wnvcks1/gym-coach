"""헬스 코치 Artifact HTML 을 설치형 웹앱(PWA)용 index.html 로 바꿈.

claude.ai 전용 기능(db·assets)이 없어도 돌도록 사진 저장을 폰 안(localStorage)으로 돌리고,
매니페스트·서비스워커·아이콘을 연결함.

사용: python build.py <artifact.html>
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEAD_ADD = """<link rel="manifest" href="manifest.webmanifest">
<meta name="theme-color" content="#0d1116">
<meta name="mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<link rel="icon" href="icons/icon.svg" type="image/svg+xml">
<link rel="apple-touch-icon" href="icons/icon-192.png">
"""

# (찾을 문자열, 바꿀 문자열). 원본이 바뀌어 못 찾으면 바로 멈춤
PATCHES = [
    # 매니페스트 링크는 <head> 안에 있어야 안드로이드 크롬이 '설치'를 허용함 (Artifact 원본은 제목이 body 안)
    ("</head><body>", HEAD_ADD + "</head><body>"),
    # 사진: claude 서버 대신 폰 저장소. 'local:<id>' 는 localStorage 의 data URL
    ("""  if (assetId && /^[0-9a-f]{32}$/.test(assetId)) {""",
     """  if (assetId && assetId.startsWith('local:')) {
    const data = localStorage.getItem('gym.photo.' + assetId.slice(6));
    if (data) { const img = document.createElement('img'); img.alt = ''; img.src = data; box.appendChild(img); }
    else box.textContent = empty;
  } else if (assetId && /^[0-9a-f]{32}$/.test(assetId)) {"""),
    ("const k = Math.min(1, 1280 / Math.max(img.width, img.height));",
     "const k = Math.min(1, (Store.assets ? 1280 : 720) / Math.max(img.width, img.height));"),
    ("""  if (!Store.assets) { toast('사진 저장은 claude.ai 에서 로그인한 상태로 열었을 때만 됩니다'); return; }
  try {""",
     """  if (!Store.assets) {
    try {
      const blob = await shrink(f);
      const data = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(blob); });
      localStorage.setItem('gym.photo.' + editId, data);
      const m = Object.assign({}, machineOf(editId)); m.photo = 'local:' + editId;
      Store.profile.machines[editId] = m; await Store.save();
      fillPhoto($('edPhoto'), m.photo, '사진 없음'); toast('사진 저장됨');
    } catch (err) { log.warn('photo', err); toast('사진 저장 실패: 폰 저장 공간을 확인해 주세요'); }
    return;
  }
  try {"""),
    ("</script>\n\n</body></html>",
     """if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(() => {});
</script>

</body></html>"""),
]


def build(src: Path) -> str:
    """원본 HTML 에 패치를 적용함.

    Args:
        src: claude.ai Artifact 에서 받은 HTML 경로

    Returns:
        패치된 HTML
    """
    html = src.read_text(encoding="utf-8")
    for old, new in PATCHES:
        if html.count(old) != 1:
            raise SystemExit(f"패치 위치를 정확히 1곳에서 못 찾음: {old[:60]!r}")
        html = html.replace(old, new)
    return html


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("사용: python build.py <artifact.html>")
    (ROOT / "index.html").write_text(build(Path(sys.argv[1])), encoding="utf-8")
    print("index.html 생성")
