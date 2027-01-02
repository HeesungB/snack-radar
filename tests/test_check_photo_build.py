import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import check_photo_build as check

STORE = "https://www.7-eleven.co.kr/upload/product/8801206/007341.1.jpg"
OTHER = "https://a.example/product/8801206007341.jpg"


def product(**kw):
    """products.json 의 상품. 세븐일레븐에서 새로 들어온 것."""
    return {"id": "p0180", "name": "산리오 자몽요거트 모나카", "category": "아이스크림", "stores": ["세븐일레븐"],
            "date": "2027-01-01", "date_type": "출시", "first_seen": "2027-01-01", "aliases": [], "barcodes": [], "images": [],
            "sources": [{"name": "세븐일레븐", "url": "https://www.7-eleven.co.kr/product/presentView.asp"}], **kw}


def seen_on_instagram(**kw):
    """insta.json 의 상품. 인스타그램에서 먼저 들어와 있던 것."""
    return {"id": "p5124", "name": "산리오자몽요거트모나카", "category": "아이스크림", "stores": ["GS25"],
            "date": "2026-12-24", "date_type": "소개", "first_seen": "2026-12-27", "aliases": [], "barcodes": [], "images": [],
            "sources": [{"name": "GS25 인스타그램", "url": "https://www.instagram.com/p/a/", "posted": "2026-12-24"}], **kw}


class Check(unittest.TestCase):
    def run_check(self, item, shown, insta=()):
        """item 은 products.json 의 상품 하나, shown 은 페이지에 나온 사진 주소, insta 는 인스타그램 쪽 상품들."""
        files = {"products.json": [item], "insta.json": {"products": list(insta)}}
        row = {"id": item.get("shown_as", item["id"]), "photo": shown}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "docs").mkdir()
            (Path(tmp) / "docs/index.html").write_text(
                f'<script id="data" type="application/json">{json.dumps([row])}</script>', "utf-8")
            with mock.patch.object(check, "ROOT", Path(tmp)), \
                    mock.patch.object(check, "load", lambda name, default: files.get(name, default)):
                check.main()

    def test_confirmed_photo_on_the_page_passes(self):
        self.run_check(product(photo=OTHER), OTHER)

    def test_product_waiting_for_an_answer_must_not_be_on_the_page(self):
        with self.assertRaises(SystemExit):
            self.run_check(product(photo=OTHER, fresh="wait"), OTHER)

    def test_confirmed_photo_missing_from_the_page_fails(self):
        with self.assertRaises(SystemExit):
            self.run_check(product(photo=OTHER), STORE, [seen_on_instagram(photo=STORE)])

    def test_unconfirmed_address_on_the_page_passes(self):
        self.run_check(product(browser_photo=STORE), STORE)

    def test_photo_of_the_same_product_seen_on_instagram_passes(self):
        """2027-01-01 에 이 경우를 틀린 것으로 보아 하루 다섯 번의 갱신이 모두 멈췄다.
        세븐일레븐 새 상품이 확인 못 한 주소만 갖고 있었고, 같은 상품으로 묶인 인스타그램 쪽 기록에 사진이 있었다."""
        self.run_check(product(shown_as="p5124", browser_photo=STORE), OTHER, [seen_on_instagram(photo=OTHER)])

    def test_same_product_without_shown_as_passes(self):
        """먼저 들어온 쪽이 products.json 이면 shown_as 가 없다. 그래도 묶인 기록의 사진이 쓰인다."""
        self.run_check(product(first_seen="2026-12-20", browser_photo=STORE), OTHER, [seen_on_instagram(photo=OTHER)])

    def test_photo_of_another_product_seen_on_instagram_fails(self):
        """PR 25번 리뷰에서 나온 경우. 인스타그램 쪽에 있는 사진이라고 아무 상품에나 나와도 되는 것은 아니다."""
        with self.assertRaises(SystemExit):
            self.run_check(product(shown_as="p5124", browser_photo=STORE), OTHER,
                           [seen_on_instagram(id="p9999", name="말차 붕어싸만코", photo=OTHER)])

    def test_unconfirmed_address_fails_when_the_same_product_has_a_photo(self):
        with self.assertRaises(SystemExit):
            self.run_check(product(browser_photo=STORE), STORE, [seen_on_instagram(photo=OTHER)])

    def test_unrelated_photo_for_an_unconfirmed_product_fails(self):
        with self.assertRaises(SystemExit):
            self.run_check(product(browser_photo=STORE), OTHER)

    def test_dropped_photo_set_again_fails(self):
        with self.assertRaises(SystemExit):
            self.run_check(product(photo=OTHER, bad_images=[OTHER]), OTHER)


if __name__ == "__main__":
    unittest.main()
