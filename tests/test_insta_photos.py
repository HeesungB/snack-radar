import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import insta  # noqa: E402
import insta_photos as ip  # noqa: E402

URL = "https://www.instagram.com/p/{}/"


def item(name, *links, **kw):
    return {"id": "p5001", "name": name, "aliases": [], "stores": [], "sources": [{"name": "이마트24 인스타그램", "url": URL.format(n)} for n in links], **kw}


def album(*urls):
    return {"media_type": "CAROUSEL_ALBUM", "media_url": urls[0], "children": {"data": [{"media_type": "IMAGE", "media_url": u} for u in urls]}}


def fill(items, posts, text=None, how="store", has=lambda p: False, older=lambda links: {}):
    posts = {URL.format(k): v for k, v in posts.items()}
    seen = lambda u: (text or {}).get(u, "")
    return ip.fill(items, posts, {s["url"]: how for p in items for s in p["sources"]}, has, older, seen)


class Slides(unittest.TestCase):
    def test_video_uses_its_cover(self):
        self.assertEqual(ip.slides({"media_type": "VIDEO", "media_url": "v.mp4", "thumbnail_url": "c.jpg"}), ["c.jpg"])
        self.assertEqual(ip.slides({"media_type": "VIDEO", "media_url": "v.mp4"}), [None])
        self.assertEqual(ip.slides(album("a", "b")), ["a", "b"])

    def test_expired(self):
        self.assertTrue(ip.expired("https://x/a.jpg?oe=64", 101))
        self.assertFalse(ip.expired("https://x/a.jpg?oe=64", 99))
        self.assertFalse(ip.expired("https://msave.emart24.co.kr/a.jpg"))


class Fill(unittest.TestCase):
    def test_each_product_gets_its_own_slide(self):
        items = [item("벨지안가나슈초코모찌", 1), item("쫀득고구마초코볼", 1), item("황치즈호빵", 1)]
        text = {"a": "12월4주차신상", "b": "벨지안가나슈초코모씨", "c": "쫀득고구마초코볼35g"}
        self.assertEqual(fill(items, {1: album("a", "b", "c")}, text), 2)
        self.assertEqual([p.get("photo") for p in items], ["b", "c", None])

    def test_store_album_cover_is_not_used_for_a_single_product(self):
        items = [item("황치즈호빵", 1)]
        fill(items, {1: album("a", "b")})
        self.assertNotIn("photo", items[0])

    def test_post_about_one_product_uses_the_first_slide(self):
        items = [item("황치즈호빵", 1)]
        fill(items, {1: album("a", "b")}, how="yumjji")
        self.assertEqual((items[0]["photo"], items[0]["shot"]), ("a", {"url": URL.format(1), "n": 0}))

    def test_front_is_chosen_over_the_label_on_the_back(self):
        items = [item("빅파이 거제유자", 1)]
        fill(items, {1: album("a", "b")}, {"a": "거제유자빅지이", "b": "제품명빅파이거제유자내용량324g"}, how="yumjji")
        self.assertEqual(items[0]["photo"], "a")

    def test_ai_made_picture_is_the_last_choice(self):
        items = [item("찰떡파이", 1)]
        text = {"a": "ai로만들어진이미지입니다찰떡파이", "b": "찰떡파이"}
        fill(items, {1: album("a", "b")}, text)
        self.assertEqual(items[0]["photo"], "b")

    def test_address_is_renewed_and_removed(self):
        shot = {"url": URL.format(1), "n": 1}
        p = item("찰떡파이", 1, shot=shot, photo="https://x/old?oe=64")
        fill([p], {1: album("a", "new")})
        self.assertEqual(p["photo"], "new")
        fill([p], {}, older=lambda links: {u: album("a", "older") for u in links})
        self.assertEqual(p["photo"], "older")
        fill([p], {})
        self.assertEqual(p["photo"], "older")  # 읽지 못했을 뿐이면 끊기기 전까지 둔다
        p["photo"] = "https://x/old?oe=64"
        fill([p], {})
        self.assertNotIn("photo", p)
        p |= {"photo": "a", "sources": []}
        fill([p], {})
        self.assertFalse({"photo", "shot"} & set(p))

    def test_photo_found_elsewhere_is_kept(self):
        a, b = item("찰떡파이", 1, photo="https://maker/a.jpg"), item("몽쉘", 2)
        fill([a, b], {1: album("x"), 2: album("y")}, has=lambda p: p is b)
        self.assertEqual((a["photo"], "shot" in a, "photo" in b), ("https://maker/a.jpg", False, False))

    def test_unreadable_picture_does_not_stop_the_rest(self):
        items = [item("몽쉘", 1), item("찰떡파이", 2)]
        def read(u):
            if u == "a":
                raise OSError
            return "찰떡파이"
        with mock.patch("builtins.print"):
            ip.fill(items, {URL.format(1): album("a", "a"), URL.format(2): album("b", "c")},
                    {URL.format(1): "store", URL.format(2): "store"}, lambda p: False, read=read)
        self.assertEqual([p.get("photo") for p in items], [None, "b"])


class Merged(unittest.TestCase):
    def test_credit_and_filling_an_empty_photo(self):
        i = item("찰떡파이 설향딸기", 1, photo="u", shot={"url": URL.format(1), "n": 0}, category="과자", first_seen="2026-12-24")
        old = {"id": "p0001", "name": "찰떡파이 설향딸기", "aliases": [], "stores": [], "category": "과자", "date": "2026-12-24",
               "date_type": "소개", "sources": []}
        i |= {"date": "2026-12-24", "date_type": "소개"}
        got, = insta.merged([old], [i])
        self.assertEqual((got["photo"], got["photo_by"]), ("u", "이마트24 인스타그램"))
        got, = insta.merged([{**old, "photo": "공식"}], [i])
        self.assertEqual((got["photo"], "photo_by" in got), ("공식", False))
        self.assertNotIn("photo", old)

    def test_older_posts_are_looked_up_page_by_page(self):
        pages = [([{"permalink": "a"}], "x"), ([{"permalink": "b"}], "y"), ([{"permalink": "c"}], None)]
        with mock.patch.object(insta, "page", side_effect=pages) as page:
            self.assertEqual(set(insta.older({"b"}, {"cu_official": {"b"}, "haitai_co": set()}, "1", "k")), {"b"})
        self.assertEqual(page.call_count, 2)


if __name__ == "__main__":
    unittest.main()
