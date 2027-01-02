import datetime as dt
import io
import json
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import insta  # noqa: E402

TODAY = dt.date(2026, 12, 24)


def post(caption, n=1, when="2026-12-23T05:00:00+0000"):
    return {"caption": caption, "permalink": f"https://www.instagram.com/p/{n}/", "timestamp": when}


def pick(account, caption):
    return {p["name"]: p for p in insta.pick(account, post(caption))}


class Pick(unittest.TestCase):
    def test_gs25_album(self):
        got = pick("gs25_official", "#EVENT\n12월 4주차 신상 앨범 📷\n📍크라운)빅콘레드벨벳56G\n📍해태)저당아이비77G\n📍가나)딸기우유샌드180ML\n"
                   "📍잠바주스)오렌지파인330ML\n📍황태콩나물국밥563G\n📍슈몬)김맛팝콘80G/스위트콘맛팝콘80G\n추첨을 통해 5,000원 상품권")
        self.assertEqual(set(got), {"빅콘 레드벨벳", "저당아이비", "딸기우유샌드", "김맛팝콘", "스위트콘맛팝콘"})
        self.assertEqual((got["빅콘 레드벨벳"]["maker"], got["빅콘 레드벨벳"]["stores"]), ("크라운", ["GS25"]))
        self.assertEqual(got["딸기우유샌드"]["category"], "아이스크림")

    def test_emart24_album(self):
        got = pick("emart24_official", "12월 3주차 이마트24 신상\n📍[삼립] 꿀고구마보름달\n📍요거딸기쫀득쿠키 / Only24\n📍더빅그릴드치즈버거 / Only24\n"
                   "📍[옐로우] 스파클링제로슈거레몬캔 / Only24")
        self.assertEqual(set(got), {"꿀고구마보름달", "요거딸기쫀득쿠키"})
        self.assertTrue(got["요거딸기쫀득쿠키"]["exclusive"])
        self.assertNotIn("exclusive", got["꿀고구마보름달"])

    def test_price_lines(self):
        got = pick("7elevenkorea", "생생감자칩시오콘부맛🏷️2,000원\n생생감자칩 시오콘부맛 과자에\n12,900원 →10,900원\n※쿠폰 이벤트는 15,000원 이상 구매 시")
        self.assertEqual(set(got), {"생생감자칩 시오콘부맛"})
        p = got["생생감자칩 시오콘부맛"]
        self.assertEqual((p["price"], p["maker"], p["date"], p["date_type"]), (2000, "해태", "2026-12-23", "소개"))

    def test_price_without_a_word_about_new_is_weak(self):
        self.assertTrue(pick("7elevenkorea", "오늘의 간식\n오하요 저지우유푸딩 4,200원")["오하요 저지우유푸딩"]["weak"])
        self.assertNotIn("weak", pick("7elevenkorea", "이번 주 신상\n오하요 저지우유푸딩 4,200원")["오하요 저지우유푸딩"])
        self.assertNotIn("weak", pick("emart24_official", "12월 3주차 이마트24 신상\n📍[삼립] 꿀고구마보름달")["꿀고구마보름달"])

    def test_weak_mark_is_lifted_once_a_post_says_new(self):
        plain, new = post("오하요 저지우유푸딩 4,200원", 1, "2027-01-02T05:00:00+0000"), post("신상\n오하요 저지우유푸딩 4,200원", 2, "2027-01-03T05:00:00+0000")
        box = {"next": 5001, "products": []}
        for posts, weak in (([plain], True), ([plain, new], False), ([plain], False)):
            insta.update(box, {"7elevenkorea": posts}, dt.date(2027, 1, 4))
            self.assertEqual((len(box["products"]), box["products"][0]["weak"]), (1, weak))

    def test_release_day_on_the_line(self):
        got = pick("cu_official", "💜오직 CU에서만💜\n라즈베리머랭롤  4,900원 (1/3 출시 예정)\n고추장삼겹살김밥 3,700원")
        p = got["라즈베리머랭롤"]
        self.assertEqual((len(got), p["date"], p["date_type"], p["exclusive"]), (1, "2027-01-03", "출시", True))

    def test_maker_posts(self):
        self.assertEqual(set(pick("haitai_co", "✨ #NEW #버터링 #딥레몬카라멜타르트\n한정판 출시!")), {"버터링 딥레몬카라멜타르트"})
        self.assertEqual(set(pick("crownsns", "#NEW 겨울 한정 신제품 레드하임 출시! ❤️\n#레드하임 #초코하임 #하임 #신상과자")), {"레드하임"})
        self.assertEqual(set(pick("orion_world", "#EVENT\n찍먹 꼬북칩 치미추리소스맛 출시!")), {"찍먹 꼬북칩 치미추리소스맛"})

    def test_maker_posts_without_a_name(self):
        for caption in ("에이스로 만드는 앙버터 레시피의 인기에 힘입어 출시", "#EVENT 오예스 먹고 선물 받자", "#리뉴얼 #오예스 #오예스딸기 출시",
                        "#NEW #로슈 파우치 출시"):
            self.assertEqual(pick("haitai_co", caption), {}, caption)

    def test_yumjji(self):
        got = pick("yumjji_", "#사브레황치즈크렘\n.\n🌱롯데마트\n🌱4,580원\n.\n롯데마트에서 구입한 해태 신상 스낵 사브레 황치즈&크렘!🧀")
        p = got["사브레 황치즈&크렘"]
        self.assertEqual((p["maker"], p["price"], p["stores"]), ("해태", 4580, ["마트·온라인"]))
        self.assertEqual(pick("yumjji_", "#동대문식칼국수\n🌱CU\n🌱1,800원\nCU에서 구입한 오뚜기 신상라면"), {})

    def test_golmok(self):
        got = pick("golmoks_daejang", "감자칩 등장\n새로나온 신상과자\n#생생감자칩시오콘부맛\n.\n세븐일레븐 단독으로 출시한\n#신상과자")
        self.assertEqual((got["생생감자칩 시오콘부맛"]["stores"], got["생생감자칩 시오콘부맛"]["exclusive"]), (["세븐일레븐"], True))
        self.assertEqual(set(pick("golmoks_daejang", "시리즈 등장\n새로나오는 신상과자\n#설향딸기신상\n.\n#몽쉘설향딸기 #신상과자 #카스타드설향딸기연유")),
                         {"몽쉘 설향딸기", "카스타드 설향딸기연유"})
        self.assertEqual(pick("golmoks_daejang", "와플 등장\n새로나온 신상간식\n#와플대학신메뉴"), {})

    def test_caption_can_be_missing(self):
        for account in insta.ACCOUNTS:
            self.assertEqual(insta.pick(account, {"permalink": "x", "timestamp": "2026-12-23T05:00:00+0000"}), [])


SHIO = "생생감자칩시오콘부맛🏷️2,000원"


class Update(unittest.TestCase):
    def box(self, posts, box=None):
        return insta.update(box or {"next": 5001, "products": []}, posts, TODAY)

    def test_same_product_from_two_accounts(self):
        box = self.box({"7elevenkorea": [post(SHIO)], "golmoks_daejang": [post("등장\n새로나온 신상과자\n#생생감자칩시오콘부맛", 2)]})
        self.assertEqual([(p["id"], len(p["sources"])) for p in box["products"]], [("p5001", 2)])
        self.assertNotIn("감자칩 등장", json.dumps(box, ensure_ascii=False))

    def test_running_twice_changes_nothing(self):
        posts = {"7elevenkorea": [post(SHIO)]}
        box = self.box(posts)
        before = json.dumps(box, sort_keys=True)
        self.assertEqual(json.dumps(self.box(posts, box), sort_keys=True), before)

    def test_flavors_with_the_same_price_stay_apart(self):
        box = self.box({"7elevenkorea": [post("길리안 헤이즐넛 초코케이크🏷️ 12,900원\n길리안 딥초코 케이크🏷️ 12,900원")]})
        self.assertEqual(len(box["products"]), 2)

    def test_deleted_post_is_removed_and_number_is_not_reused(self):
        old = post("다른 글", 9, "2026-12-01T00:00:00+0000")
        box = self.box({"7elevenkorea": [post(SHIO), old]})
        self.box({"7elevenkorea": [old]}, box)
        self.assertEqual((box["products"], box["next"]), ([], 5002))

    def test_unread_account_or_older_post_is_kept(self):
        box = self.box({"7elevenkorea": [post(SHIO, 1, "2026-12-10T00:00:00+0000")]})
        self.box({}, box)
        self.box({"7elevenkorea": [post("새 글", 3)]}, box)
        self.assertEqual(len(box["products"]), 1)

    def test_hidden_post_and_dropped_account(self):
        box = self.box({"7elevenkorea": [post(SHIO)]})
        box["hidden"] = ["https://www.instagram.com/p/1/"]
        self.assertEqual(self.box({"7elevenkorea": [post(SHIO)]}, box)["products"], [])
        box = self.box({"7elevenkorea": [post(SHIO)]})
        with mock.patch.dict(insta.ACCOUNTS):
            del insta.ACCOUNTS["7elevenkorea"]
            self.assertEqual(self.box({}, box)["products"], [])

    def test_old_posts_are_not_added(self):
        self.assertEqual(self.box({"7elevenkorea": [post(SHIO, 1, "2026-10-01T00:00:00+0000")]})["products"], [])


def product(name, **kw):
    return {"id": "p0001", "name": name, "stores": ["CU"], "category": "디저트", "feature": "빵", "date": "2026-12-20", "date_type": "소개",
            "first_seen": "2026-12-20", "sources": [{"name": "CU", "url": "u"}], **kw}


class Merge(unittest.TestCase):
    def items(self, caption, account="cu_official"):
        return insta.update({"next": 5001, "products": []}, {account: [post(caption)]}, TODAY)["products"]

    def test_same_product_becomes_one_without_touching_the_original(self):
        products = [product("라즈베리 머랭롤")]
        got = insta.merged(products, self.items("라즈베리머랭롤 4,900원", "7elevenkorea"))
        self.assertEqual([(p["id"], p["stores"], len(p["sources"])) for p in got], [("p0001", ["CU", "세븐일레븐"], 2)])
        self.assertEqual(products, [product("라즈베리 머랭롤")])

    def test_registered_name_with_the_same_price(self):
        got = insta.merged([product("탄지로의 회오리빵", price=2600)], self.items("귀멸의 칼날 탄지로 초코회오리빵 2,600원"))
        self.assertEqual(len(got), 1)

    def test_similar_one_is_marked(self):
        got = insta.merged([product("생초코파이 고구마", price=2900)], self.items("생초코파이 2,900원"))
        self.assertEqual([p.get("maybe_same") for p in got], [None, "생초코파이 고구마"])

    def test_marks_follow_the_first_number(self):
        items, later = self.items("라즈베리머랭롤 4,900원"), product("라즈베리 머랭롤", first_seen="2026-12-30")
        insta.keep_marks([later], items)
        self.assertEqual(later["shown_as"], "p5001")
        earlier = product("라즈베리 머랭롤")
        insta.keep_marks([earlier], items)
        self.assertNotIn("shown_as", earlier)


class Read(unittest.TestCase):
    def fail(self, code):
        err = urllib.error.HTTPError("https://x/?access_token=비밀", 400, "Bad", {}, io.BytesIO(json.dumps({"error": {"code": code, "message": "비밀"}}).encode()))
        with mock.patch("urllib.request.urlopen", side_effect=err):
            insta.read("cu_official", "1", "비밀")

    def test_expired_key(self):
        self.assertRaises(insta.Refused, self.fail, 190)

    def test_error_does_not_show_the_key(self):
        with self.assertRaises(RuntimeError) as e:
            self.fail(110)
        self.assertNotIn("비밀", str(e.exception))
        self.assertIsNone(e.exception.__cause__)

    def test_without_a_key_nothing_happens(self):
        with mock.patch.dict("os.environ", clear=True), mock.patch.object(insta, "save") as save:
            self.assertEqual(insta.main(), 0)
        save.assert_not_called()

    def test_refused_key_is_reported_and_list_is_kept(self):
        saved = {}
        with mock.patch.dict("os.environ", {"IG_TOKEN": "비밀", "IG_USER_ID": "1"}), mock.patch.object(insta, "load", return_value={}), \
                mock.patch.object(insta, "save", saved.__setitem__), mock.patch.object(insta, "read", side_effect=insta.Refused):
            self.assertEqual(insta.main(), 0)
        self.assertEqual(list(saved), ["status.json"])
        self.assertFalse(saved["status.json"]["인스타그램"]["ok"])


def seen(name, **kw):
    return {"id": "p5001", "name": name, "category": "과자", "stores": [], "aliases": [], "barcodes": [], "images": [],
            "date": "2026-12-23", "date_type": "소개", "first_seen": "2026-12-24", "feature": "소개한 과자",
            "sources": [{"name": "해태제과 인스타그램", "url": "https://www.instagram.com/p/1/", "posted": "2026-12-23"}], **kw}


def shelf(*titles, store="CU"):
    return {store: [{"store": store, "source": store, "key": f"{store}:{t}", "title": t, "url": f"https://{store}/{n}"}
                    for n, t in enumerate(titles)]}


class Shelved(unittest.TestCase):
    def test_same_name_is_noted_once(self):
        item = seen("오예스 메도빅")
        log = insta.shelved([item], shelf("해태)오예스메도빅딸기", "해태)오예스메도빅280g"))
        self.assertEqual(item["sold"], [{"store": "CU", "title": "해태)오예스메도빅280g", "url": "https://CU/1"}])
        self.assertEqual((len(log), item["stores"]), (1, []))
        self.assertEqual(insta.shelved([item], shelf("해태)오예스메도빅280g")), [])
        insta.shelved([item], shelf("해태)오예스메도빅280g", store="이마트24"))
        self.assertEqual([s["store"] for s in item["sold"]], ["CU", "이마트24"])

    def test_only_the_very_same_name(self):
        items = [seen("오예스 메도빅"), seen("빅콘"), seen("미니쉘 딸기, 아몬드"), seen("휘태커스 미니슬랩 2종")]
        got = insta.shelved(items, shelf("해태)오예스메도빅딸기", "해태)오예스", "크라운)빅콘", "크라운)미니쉘딸기", "휘태커스미니슬랩"))
        self.assertEqual((got, [i.get("sold") for i in items]), ([], [None] * 4))

    def test_no_list_changes_nothing(self):
        item = seen("오예스 메도빅")
        self.assertEqual((insta.shelved([item], {}), insta.shelved([item], {"CU": []}), "sold" in item), ([], [], False))

    def test_page_shows_the_store_and_its_own_name(self):
        item = seen("오예스 메도빅", sold=[{"store": "CU", "title": "해태)오예스메도빅280g", "url": "https://CU/1"}])
        before = json.dumps(item, ensure_ascii=False)
        got = insta.merged([], [item])[0]
        self.assertEqual((got["stores"], got["listed"], "sold" in got), (["CU"], {"CU": "해태)오예스메도빅280g"}, False))
        self.assertIn({"name": "CU", "url": "https://CU/1"}, got["sources"])
        self.assertEqual(json.dumps(item, ensure_ascii=False), before)

    def test_joined_product_keeps_its_own_listed_name(self):
        item = seen("오예스 메도빅", sold=[{"store": "CU", "title": "해태)오예스메도빅280g", "url": "https://CU/1"},
                                      {"store": "이마트24", "title": "오예스)메도빅", "url": "https://이마트24/1"}])
        mine = product("오예스 메도빅", listed={"CU": "해태)오예스메도빅"})
        got = insta.merged([mine], [item])
        self.assertEqual([(p["id"], p["stores"], p["listed"]) for p in got],
                         [("p0001", ["CU", "이마트24"], {"CU": "해태)오예스메도빅", "이마트24": "오예스)메도빅"})])


class Policy(unittest.TestCase):
    def test_gemini_programs_do_not_open_the_instagram_list(self):
        for name in ("judge.py", "match.py", "photos.py"):
            self.assertNotIn("insta", (ROOT / name).read_text("utf-8"), name)

    def test_privacy_page_lists_every_account(self):
        page = (ROOT / "docs" / "privacy.html").read_text("utf-8")
        for account in insta.ACCOUNTS:
            self.assertIn(account, page)


if __name__ == "__main__":
    unittest.main()
