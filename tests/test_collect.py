import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import collect  # noqa: E402


class Links(unittest.TestCase):
    """출처를 누르면 목록이 아니라 그 글이나 상품이 바로 열려야 한다."""

    def test_GS25_보도자료는_글마다_주소가_다르다(self):
        page = json.dumps({"list": [{"prrSeqno": 4422, "prrTitle": "딸기", "regDttm": "2026-12-14 09:00", "prrCntnt": "글"}]})
        with mock.patch("collect.get", return_value=page):
            self.assertEqual(collect.gs25({})[0]["url"],
                             "https://www.gsretail.com/news/press-releases/detail?prrSeqno=4422")

    def test_세븐일레븐은_상품마다_주소가_다르다(self):
        page = """<div class="pic_product"><img src="/upload/product/1.jpg"><span class="tit_product">말랑카우</span>
                  <dd class="price_list">3,000원</dd><a href="javascript: fncGoView('123326');">"""
        with mock.patch("collect.get", return_value=page):
            self.assertEqual(collect.seven({})[0]["url"], "https://www.7-eleven.co.kr/product/presentView.asp?pCd=123326")


if __name__ == "__main__":
    unittest.main()
