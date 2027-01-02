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

    def test_새_주소와_옛_주소에서_온_요청을_받는다(self):
        for origin in ("https://snack-radar-seoul.vercel.app", "https://heesungb.github.io"):
            code, _, head = ask(OK, origin)
            self.assertEqual((code, head["Access-Control-Allow-Origin"]), (200, origin))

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

    def test_후기는_쓴_기기의_이름으로만_적힌다(self):
        ops = [[1, "p0001~r", " 맛있다, 또 살래\n\n\n\n끝\u202e\x00 ", 0, 0], [2, "p0001~ate", "yes", 0, 0]]
        q = [marks.check({**OK, "dev": d, "ops": ops})[1]["ops"] for d in ("device-1", "device-2")]
        self.assertNotEqual(q[0][0]["id"], q[1][0]["id"])
        self.assertNotIn("device-1", q[0][0]["id"])
        self.assertNotIn(",", q[0][0]["m"])
        back = {q[0][0]["id"]: [q[0][0]["m"], 3], q[1][0]["id"]: [q[1][0]["m"], 4], "p0001~ate": ["yes", 5]}
        with mock.patch("marks.redis", return_value=json.dumps({"v": 5, "items": back})):
            got = marks.merge({**OK, "dev": "device-1"}, "")["items"]
        self.assertEqual(got["p0001~r"], ["맛있다, 또 살래\n\n끝", 3])
        self.assertEqual(got[q[1][0]["id"]][1], 4)
        self.assertEqual(got["p0001~ate"], ["yes", 5])

    def test_세_표시_가운데_하나를_받는다(self):
        for m in ("yes", "no", "ate", ""):
            self.assertEqual(ask({**OK, "ops": [[1, "p0001", m, 0, 0]]})[0], 200)

    def test_남의_후기나_이상한_이름은_받지_않는다(self):
        for pid, m in (("p0001~r~abcdefabcdef", "x"), ("p0001~x", "yes"), ("~r", "x"), ("p0001~ate", "no"), ("p0001~r", 3)):
            self.assertEqual(ask({**OK, "ops": [[1, pid, m, 0, 0]]})[:2], (400, None), pid)

    def test_긴_후기나_깨진_글자는_다듬어_받는다(self):
        import base64
        read = lambda x: base64.urlsafe_b64decode(marks.review(x)).decode()
        self.assertEqual(len(read("가" * 999)), marks.MAX_TEXT)
        self.assertEqual(read("좋다\ud83d"), "좋다")
        self.assertEqual(read("👨‍👩‍👧 <b>맛</b>"), "👨‍👩‍👧 <b>맛</b>")
        self.assertEqual(marks.review("  \n "), "")

    def test_빈_목록의_모양을_맞춘다(self):
        with mock.patch("marks.redis", return_value='{"v":1,"items":[]}'):
            self.assertEqual(marks.merge(OK, "")["items"], {})

    def test_저장_공간이_멈추거나_요청이_많으면_알려_준다(self):
        self.assertEqual(ask(OK, reply=OSError("끊김"))[0], 503)
        self.assertEqual(ask(OK, reply='{"busy":true}')[0], 429)


if __name__ == "__main__":
    unittest.main()
