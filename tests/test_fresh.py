import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fresh  # noqa: E402

SEEN = {"CU:28153": "2026-12-22", "CU:29121": "2026-12-31", "세븐일레븐:150955": "2027-01-02"}


def product(pid="p0200", name="구구콘", *sources, **kw):
    """세븐일레븐 신상품 목록에서 들어온 상품. sources 에 CU 번호를 적으면 CU 목록에도 있다."""
    links = [{"name": "세븐일레븐", "url": "https://www.7-eleven.co.kr/product/presentView.asp?pCd=150955"}]
    links += [{"name": "CU", "url": f"https://cu.bgfretail.com/product/view.do?category=product&gdIdx={n}"} for n in sources]
    return {"id": pid, "name": name, "category": "아이스크림", "stores": ["세븐일레븐"], "date": "2027-01-02", "date_type": "확인",
            "first_seen": "2027-01-02", "aliases": [], "barcodes": [], "images": [], "sources": links, **kw}


def insta(pid="p5200", name="가상달빛바", **kw):
    return {"id": pid, "name": name, "category": "과자", "stores": ["이마트24"], "date": "2027-01-01", "date_type": "소개",
            "first_seen": "2027-01-02", "aliases": [], "barcodes": [], "images": [],
            "sources": [{"name": "이마트24 인스타그램", "url": "https://www.instagram.com/p/a/", "posted": "2027-01-01"}], **kw}


class SortOut(unittest.TestCase):
    def mark(self, products, items=()):
        fresh.sort_out(products, list(items), SEEN)
        return [p.get("fresh") for p in [*products, *items]]

    def test_only_on_the_store_list_waits(self):
        self.assertEqual(self.mark([product()]), ["wait"])

    def test_proof_goes_up(self):
        press = product("p0201", "버터링 딥레몬")
        press["sources"].append({"name": "퍅미", "url": "https://example.com"})
        self.assertEqual(self.mark([product(date_type="출시"), press, product("p0202", "달구마 호빵", 28153)]), [None] * 3)

    def test_old_cu_number_is_left_out(self):
        p = product("p0200", "구구콘", 416)
        self.assertEqual(self.mark([p]), ["old"])
        self.assertIn("416번", p["fresh_why"])
        self.assertEqual(self.mark([product("p0200", "돼지바 빵", 27041)]), ["wait"])

    def test_gemini_opinion_alone_does_not_beat_proof(self):
        self.assertEqual(self.mark([product(old_hint="2000년부터 판 상품")]), ["old"])
        self.assertEqual(self.mark([product(old_hint="오래된 상품", date_type="출시")]), [None])

    def test_products_before_the_rule_stay(self):
        self.assertEqual(self.mark([product(first_seen="2026-12-31")], [insta(weak=True, first_seen="2026-12-31")]), [None, None])

    def test_later_proof_ends_the_wait(self):
        p = product(fresh="wait")
        p["sources"].append({"name": "퍅미", "url": "https://example.com"})
        self.assertEqual(self.mark([p]), [None])

    def test_owner_decision_stays(self):
        self.assertEqual(self.mark([product("p0200", "구구콘", 416, fresh="yes"), product("p0201", "팝콘", fresh="no", date_type="출시")]), ["yes", "no"])

    def test_instagram_post_that_says_new_is_proof(self):
        self.assertEqual(self.mark([product(name="가상달빛바")], [insta()]), [None, None])

    def test_instagram_post_with_only_a_price_is_not(self):
        self.assertEqual(self.mark([product(name="가상달빛바")], [insta(weak=True)]), ["wait", None])  # 한 카드라서 한 번만 묻는다
        self.assertEqual(self.mark([product()], [insta(weak=True)]), ["wait", "wait"])

    def test_decision_on_the_instagram_side_carries_over(self):
        self.assertEqual(self.mark([product(name="가상달빛바")], [insta(weak=True, fresh="no")]), ["no", "no"])


class Answers(unittest.TestCase):
    def read(self, text, waiting=None):
        got = fresh.answers(text, set(range(1, 10)), list(range(1, 10)) if waiting is None else waiting, {"p0200": 7})
        return "".join({"yes": "o", "no": "x"}.get(got.get(n), ".") for n in range(1, 10))

    def test_word_first(self):
        self.assertEqual(self.read("신상 1 3\n아님 2, 4"), "oxox.....")
        self.assertEqual(self.read("신상 1 3 아님 2 4"), "oxox.....")
        self.assertEqual(self.read("신상: 1,3 / 신상 아님: 2"), "oxo......")

    def test_number_first(self):
        self.assertEqual(self.read("1번, 3번은 신상이고 2번은 신상이 아니에요"), "oxo......")
        self.assertEqual(self.read("1 3은 신상, 나머지는 아님"), "oxoxxxxxx")
        self.assertEqual(self.read("2번 빼주세요"), ".x.......")

    def test_ranges_and_everything(self):
        self.assertEqual(self.read("신상 2-4"), ".ooo.....")
        self.assertEqual(self.read("전부 아님"), "xxxxxxxxx")
        self.assertEqual(self.read("나머지 신상", [5, 6]), "....oo...")
        self.assertEqual(self.read("3번 빼고 전부 신상"), "oo.oooooo")

    def test_product_id_and_numbers_in_names(self):
        self.assertEqual(self.read("p0200은 신상"), "......o..")
        self.assertEqual(self.read("랑그드샤 초코 8입은 신상"), ".........")

    def test_unclear_lines_are_not_read(self):
        for text in ("1번 신상인가요?", "> 신상 1", "1 2 3", "고마워요", "신상 15"):
            self.assertEqual(self.read(text), ".........", text)
        self.assertEqual(self.read("2번은 올리지 마세요"), ".x.......")


class Issue(unittest.TestCase):
    def setUp(self):
        self.products = [product("p0200", "구구콘", 416), product("p0201", "투게더 스트로베리"), product("p0202", "토마토마")]
        fresh.sort_out(self.products, [], SEEN)
        self.sent = []

    def report(self, every=()):
        def api(path, data=None, method=None):
            self.sent.append((method, path, data))
            return {"number": 30}
        return fresh.report(self.products, SEEN, list(every), api)

    def issue(self, state="open"):
        rows = {1: self.products[1], 2: self.products[2], 3: self.products[0]}
        return {"number": 30, "state": state, "body": fresh.page(rows, SEEN)}

    def reply(self, text, who="OWNER"):
        return fresh.decide(self.products, [{**self.issue(), "comments": [{"author_association": who, "body": text}]}])

    def test_new_issue_has_links_and_rules(self):
        self.report()
        (method, path, data), = self.sent
        self.assertEqual((method, path, data["title"]), ("POST", "/issues", "신상 확인: 2개를 봐 주세요"))
        for words in ("## 판단 기준", "## 답하는 방법", "presentView.asp?pCd=150955", "gdIdx=416", "| 1 | 투게더 스트로베리"):
            self.assertIn(words, data["body"])
        self.assertEqual(fresh.listed(data["body"]), {1: "p0201", 2: "p0202", 3: "p0200"})

    def test_same_product_is_told_once(self):
        self.report([self.issue()])
        self.assertEqual(self.sent, [])

    def test_owner_reply_is_applied_and_issue_closes(self):
        before = self.issue()
        self.reply("신상 1\n아님 2")
        self.assertEqual([p["fresh"] for p in self.products], ["old", "yes", "no"])
        self.report([before])
        (method, path, data), = self.sent
        self.assertEqual((method, path, data["state"]), ("PATCH", "/issues/30", "closed"))

    def test_left_out_product_can_come_back(self):
        self.reply("신상 3")
        self.assertEqual((self.products[0]["fresh"], "fresh_why" in self.products[0]), ("yes", False))

    def test_other_people_are_not_read(self):
        for who in ("NONE", "CONTRIBUTOR", "COLLABORATOR"):
            self.assertEqual(self.reply("전부 신상", who), [])

    def test_last_reply_wins(self):
        issue = {**self.issue(), "comments": [{"author_association": "OWNER", "body": t} for t in ("신상 1", "아님 1")]}
        for _ in range(2):
            fresh.decide(self.products, [issue])
            self.assertEqual(self.products[1]["fresh"], "no")
        self.assertEqual(fresh.decide(self.products, [issue]), [])

    def test_broken_list_in_the_issue(self):
        self.assertEqual(fresh.listed(fresh.MARK + " {깨짐} -->"), {})
        self.assertEqual(fresh.listed(None), {})


if __name__ == "__main__":
    unittest.main()
