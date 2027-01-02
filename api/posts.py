"""서울 서버에서 CU 나 세븐일레븐의 신상 목록을 읽어 돌려준다. all=1 이면 지금 파는 상품 목록을 돌려준다.

GitHub 서버에서는 두 사이트가 열리지 않아 이 부분만 Vercel 서울 서버가 맡는다.
이미 처리한 글은 함께 올라온 data/seen.json 을 보고 상세 페이지를 다시 열지 않는다. 갱신할 때마다 새로 올라온다.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from collect import cu, cu_all, emart24_all, seven, seven_all  # noqa: E402

SEEN = ROOT / "data" / "seen.json"
READ = {"/api/posts?store=cu": cu, "/api/posts?store=seven": seven,
        "/api/posts?store=cu&all=1": cu_all, "/api/posts?store=seven&all=1": seven_all,
        "/api/posts?store=emart24&all=1": emart24_all}


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = 404, {"error": "없는 주소"}
        if self.path in READ:  # 정해 둔 주소만 받아, 남이 두 사이트를 자꾸 읽게 만들지 못하게 한다
            try:
                code, body = 200, READ[self.path](json.loads(SEEN.read_text("utf-8")))
            except Exception as e:
                code, body = 502, {"error": f"{type(e).__name__}: {e}"[:150]}
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "public, s-maxage=1800" if code == 200 else "public, s-maxage=60")
        self.end_headers()
        self.wfile.write(raw)
