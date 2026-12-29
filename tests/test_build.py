import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from build import stock_words


class StockWords(unittest.TestCase):
    def words(self, name, stores, *aliases, read=None, **more):
        """read 는 상품 목록을 읽은 편의점. 적지 않으면 파는 곳과 같다."""
        sources = [{"name": s, "url": "u"} for s in (stores if read is None else read)]
        words = stock_words({"name": name, "stores": stores, "aliases": list(aliases), "sources": sources, **more})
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

    def test_another_stores_name_is_not_used(self):
        """세븐일레븐이 줄여 등록한 이름으로는 CU 앱에서 찾아지지 않는다."""
        seven = stock_words({"name": "도라에몽 포켓젤리 사우어", "stores": ["세븐일레븐"], "aliases": ["SMT)도라에몽포켓젤리사우어50g"],
                             "sources": [{"name": "세븐일레븐", "url": "u"}]})
        self.assertEqual((seven["세븐일레븐"], seven["CU"]), ("도라에몽포켓젤리사우어50g", "도라에몽 포켓젤리 사우어"))

    def test_each_store_gets_its_own_name(self):
        both = ["CU", "세븐일레븐"]
        names = ("널담)도넛케이크45g(아몬드헤이", "널담)도넛케이크아몬드")
        self.assertEqual(self.words("도넛케이크 아몬드헤이", both, *names, listed={"CU": names[1], "세븐일레븐": names[0]}),
                         {"CU": "도넛케이크아몬드", "세븐일레븐": "도넛케이크45g(아몬드헤이"})
        # 어느 편의점의 이름인지 아직 모르면 원래 이름으로 찾는다
        self.assertEqual(self.words("도넛케이크 아몬드헤이", both, *names),
                         {"CU": "도넛케이크 아몬드헤이", "세븐일레븐": "도넛케이크 아몬드헤이"})
        self.assertEqual(self.words("도넛케이크 아몬드헤이", both, *names, listed={"CU": names[1]}),
                         {"CU": "도넛케이크아몬드", "세븐일레븐": "도넛케이크 아몬드헤이"})

    def test_every_app_has_a_name(self):
        got = stock_words({"name": "빅콘 레드벨벳", "stores": [], "aliases": ["크라운)빅콘레드벨벳"],
                           "sources": [{"name": "CU", "url": "u"}]})
        self.assertEqual(got, {"CU": "빅콘레드벨벳", "세븐일레븐": "빅콘 레드벨벳", "GS25": "빅콘 레드벨벳", "이마트24": "빅콘 레드벨벳"})

    def test_only_stores_with_a_link(self):
        self.assertEqual(self.words("과자", ["마트·온라인"]), {})
        self.assertEqual(self.words("딸기크림카스테라", ["이마트24"], "가나)딸기카스"), {"이마트24": "딸기크림카스테라"})


if __name__ == "__main__":
    unittest.main()
