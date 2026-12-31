import io
import os
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import judge  # noqa: E402


def post(key, title, **kw):
    return {"key": key, "source": "퍅미", "title": title, "url": "https://example.com/" + key, **kw}


def add(key, name, **kw):
    return {"action": "add", "keys": [key], "name": name, "category": "과자", "feature": "바삭한 과자", **kw}


class Clean(unittest.TestCase):
    def test_원문에_없는_값은_지운다(self):
        box = {"a": post("a", "감자칩 출시", store="CU", body="2026-12-20 가격은 1,700원")}
        d = judge.clean(add("a", "감자칩", price=2000, date="2026-12-25", date_type="출시",
                            stores=["GS25"], exclusive=True), box)
        self.assertEqual(d["stores"], ["CU"])
        for k in ("price", "date", "date_type", "exclusive"):
            self.assertNotIn(k, d)

    def test_원문에_있는_값은_남긴다(self):
        box = {"a": post("a", "감자칩", store="CU", body="CU 단독으로 오는 24일 1,700원에 나온다. 12월 20일 발표")}
        d = judge.clean(add("a", "감자칩", price=1700, date="2026-12-24", date_type="출시",
                            stores=["CU"], exclusive=True), box)
        self.assertEqual((d["price"], d["date"], d["exclusive"]), (1700, "2026-12-24", True))

    def test_회사_표기를_맞춘다(self):
        d = judge.clean(add("a", "말랑카우", maker="롯데", feature="부드러운 캔디."), {"a": post("a", "말랑카우")})
        self.assertEqual((d["maker"], d["feature"]), ("롯데웰푸드", "부드러운 캔디"))

    def test_꾸밈_기호를_지운다(self):
        d = judge.clean(add("a", "감자칩", feature="달콤 · 바삭 — 겨울 한정"), {"a": post("a", "감자칩")})
        self.assertEqual(d["feature"], "달콤, 바삭, 겨울 한정")


class Judge(unittest.TestCase):
    def test_빠진_글은_다시_묻고_그래도_없으면_내일로_미룬다(self):
        asked, seen, products = [], {}, []

        def ask(parts, schema):
            asked.append(parts[0]["text"])
            return {"decisions": [add("a", "감자칩")]}
        log, left = judge.judge([post("a", "감자칩"), post("b", "초코볼")], products, seen, ask)
        self.assertEqual((log["add"], len(asked), list(seen)), (1, 2, ["a"]))
        self.assertIn("b", left[0])

    def test_비슷한_상품은_다시_물어_합친다(self):
        old = {"id": "p0001", "name": "초코 감자칩 대파맛", "stores": ["CU"], "sources": [], "date": "2026-12-01",
               "date_type": "확인", "first_seen": "2026-12-01"}
        answers = [[add("a", "초코 감자칩 대파")], [{"action": "merge", "keys": ["a"], "id": "p0001"}]]
        answers[0][0]["name"] = "신상 초코 감자칩 대파맛"
        seen, products = {}, [old]
        log, left = judge.judge([post("a", "초코 감자칩", store="GS25")], products, seen,
                                lambda *_: {"decisions": answers.pop(0)})
        self.assertEqual((len(products), log["merge"], left), (1, 1, []))
        self.assertEqual(products[0]["stores"], ["CU", "GS25"])

    def test_글_하나에_상품이_둘이면_둘_다_넣는다(self):
        products, seen = [], {}
        log, left = judge.judge([post("a", "빅콘과 키커바 레드벨벳 2종")], products, seen, lambda *_: {
            "decisions": [add("a", "빅콘 레드벨벳"), add("a", "키커바 초코")]})
        self.assertEqual(([p["name"] for p in products], left, list(seen)), (["빅콘 레드벨벳", "키커바 초코"], [], ["a"]))

    def test_둘_중_하나가_걸리면_다시_묻고_먼저_넣은_것은_늘지_않는다(self):
        products, seen, n = [], {}, []

        def ask(*_):
            n.append(1)
            return {"decisions": [add("a", "빅콘 레드벨벳"), add("a", "키커바 초코", category="과자" if len(n) > 1 else "음료")]}
        log, left = judge.judge([post("a", "2종")], products, seen, ask)
        self.assertEqual((len(products), len(n), left), (2, 2, []))

    def test_모르는_글을_지어내면_무시한다(self):
        products = []
        judge.judge([post("a", "감자칩")], products, {}, lambda *_: {"decisions": [add("없는글", "가짜")]})
        self.assertEqual(products, [])


class Photo(unittest.TestCase):
    def product(self, photo, *barcodes):
        return {"id": "p0001", "name": "트러플 프레첼", "maker": "라라스윗", "category": "과자", "photo": photo, "barcodes": list(barcodes)}

    def test_address_with_the_barcode_is_the_stores_own_photo(self):
        self.assertTrue(judge.own(self.product("https://a.example/product/8809599362191.jpg", "8809599362191")))
        self.assertTrue(judge.own(self.product("https://www.7-eleven.co.kr/upload/product/8801155/731632.1.jpg", "8801155731632")))
        self.assertFalse(judge.own(self.product("https://a.example/product/8809599362191.jpg", "8800361442158")))
        self.assertFalse(judge.own(self.product("https://8809599362191.example/storage/1795617038.webp", "8809599362191")))
        self.assertFalse(judge.own(self.product("https://a.example/product/8809599362191.jpg")))

    def test_short_name_is_explained_only_for_the_stores_own_photo(self):
        asked = []

        def ask(parts, schema):
            asked.append(parts[0]["text"])
            return {"same": True, "person": False, "reason": ""}
        with mock.patch.object(judge, "picture", return_value="사진"):
            judge.look_at(self.product("https://a.example/product/8809599362191.jpg", "8809599362191"), ask)
            judge.look_at(self.product("https://a.example/storage/1.webp", "8809599362191"), ask)
        self.assertIn("바코드로 올린 공식 사진", asked[0])
        self.assertNotIn("바코드로 올린 공식 사진", asked[1])

    def test_ad_photo_that_shows_the_product_is_kept(self):
        """2026-12-31 에 상품이 찍힌 홍보 사진 세 장이 광고라는 이유로 빠졌다."""
        asked = []

        def ask(parts, schema):
            asked.append(parts[0]["text"])
            return {"same": True, "person": False, "reason": ""}
        with mock.patch.object(judge, "picture", return_value="사진"):
            judge.look_at(self.product("https://a.example/storage/1.webp"), ask)
        self.assertIn("홍보 사진이어도", asked[0])
        self.assertIn("다른 상품과 함께 찍혀 있어도", asked[0])
        self.assertIn("회사 이름은 참고용", asked[0])
        self.assertIn("상품 없이 로고, 글자, 행사 안내뿐이면 same 은 false", asked[0])
        self.assertIn("실제 사람이 상품을 들거나 곁에 있으면 person 은 true", asked[0])
        self.assertNotIn("로고, 광고, 다른 상품이면", asked[0])


class Ask(unittest.TestCase):
    def test_붐비면_다른_모델로_넘어간다(self):
        used = []

        def busy(req, timeout):
            used.append(judge.json.loads(req.data)["model"])
            if len(used) < 3:
                raise urllib.error.HTTPError(judge.API, 503, "busy", {}, io.BytesIO(b"busy"))
            return io.BytesIO(b'{"status":"completed","steps":[{"type":"model_output","content":[{"type":"text","text":"{\\"a\\":1}"}]}]}')
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "dummy"}), mock.patch("time.sleep"), \
                mock.patch("urllib.request.urlopen", side_effect=busy):
            self.assertEqual(judge.ask([], {}), {"a": 1})
        self.assertEqual(used[2], "gemini-3.6-flash")

    def test_오류에_비밀_키가_나오지_않는다(self):
        err = urllib.error.HTTPError(judge.API, 400, "bad", {}, io.BytesIO(b'{"error":"bad"}'))
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "dummy-key-for-test"}), \
                mock.patch("urllib.request.urlopen", side_effect=err), self.assertRaises(RuntimeError) as c:
            judge.ask([], {})
        self.assertNotIn("dummy-key-for-test", str(c.exception))

    def test_판단_기준을_지시서에서_읽는다(self):
        self.assertIn("담는 것", judge.rules())
        self.assertNotIn("## 지킬 것", judge.rules())


if __name__ == "__main__":
    unittest.main()
