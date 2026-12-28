"""헬스앱 백업의 PC 쪽: 폰 연결 승인, 백업을 PC 로 받기.

    python backup.py                서버의 백업을 python/backup/gym-날짜.json 으로 받음 (백업받기.bat)
    python backup.py --pair 123456  폰 화면의 연결 번호를 승인하고 첫 백업까지 받음 (폰연결.bat)
    python backup.py --unpair       연결된 폰을 전부 끊음 (폰을 잃어버렸을 때)
    python backup.py --init         이 PC 의 열쇠를 만들고 서버에 넣을 해시를 찍음 (처음 한 번)
"""
import argparse
import hashlib
import json
import re
import secrets
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEY = HERE / "backup_key.txt"  # git 에 안 올라감


def rpc(fn: str, body: dict | None = None, key: str | None = None):
    """서버 함수를 부름.

    Args:
        fn: 함수 이름
        body: 넘길 값
        key: 열쇠. 없으면 이 PC 의 열쇠

    Returns:
        서버가 준 값
    """
    js = (HERE / "extra.js").read_text(encoding="utf-8")
    url = re.search(r"url: '(https://[^']+/rpc/)'", js).group(1)
    pub = re.search(r"pub: '([^']+)'", js).group(1)
    req = urllib.request.Request(url + fn, json.dumps(body or {}).encode(), {
        "apikey": pub, "Content-Type": "application/json", "x-gym-key": KEY.read_text().strip() if key is None else key})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def save(rows: list[dict]) -> Path:
    """백업을 날짜 파일로 남김(같은 날은 덮어씀).

    Args:
        rows: gym_get 결과

    Returns:
        파일 경로
    """
    f = HERE / "backup" / f"gym-{date.today()}.json"
    f.parent.mkdir(exist_ok=True)
    f.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return f


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pair")
    ap.add_argument("--unpair", action="store_true")
    ap.add_argument("--init", action="store_true")
    a = ap.parse_args()
    if a.init:
        if KEY.exists():
            raise SystemExit("이미 이 PC 의 열쇠가 있음")
        k = secrets.token_hex(32)
        KEY.write_text(k)
        print("서버에 넣을 해시:", hashlib.sha256(k.encode()).hexdigest())
        return
    if a.unpair:
        print("폰 연결을 끊음" if rpc("gym_unpair") else "연결된 폰이 없음")
        return
    if a.pair:
        code = re.sub(r"\D", "", a.pair)
        if len(code) != 6 or not rpc("gym_approve", {"p_code": code}):
            raise SystemExit("번호가 맞지 않거나 10분이 지남. 폰에서 번호를 다시 받을 것")
        print("폰 연결됨. 폰이 첫 백업을 올리기를 기다리는 중(앱을 켜 두세요)")
        for _ in range(15):
            time.sleep(4)
            if rpc("gym_get"):
                time.sleep(6)
                break
    rows = rpc("gym_get")
    if not rows:
        raise SystemExit("서버에 아직 백업이 없음. 폰에서 앱을 열면 올라감")
    print(f"운동 기록 {sum(r['kind'] == 'log' for r in rows)}개, 저장한 곳: {save(rows)}")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as e:
        raise SystemExit(f"서버에 연결 못 함: {e}")
