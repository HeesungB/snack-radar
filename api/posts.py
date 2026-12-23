"""서울 서버에서 CU 나 세븐일레븐의 신상 목록을 읽어 돌려준다.

GitHub 서버에서는 두 사이트가 열리지 않아 이 부분만 Vercel 서울 서버가 맡는다.
이미 처리한 글은 저장소의 data/seen.json 을 보고 상세 페이지를 다시 열지 않는다.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from collect import cu, get, seven  # noqa: E402

READ = {f"/api/posts?store={s}{r}": (fn, ref) for s, fn in (("cu", cu), ("seven", seven))
        for r, ref in (("", "main"), ("&ref=trial", "trial"))}


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = 404, {"error": "없는 주소"}
        if self.path in READ:  # 정해 둔 주소만 받아, 남이 두 사이트를 자꾸 읽게 만들지 못하게 한다
            fn, ref = READ[self.path]
            try:
                seen = json.loads(get(f"https://raw.githubusercontent.com/HeesungB/snack-radar/{ref}/data/seen.json"))
                code, body = 200, fn(seen)
            except Exception as e:
                code, body = 502, {"error": f"{type(e).__name__}: {e}"[:150]}
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "public, s-maxage=1800" if code == 200 else "public, s-maxage=60")
        self.end_headers()
        self.wfile.write(raw)
