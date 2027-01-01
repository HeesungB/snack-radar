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


class Check(unittest.TestCase):
    def run_check(self, product, shown, insta=()):
        """product 는 products.json 의 상품 하나, shown 은 페이지에 나온 사진 주소, insta 는 인스타그램 쪽 상품들."""
        files = {"products.json": [product], "insta.json": {"products": list(insta)}}
        row = {"id": product.get("shown_as", product["id"]), "photo": shown}
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "docs").mkdir()
            (Path(tmp) / "docs/index.html").write_text(
                f'<script id="data" type="application/json">{json.dumps([row])}</script>', "utf-8")
            with mock.patch.object(check, "ROOT", Path(tmp)), \
                    mock.patch.object(check, "load", lambda name, default: files.get(name, default)):
                check.main()

    def test_confirmed_photo_on_the_page_passes(self):
        self.run_check({"id": "p0001", "photo": OTHER}, OTHER)

    def test_confirmed_photo_missing_from_the_page_fails(self):
        with self.assertRaises(SystemExit):
            self.run_check({"id": "p0001", "photo": OTHER}, STORE, [{"id": "p5001", "photo": STORE}])

    def test_unconfirmed_address_on_the_page_passes(self):
        self.run_check({"id": "p0001", "browser_photo": STORE}, STORE)

    def test_photo_from_the_instagram_side_record_passes(self):
        """2027-01-01 에 이 경우를 틀린 것으로 보아 하루 다섯 번의 갱신이 모두 멈췄다.
        세븐일레븐 새 상품이 확인 못 한 주소만 갖고 있었고, 같은 상품으로 묶인 인스타그램 쪽 기록에 사진이 있었다."""
        self.run_check({"id": "p0180", "shown_as": "p5124", "browser_photo": STORE}, OTHER, [{"id": "p5124", "photo": OTHER}])

    def test_unrelated_photo_for_an_unconfirmed_product_fails(self):
        with self.assertRaises(SystemExit):
            self.run_check({"id": "p0001", "browser_photo": STORE}, OTHER)

    def test_dropped_photo_set_again_fails(self):
        with self.assertRaises(SystemExit):
            self.run_check({"id": "p0001", "photo": OTHER, "bad_images": [OTHER]}, OTHER)


if __name__ == "__main__":
    unittest.main()
