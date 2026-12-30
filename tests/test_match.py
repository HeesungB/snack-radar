import io
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import collect
from match import close, match, pairs, real, shelf


def product(**kw):
    return {"id": "p0001", "name": "말차 붕어싸만코", "stores": ["세븐일레븐"], "aliases": [], "barcodes": [],
            "sources": [{"name": "세븐일레븐", "url": "s"}], "date": "2026-12-01", "date_type": "출시", **kw}


def goods(title, store="CU", **kw):
    return {"key": f"{store}:{title}", "source": store, "store": store, "title": title, "url": "u", **kw}


def says(*same):
    return lambda parts, schema: {"answers": [{"no": n, "same": s} for n, s in enumerate(same)]}


def never(parts, schema):
    raise AssertionError("묻지 않아야 함")


class Match(unittest.TestCase):
    def test_barcode_adds_without_asking(self):
        p = product(barcodes=["8801111967891"], exclusive=True)
        match([p], {"CU": [goods("크라운)전혀다른이름", barcode="8801111967891", price=1700)]}, {}, never)
        self.assertEqual(p["stores"], ["CU", "세븐일레븐"])
        self.assertEqual(p["price"], 1700)
        self.assertFalse(p["exclusive"])
        self.assertIn({"name": "CU", "url": "u"}, p["sources"])

    def test_broken_barcode_is_ignored(self):
        self.assertTrue(real("8801111967891") and real("80001263"))
        self.assertFalse(real("8801111967892") or real("") or real(None) or real("123"))
        p = product(barcodes=["8801111967892"])
        match([p], {"CU": [goods("크라운)다른것", barcode="8801111967892")]}, {}, never)
        self.assertEqual(p["stores"], ["세븐일레븐"])

    def test_similar_name_follows_the_answer(self):
        yes, no, seen = product(), product(), {}
        shelf = {"CU": [goods("빙그레)말차붕어싸만코", barcode="8801111967891")]}
        match([yes], shelf, seen, says(True))
        self.assertEqual((yes["stores"], yes["barcodes"], seen), (["CU", "세븐일레븐"], ["8801111967891"], {}))
        match([no], shelf, seen, says(False))
        self.assertEqual(no["stores"], ["세븐일레븐"])
        match([no], shelf, seen, never)  # 아니라고 한 짝은 다시 묻지 않는다

    def test_yes_must_be_said_twice(self):
        p, seen, said = product(), {}, iter([True, False])
        match([p], {"CU": [goods("빙그레)말차붕어싸만코")]}, seen, lambda *a: says(next(said))(*a))
        self.assertEqual((p["stores"], len(seen)), (["세븐일레븐"], 1))

    def test_missing_or_failed_answer_is_asked_again(self):
        def broken(parts, schema):
            raise RuntimeError("붐빔")
        for ask in (says(), broken):
            p, seen = product(), {}
            match([p], {"CU": [goods("빙그레)말차붕어싸만코")]}, seen, ask)
            self.assertEqual((p["stores"], seen), (["세븐일레븐"], {}))

    def test_bundle_gets_only_the_store(self):
        p = product(name="미니쉘 딸기, 아몬드", stores=["GS25"])
        match([p], {"CU": [goods("크라운)미니쉘아몬드", barcode="8801111967891", price=1700)]}, {}, says(True))
        self.assertEqual((p["stores"], p["barcodes"], p["aliases"]), (["CU", "GS25"], [], []))
        self.assertNotIn("price", p)
        self.assertNotIn("listed", p)

    def test_each_stores_own_name_is_kept(self):
        """재고 보기가 그 편의점 앱에서 그 편의점이 등록한 이름으로 찾는다."""
        p = product(aliases=["빙그레)말차붕어싸만코150ml"], barcodes=["8801111967891"])
        match([p], {"세븐일레븐": [goods("빙그레)말차붕어싸만코150ml", "세븐일레븐")],
                    "CU": [goods("빙그레)말차붕어", barcode="8801111967891")]}, {}, never)
        self.assertEqual(p["listed"], {"세븐일레븐": "빙그레)말차붕어싸만코150ml", "CU": "빙그레)말차붕어"})
        q = product(aliases=["빙그레)말차붕어싸만코150ml"])  # 파는 곳으로 적히지 않은 편의점의 이름은 Gemini 가 같다고 해야 적는다
        match([q], {"CU": [goods("빙그레)말차붕어싸만코150ml")]}, {}, says(False))
        self.assertNotIn("listed", q)

    def test_known_store_is_not_asked_but_fills_barcode(self):
        p = product(aliases=["빙그레)말차붕어싸만코150ml"])
        match([p], {"세븐일레븐": [goods("빙그레)말차붕어싸만코150ml", "세븐일레븐", barcode="8801111967891")]}, {}, never)
        self.assertEqual((p["stores"], p["barcodes"]), (["세븐일레븐"], ["8801111967891"]))

    def test_list_is_read_once_more(self):
        calls = []

        def flaky(seen):
            calls.append(seen)
            if len(calls) == 1:
                raise TimeoutError("늦음")
            return [goods("빙그레)말차붕어")]
        with mock.patch("time.sleep") as rest, mock.patch("builtins.print"):
            self.assertEqual(len(shelf("CU", flaky)), 1)
        self.assertEqual((len(calls), rest.call_count), (2, 1))
        self.assertGreater(rest.call_args[0][0], 60)  # 서울 서버가 실패한 답을 1분 동안 그대로 돌려준다

    def test_real_reason_is_kept_when_it_fails_twice(self):
        def refused(seen):
            raise urllib.error.HTTPError("u", 502, "Bad Gateway", {}, io.BytesIO('{"error": "TimeoutError: 7쪽이 늦음"}'.encode()))
        with mock.patch("time.sleep"), mock.patch("builtins.print"), self.assertRaises(RuntimeError) as e:
            shelf("세븐일레븐", refused)
        self.assertIn("7쪽이 늦음", str(e.exception))
        self.assertIn("502", str(e.exception))

    def test_close(self):
        self.assertTrue(close("찰떡아이스쿠키앤크림", "찰떡아이스쿠앤크"))
        self.assertFalse(close("고구마", "고구마빵") or close("죠리퐁흑당밀크", "허쉬딥초코파운드"))

    def test_right_flavor_is_a_candidate(self):
        self.assertTrue(close("신당동짜장떡볶이×우리할매떡볶이", "신당동x우할매짜장맛"))

    def test_empty_shelf(self):
        self.assertEqual(pairs([product()], [], {}), ([], []))


class Pages(unittest.TestCase):
    def test_repeated_page_is_not_the_end(self):
        book = {1: "ab", 2: "ab", 3: "c", 4: "d", 5: "e"}
        got = collect.pages(lambda n: [{"key": k} for k in book.get(n, "")], 60)
        self.assertEqual([i["key"] for i in got], list("abcde"))

    def test_seven_reads_past_the_short_first_page(self):
        book = {1: 13, 2: 63}
        with mock.patch.object(collect, "seven_page", side_effect=lambda tab, n: [{"key": f"{tab}-{n}-{i}"} for i in range(book.get(n, 0))]):
            self.assertEqual(len(collect.seven({})), 76)

    def test_seven_barcode_from_photo_address(self):
        row = ('<div class="pic_product"><img src="/upload/product/8801155/731632.1.jpg"/></div>'
               '<span class="tit_product">덴마크)딸기우유300ml</span><dd class="price_list"><span>1,900</span></dd>'
               "<a href=\"javascript:fncGoView('012345');\">")
        with mock.patch.object(collect, "get", return_value=row):
            got = collect.seven_page(8)[0]
        self.assertEqual((got["barcode"], got["price"], got["title"]), ("8801155731632", 1900, "덴마크)딸기우유300ml"))


if __name__ == "__main__":
    unittest.main()
