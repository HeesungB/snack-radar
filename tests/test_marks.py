import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent / "api"))
import marks  # noqa: E402

CODE = "A" * 32
OK = {"code": CODE, "dev": "device-1", "g": "", "since": 0, "sent": 5, "ops": [[1, "p0001", "yes", 0, 10], [2, "", "", 0, 5]]}


def ask(body, origin="https://heesungb.github.io", reply='{"v":1}'):
    """서버에 보낸 것처럼 불러 보고 상태 번호와 저장 공간에 보낸 내용을 돌려준다."""
    raw = body if isinstance(body, bytes) else json.dumps(body).encode()
    h = marks.handler.__new__(marks.handler)
    h.headers = {"Origin": origin, "Content-Length": str(len(raw)), "X-Real-Ip": "203.0.113.7"}
    h.rfile, h.wfile, got = io.BytesIO(raw), io.BytesIO(), {}
    h.send_response = lambda c: got.update(code=c)
    h.send_header = lambda k, v: got.setdefault("head", {}).update({k: v})
    h.end_headers = lambda: None
    with mock.patch("marks.redis", side_effect=[reply] if isinstance(reply, str) else reply) as r, mock.patch("builtins.print"):
        h.do_POST()
    return got["code"], r.call_args and r.call_args[0], got["head"]


class Marks(unittest.TestCase):
    def test_맞는_요청은_받고_링크와_접속_주소는_그대로_적지_않는다(self):
        code, sent, head = ask(OK)
        self.assertEqual(code, 200)
        self.assertNotIn(CODE, json.dumps(sent))
        self.assertNotIn("203.0.113.7", json.dumps(sent))
        self.assertEqual(head["Access-Control-Allow-Origin"], "https://heesungb.github.io")

    def test_다른_곳에서_온_요청은_막는다(self):
        for origin in ("", "https://example.com", "https://heesungb.github.io.example.com"):
            code, sent, head = ask(OK, origin)
            self.assertEqual((code, sent), (403, None))
            self.assertNotIn("Access-Control-Allow-Origin", head)

    def test_모양이_다르면_저장_공간까지_가지_않는다(self):
        bad = [b"{", b"[]", {**OK, "code": "short"}, {**OK, "code": CODE + "\n"}, {**OK, "g": "x"}, {**OK, "since": -1}, {**OK, "since": True},
               {**OK, "ops": [[1, "p0001", "maybe", 0, 0]]}, {**OK, "ops": [[1, "<b>", "yes", 0, 0]]},
               {**OK, "ops": [[2, "p0001", "yes", 0, 0], [1, "p0002", "yes", 0, 0]]}, {**OK, "ops": [[1.5, "p0001", "yes", 0, 0]]},
               {**OK, "ops": [[i + 1, "p0001", "yes", 0, 0] for i in range(201)]}]
        for b in bad:
            code, sent, _ = ask(b)
            self.assertEqual((code, sent), (400, None), b)
        self.assertEqual(ask(b" " * 60_001)[:2], (413, None))

    def test_함께_쓰는_목록은_한_번에_지울_수_없다(self):
        self.assertEqual(ask({**OK, "code": marks.SHARED})[0], 400)
        self.assertEqual(ask({**OK, "code": marks.SHARED, "ops": OK["ops"][:1]})[0], 200)

    def test_화면과_서버가_같은_목록을_쓴다(self):
        page = (Path(__file__).parent.parent / "template.html").read_text("utf-8")
        self.assertIn(f"const LIST='{marks.SHARED}'", page)
        self.assertRegex(marks.SHARED, r"^[A-Za-z0-9_-]{32}$")

    def test_빈_목록의_모양을_맞춘다(self):
        with mock.patch("marks.redis", return_value='{"v":1,"items":[]}'):
            self.assertEqual(marks.merge(OK, "")["items"], {})

    def test_저장_공간이_멈추거나_요청이_많으면_알려_준다(self):
        self.assertEqual(ask(OK, reply=OSError("끊김"))[0], 503)
        self.assertEqual(ask(OK, reply='{"busy":true}')[0], 429)


if __name__ == "__main__":
    unittest.main()
