import pathlib, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import photos as P

class Pick(unittest.TestCase):
    def setUp(self):
        d = pathlib.Path(tempfile.mkdtemp()); (d / "cache").mkdir(); (d / "img").mkdir(); self.d = d
        for k, v in (("CACHE", d / "cache"), ("IMG", d / "img")):
            m = mock.patch.object(P, k, v); m.start(); self.addCleanup(m.stop)
    def item(self, *images): return {"id": "p1", "name": "가", "stores": ["CU"], "images": list(images)}
    def test_주소가_열리면_저장하지_않는다(self):
        p = self.item("cache:a", "https://x/a.jpg"); (self.d / "cache/a").write_bytes(b"x")
        with mock.patch.object(P, "usable", return_value=True): P.pick(p)
        self.assertEqual((p["photo"], list((self.d / "img").iterdir())), ("https://x/a.jpg", []))
    def test_막힌_사진은_복사하지_않는다(self):
        p = self.item("https://x/a.jpg")
        with mock.patch.object(P, "usable", side_effect=OSError("403")), mock.patch("builtins.print"): P.pick(p)
        self.assertEqual((p.get("photo"), list((self.d / "img").iterdir())), (None, []))
    def test_주소가_없는_사진만_줄여서_저장한다(self):
        p = self.item("cache:a"); (self.d / "cache/a").write_bytes(b"x")
        with mock.patch.object(P, "shrink", return_value=b"webp"): P.pick(p)
        self.assertEqual((p["photo"], (self.d / "img/p1.webp").read_bytes()), ("img/p1.webp", b"webp"))

class Look(unittest.TestCase):
    def test_다시_쓰지_말라는_사진은_뺀다(self):
        page = ('<meta property="og:image" content="https://x/top.jpg"><img src="/a.jpg"><p>[가 제공. 재판매 및 DB 금지]</p>'
                + "<p>본문</p>" * 100 + '<img src="/b.jpg" alt="나">')
        self.assertEqual([u for u, _ in P.candidates(page, "https://x/1")], ["https://x/b.jpg"])
    def test_대표_사진을_먼저_뽑는다(self):
        page = '<img src="/b.jpg"><meta property="og:image" content="https://x/top.jpg">'
        self.assertEqual(P.candidates(page, "https://x/1")[0], ("https://x/top.jpg", "대표 사진"))
    def test_읽지_말라는_사이트는_건너뛴다(self):
        with mock.patch.object(P, "get", return_value="User-agent: *\nDisallow: /"): self.assertFalse(P.allowed("https://x/1"))
        with mock.patch.object(P, "get", return_value="User-agent: *\nDisallow: /admin"): self.assertTrue(P.allowed("https://x/1"))

if __name__ == "__main__":
    unittest.main()
