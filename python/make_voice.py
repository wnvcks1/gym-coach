"""앱이 말하는 문장을 조각(마침표·쉼표 단위)으로 나눠 Airy TTS(Helen) mp3 로 미리 만듦.

1) 만든 index.html 을 헤드리스 크롬으로 열어 모든 루틴·단계·세트의 실제 음성 문장을 모음
2) 숫자처럼 값이 바뀌는 조각(킬로·분·초)은 범위로 추가
3) 조각마다 voice/<해시>.mp3 생성(있으면 건너뜀), voice/map.json = {조각: 파일}
앱은 문장의 모든 조각이 map 에 있으면 녹음을 차례로 틀고, 하나라도 없으면 폰 기본 목소리로 읽음.

사용: python make_voice.py  (API 키는 python/airy_key.txt 한 줄. airy.so 콘솔 무료 플랜 5만 크레딧이면 충분)
"""
import hashlib
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "voice"
VOICE = "32bc00af5126111d"  # Airy Helen
_kf = Path(__file__).parent / "airy_key.txt"  # git 에 안 올림
KEY = os.environ.get("AIRY_API_KEY") or (_kf.read_text(encoding="utf-8").strip() if _kf.exists() else "")
_m = re.search(r"sk-[A-Za-z0-9_.-]+", KEY)  # 콘솔 예시 코드째 붙여넣어도 키만 뽑음
KEY = _m.group(0) if _m else KEY

COLLECT_JS = """() => {
  const said = new Set();
  Voice.say = (t) => { said.add(String(t)); };
  Voice.unlock = () => {}; window.isOn = () => true; window.goFullscreen = () => {}; window.keepAwake = () => {};
  for (const day of Object.keys(LIB.days)) {
    S.day = day; S.steps = buildPlan(day); S.active = true;
    Voice.say('오늘은 ' + dayLabel(day) + ' 하는 날입니다. 먼저 몸을 데우고 스트레칭부터 합니다.');
    S.steps.forEach((st, i) => {
      S.i = i;
      try { enterIntro(); } catch (e) {}
      Voice.say(st.name + ' 끝. 마지막 세트 느낌을 골라 주세요.');
      for (let s = 1; s <= (st.sets || 1) + 1; s++) {
        Voice.say(setLabel(st, s));
        if (st.rest) {
          Voice.say('좋아요. 휴식 ' + st.rest + '초. 다음은 ' + setLabel(st, s + 1) + '.');
          Voice.say('휴식 ' + st.rest + '초');
        }
      }
    });
  }
  return [...said];
}"""

FIXED = ["일", "이", "삼", "시작", "반대쪽", "30초 추가", "10초 남았어요", "좋아요", "호흡",
         "수고했어요", "오늘 운동 끝입니다", "소리 잘 들리나요", "하나", "둘", "셋",
         "이제 다섯 개 남았습니다"]


def segs(text: str) -> list[str]:
    """앱(Clips.segs)과 같은 규칙으로 조각냄.

    Args:
        text: 음성 문장

    Returns:
        공백 정리된 조각 목록
    """
    return [s.strip() for s in re.split(r"[.,!?]", text) if s.strip()]


def ko_count(n: int) -> str:
    """앱 koCount 와 같은 한국어 고유어 숫자."""
    ones = ["", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉"]
    tens = ["", "열", "스물", "서른", "마흔", "쉰"]
    t, o = divmod(n, 10)
    return "스물" if (t, o) == (2, 0) else tens[t] + ones[o]


def collect() -> set[str]:
    """앱에서 실제 문장을 모으고 숫자 조각을 더함."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto((ROOT / "index.html").as_uri())
        pg.wait_for_timeout(1500)
        texts = pg.evaluate(COLLECT_JS)
        b.close()
    if errs:
        raise SystemExit(f"앱 오류: {errs}")
    out = {s for t in texts for s in segs(t)}
    out |= set(FIXED)
    out |= {ko_count(n) for n in range(1, 60)}
    out |= {f"{n}킬로" for n in range(1, 151)}
    out |= {f"{n}회 {s}세트" for n in range(1, 31) for s in ("2", "3", "4", "양쪽 2")}  # 횟수를 화면에서 고칠 수 있음
    out |= {f"약 {n}분 걸립니다" for n in range(1, 31)}
    out |= {f"총 {n}분" for n in range(1, 181)}
    out |= {f"{n}분 남았습니다" for n in range(1, 61)}
    return out


def tts(text: str) -> bytes:
    """Airy API 로 한 조각을 mp3 로 받음."""
    body = json.dumps({"model": "airy-tts-v1", "input": text, "language": "ko", "voice": VOICE}).encode()
    req = urllib.request.Request("https://api.airy.so/v1/audio/speech", body, {
        "Authorization": "Bearer " + KEY, "Content-Type": "application/json",
        "User-Agent": "gym-coach-voice/1.0"})  # urllib 기본 이름은 Cloudflare 가 1010 으로 막음)
    data = urllib.request.urlopen(req, timeout=60).read()
    if len(data) < 500:
        raise ValueError(f"응답이 소리가 아님: {data[:200]!r}")
    return data


def louder(f: Path) -> None:
    """헬스장 소음 속에서 잘 들리게 3.5dB(약 30%) 키움. 원본 최대 -7dB 라 리미터로 찌그러짐만 막음."""
    tmp = f.with_suffix(".tmp.mp3")
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(f), "-af", "volume=3.5dB,alimiter=limit=0.95",
                    "-codec:a", "libmp3lame", "-q:a", "4", str(tmp)], check=True)
    tmp.replace(f)


def synth(items: dict[str, str]) -> None:
    """없는 파일만 생성. 실패하면 그 조각 이름을 모아 마지막에 멈춤."""
    fails = []
    for text, name in items.items():
        f = OUT / name
        if f.exists() and f.stat().st_size > 0:
            continue
        for k in range(3):
            try:
                f.write_bytes(tts(text))
                louder(f)
                break
            except Exception:  # 일시적 네트워크 오류·요청 한도는 잠깐 쉬고 재시도
                time.sleep(2 * (k + 1))
        else:
            fails.append(text)
    if fails:
        raise SystemExit(f"생성 실패 {len(fails)}개: {fails[:10]}")


def main() -> None:
    """조각 모으기 → 생성 → map.json 저장. 안 쓰는 옛 파일은 지움."""
    if not KEY:
        raise SystemExit("python/airy_key.txt 에 Airy API 키를 넣어 주세요")
    OUT.mkdir(exist_ok=True)
    pieces = sorted(collect())
    items = {t: hashlib.sha1((VOICE + t).encode("utf-8")).hexdigest()[:12] + ".mp3" for t in pieces}
    synth(items)
    keep = set(items.values()) | {"map.json"}
    for f in OUT.iterdir():
        if f.name not in keep:
            f.unlink()
    (OUT / "map.json").write_text(json.dumps(items, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"조각 {len(items)}개")


if __name__ == "__main__":
    main()
