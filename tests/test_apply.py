import datetime as dt, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import apply as A
import collect as C

DAY = dt.date(2026, 12, 22)
def inbox(*rows): return {r["key"]: r for r in rows}
def row(key, title, source="퍅미", **k): return {"key": key, "title": title, "source": source, "url": "https://x/" + key, **k}
def add(key, name, **k):
    return {"action": "add", "keys": [key], "name": name, "category": "과자", "feature": "특징", "stores": ["CU"], **k}
def run(ds, box, products=None):
    products, seen = products if products is not None else [], {}
    e, log = A.apply(ds, box, products, seen, DAY)
    return e, log, products, seen

class Dedupe(unittest.TestCase):
    def test_표기만_다르면_합친다(self):
        box = inbox(row("a", "크라운)빅콘레드벨벳", "CU"), row("b", "빅콘 레드벨벳맛"))
        e, log, ps, _ = run([add("a", "크라운)빅콘레드벨벳"), add("b", "빅콘 레드벨벳맛", stores=["GS25"])], box)
        self.assertEqual((e, len(ps), ps[0]["stores"], len(ps[0]["sources"])), ([], 1, ["CU", "GS25"], 2))
    def test_용량만_다르면_합친다(self):
        self.assertEqual(A.norm("롯데)말랑카우딸기79g"), A.norm("말랑카우 딸기맛"))
    def test_맛이_다르면_멈추고_묻는다(self):
        box = inbox(row("a", "생초코파이"), row("b", "생초코파이 고구마"))
        e, _, ps, seen = run([add("a", "생초코파이"), add("b", "생초코파이 고구마")], box)
        self.assertEqual((len(e), len(ps), "b" in seen), (1, 1, False))
    def test_다르다고_적으면_따로_둔다(self):
        box = inbox(row("a", "생초코파이"), row("b", "생초코파이 고구마"))
        e, _, ps, _ = run([add("a", "생초코파이"), add("b", "생초코파이 고구마", different_from=["p0001"])], box)
        self.assertEqual((e, len(ps)), ([], 2))
    def test_회사가_다르면_이름이_같아도_따로(self):
        box = inbox(row("a", "딸기샌드"), row("b", "딸기샌드"))
        _, _, ps, _ = run([add("a", "딸기샌드", maker="삼립"), add("b", "딸기샌드", maker="롯데")], box)
        self.assertEqual(len(ps), 2)
    def test_바코드가_같으면_합친다(self):
        box = inbox(row("a", "가나다", barcode="880"), row("b", "전혀다른이름", barcode="880"))
        _, _, ps, _ = run([add("a", "가나다"), add("b", "전혀다른이름")], box)
        self.assertEqual(len(ps), 1)
    def test_출시일이_확인일을_이긴다(self):
        box = inbox(row("a", "가나다라"), row("b", "가나다라"))
        _, _, ps, _ = run([add("a", "가나다라"), add("b", "가나다라", date="2026-12-24", date_type="출시")], box)
        self.assertEqual((ps[0]["date"], ps[0]["date_type"]), ("2026-12-24", "출시"))
    def test_같은_판단을_두번_돌려도_늘지_않는다(self):
        box = inbox(row("a", "가나다라")); ps = []
        run([add("a", "가나다라")], box, ps); run([add("a", "가나다라")], box, ps)
        self.assertEqual((len(ps), len(ps[0]["sources"])), (1, 1))

    def test_뺀_사진은_다시_붙지_않는다(self):
        old = {"name": "가", "stores": [], "sources": [], "images": [], "bad_images": ["u1"], "date_type": "확인", "date": "2026-12-22"}
        A.absorb(old, {"name": "가", "sources": [], "images": ["u1", "u2"]})
        self.assertEqual(old["images"], ["u2"])

class Safety(unittest.TestCase):
    def test_근거없는_상품은_거절(self):
        e, _, ps, _ = run([add("없는글", "지어낸 과자")], {})
        self.assertEqual((len(e), ps), (1, []))
    def test_잘못된_날짜는_거절(self):
        e, _, ps, _ = run([add("a", "가나다라", date="2026-13-40", date_type="출시")], inbox(row("a", "가나다라")))
        self.assertEqual((len(e), ps), (1, []))
    def test_연말연초_날짜(self):
        old = C.TODAY; C.TODAY = dt.date(2026, 12, 30)
        try: self.assertEqual(C.month_day("1/3 출시"), "2027-01-03")
        finally: C.TODAY = old

if __name__ == "__main__":
    unittest.main()
