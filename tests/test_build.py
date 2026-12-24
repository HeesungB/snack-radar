import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build import stock_words


class StockWords(unittest.TestCase):
    def words(self, name, stores, *aliases):
        words = stock_words({"name": name, "stores": stores, "aliases": list(aliases)})
        return {s: words[s] for s in stores if s in words}

    def test_registered_name_first(self):
        self.assertEqual(self.words("미나미의 야채호빵", ["CU"], "405)미나미의야호빵"), {"CU": "미나미의야호빵"})
        self.assertEqual(self.words("꼬북칩", ["CU"], "꼬북칩 치미추리", "오리온)꼬북칩치미추리"), {"CU": "꼬북칩치미추리"})

    def test_parentheses_in_article_title_are_not_a_maker(self):
        self.assertEqual(self.words("피스타치오 머랭롤", ["CU"], "CU 피스타치오 머랭롤 (12월 단독 출시)"),
                         {"CU": "피스타치오 머랭롤"})

    def test_first_of_several_products(self):
        self.assertEqual(self.words("미니쉘 딸기, 아몬드", ["CU", "GS25"]), {"CU": "미니쉘", "GS25": "미니쉘"})
        self.assertEqual(self.words("유자요거트모찌롤, 찹쌀떡", ["CU"]), {"CU": "유자요거트모찌롤"})
        self.assertEqual(self.words("휘태커스 미니슬랩 2종", ["GS25"]), {"GS25": "휘태커스 미니슬랩"})

    def test_gs25_uses_plain_name(self):
        self.assertEqual(self.words("빅콘 레드벨벳", ["GS25", "CU"], "크라운)빅콘레드벨벳"),
                         {"GS25": "빅콘 레드벨벳", "CU": "빅콘레드벨벳"})

    def test_every_app_has_a_name(self):
        got = stock_words({"name": "빅콘 레드벨벳", "stores": [], "aliases": ["크라운)빅콘레드벨벳"]})
        self.assertEqual(got, {"CU": "빅콘레드벨벳", "세븐일레븐": "빅콘레드벨벳", "GS25": "빅콘 레드벨벳", "이마트24": "빅콘 레드벨벳"})

    def test_only_stores_with_a_link(self):
        self.assertEqual(self.words("과자", ["마트·온라인"]), {})
        self.assertEqual(self.words("딸기크림카스테라", ["이마트24"], "가나)딸기카스"), {"이마트24": "딸기크림카스테라"})


if __name__ == "__main__":
    unittest.main()
