"""Fish Audio 묶음 녹음(result/fish/bNN.mp3)을 문장 조각별 mp3 로 자름.

묶음 N 의 조각 수가 k 면, 가장 긴 무음 k-1 곳에서 자름. 잘린 조각은 faster-whisper 로 받아써서
원문과 비교해 틀린 게 있으면 그 묶음 전체를 실패 처리함(엉뚱한 소리가 붙는 것 방지).
결과: voice_fish/<해시>.mp3, voice_fish/map.json (조각 → 파일). 이미 통과한 묶음은 다시 안 함.

사용: python fish_split.py [묶음번호 ...]
"""
import difflib
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "result" / "fish"
OUT = ROOT / "voice_fish"
BATCHES = json.loads((Path(__file__).parent / "fish_batches.json").read_text(encoding="utf-8"))
# 재녹음 묶음: 번호(100부터) → 조각 목록. fish_extra.json 에 기록
_ex = Path(__file__).parent / "fish_extra.json"
EXTRA = {int(k): v for k, v in json.loads(_ex.read_text(encoding="utf-8")).items()} if _ex.exists() else {}


def silences(f: Path) -> list[tuple[float, float]]:
    """무음 구간 (시작, 끝) 목록."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-af", "silencedetect=noise=-35dB:d=0.06", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    st = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", r.stderr)]
    en = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", r.stderr)]
    return list(zip(st, en))


def duration(f: Path) -> float:
    """재생 시간(초)."""
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                       capture_output=True, text=True)
    return float(r.stdout.strip())


def norm(s: str) -> str:
    """비교용: 숫자를 빼지 않고 공백·문장부호만 제거."""
    return re.sub(r"[\s.,!?~]", "", s)


def snap(t: float, sil: list[tuple[float, float]]) -> float:
    """경계 t 를 0.3초 안의 무음 가운데로 옮김(말 중간을 자르지 않게)."""
    near = [(s + e) / 2 for s, e in sil if abs((s + e) / 2 - t) <= 0.3]
    return min(near, key=lambda x: abs(x - t)) if near else t


def split_batch(i: int, model) -> tuple[dict[str, str], list[str]]:
    """묶음 하나를 받아쓰기 단어 시각으로 조각과 맞춰 자름.

    Returns:
        ({조각: 파일명}, 못 맞춘 조각 목록) — 못 맞춘 건 다음 묶음에서 다시 녹음
    """
    items, f = BATCHES[i] if i < len(BATCHES) else EXTRA[i], SRC / f"b{i:02d}.mp3"
    words = [w for s in model.transcribe(str(f), language="ko", word_timestamps=True, beam_size=5)[0] for w in s.words]
    toks = [(norm(w.word).replace("kg", "킬로"), w.start, w.end) for w in words]
    sil = silences(f)
    out, miss, p = {}, [], 0
    for text in items:
        n = len(text.split())
        best = None
        for skip in range(0, 3):  # 받아쓰기가 단어를 하나 더 만든 경우까지 허용
            j = p + skip
            if j + n > len(toks):
                break
            got = "".join(t[0] for t in toks[j:j + n])
            r = difflib.SequenceMatcher(None, norm(text), got).ratio()
            if r >= 0.75 and (best is None or r > best[0]):
                best = (r, j)
        if best is None:
            miss.append(text)
            continue
        j = best[1]
        a0 = snap(toks[j][1], sil) if j else 0.0
        b0 = snap(toks[j + n - 1][2], sil)
        name = hashlib.sha1(text.encode("utf-8")).hexdigest()[:12] + ".mp3"
        # 받아쓰기 단어 시각은 짧은 말에서 0.1~0.3초 틀림 → 경계를 조금씩 옮겨 가며 다시 받아써서 맞는 걸 고름
        sh = [0, -0.15, 0.15, -0.3, 0.3]
        ok = False
        for da, db in sorted(((x, y) for x in sh for y in sh), key=lambda t: abs(t[0]) + abs(t[1])):
            a, b = max(0.0, a0 + da), b0 + db + 0.05
            if b - a < 0.25:
                continue
            subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(f), "-ss", f"{a:.3f}", "-to", f"{b:.3f}",
                            "-af", "afade=t=in:d=0.02,areverse,afade=t=in:d=0.04,areverse", "-b:a", "96k", str(OUT / name)], check=True)
            heard = norm("".join(s.text for s in model.transcribe(str(OUT / name), language="ko", beam_size=5)[0])).replace("kg", "킬로").replace("KG", "킬로")
            if difflib.SequenceMatcher(None, norm(text), heard).ratio() >= 0.85:
                ok = True
                break
        p = j + n
        if ok:
            out[text] = name
        else:
            (OUT / name).unlink(missing_ok=True)
            miss.append(text)
    return out, miss


def main() -> None:
    """지정 묶음(없으면 받아 둔 전부)을 처리하고 map.json 갱신."""
    from faster_whisper import WhisperModel

    OUT.mkdir(exist_ok=True)
    mp = OUT / "map.json"
    m = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}
    todo = [int(a) for a in sys.argv[1:]] or [int(p.stem[1:]) for p in sorted(SRC.glob("b*.mp3"))]
    model = WhisperModel("small", device="cpu", compute_type="int8")
    missf = Path(__file__).parent / "fish_missing.json"
    missing = set(json.loads(missf.read_text(encoding="utf-8"))) if missf.exists() else set()
    for i in todo:
        got, miss = split_batch(i, model)
        m.update(got)
        missing = (missing | set(miss)) - set(m)
        mp.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"b{i:02d}: 맞춤 {len(got)}, 못 맞춤 {miss}, 누적 {len(m)}")
    missf.write_text(json.dumps(sorted(missing), ensure_ascii=False), encoding="utf-8")
    print(f"남은 재녹음 {len(missing)}개")


if __name__ == "__main__":
    main()
