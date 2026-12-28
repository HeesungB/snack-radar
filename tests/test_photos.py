import pathlib, sys, tempfile, unittest
from unittest import mock
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
import photos as P
import store_photos as S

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

    def test_이미지로_표시된_오류_페이지는_저장하지_않는다(self):
        p = self.item("https://x/a.jpg")
        with mock.patch.object(P.urllib.request, "urlopen") as open_url, \
                mock.patch.object(P, "store_photo", return_value=None), mock.patch("builtins.print"):
            response = open_url.return_value.__enter__.return_value
            response.headers = {"Content-Type": "image/jpeg"}
            response.read.return_value = b"<html>error</html>" * 400
            P.pick(p)
        self.assertNotIn("photo", p)
        self.assertFalse((self.d / "cache/p1.jpg").exists())

    @mock.patch.object(P, "store_photo", return_value=None)
    def test_주소가_없는_사진만_줄여서_저장한다(self, search):
        p = self.item("cache:a"); (self.d / "cache/a").write_bytes(b"x")
        with mock.patch.object(P, "shrink", return_value=b"webp"): P.pick(p)
        self.assertEqual((p["photo"], (self.d / "img/p1.webp").read_bytes()), ("img/p1.webp", b"webp"))

class StorePhotos(unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict("os.environ", SEOUL_API="", SEVEN_IMAGE_BASE="")
        env.start()
        self.addCleanup(env.stop)
        self.product = {"id": "p1", "name": "로아커 카카오 45g", "stores": ["세븐일레븐"],
                        "aliases": ["삼경)로아커카카오45g"], "images": []}
        self.hit = {"itemCd": "0000080001263", "itemOnm": "삼경)로아커카카오45g"}
        self.url = "https://www.7-eleven.co.kr/upload/product/80001/263.1.jpg"

    def test_상품코드와_사진_주소(self):
        result = {"data": {"SearchQueryResult": {"Collection": [
            {"Documentset": {"Document": [{"field": self.hit}]}}]}}}
        detail = dict(self.hit, productImageFileNm="104686.jpg")
        with mock.patch.object(S, "request", side_effect=[result, detail]) as request, \
                mock.patch.dict("os.environ", SEVEN_IMAGE_BASE=""):
            self.assertEqual(list(S.seven(self.product)), [
                "https://static.7-elevenapp.co.kr/products/images/104686.jpg?w=400&h=400", self.url])
        self.assertEqual(request.call_args_list[0].args[1]["query"], "로아커카카오45g")
        self.assertTrue(request.call_args.args[0].endswith("itemCd=0000080001263"))

    def test_다른_용량과_맛_및_중복_상품은_건너뜀(self):
        for name in ("삼경)로아커카카오90g", "삼경)로아커딸기45g", "다른회사)로아커카카오45g"):
            self.assertIsNone(S.match(self.product, [dict(self.hit, itemOnm=name)], "itemCd", "itemOnm"))
        rows = [self.hit, dict(self.hit, itemCd="123")]
        self.assertIsNone(S.match(self.product, rows, "itemCd", "itemOnm"))

    def test_바코드가_있으면_상품_정보를_직접_확인(self):
        self.product["barcodes"] = [self.hit["itemCd"]]
        with mock.patch.object(S, "request", return_value=dict(self.hit, productImageFileNm="104686.jpg")) as request:
            self.assertIn(self.url, list(S.seven(self.product)))
        request.assert_called_once_with(S.SEVEN + "open/product/search/stock?itemCd=0000080001263")

    def test_공식_목록에서_이름과_코드를_대조한다(self):
        row = {"title": self.hit["itemOnm"], "key": "세븐일레븐:104686", "barcode": "80001263", "image": self.url}
        with mock.patch.dict("os.environ", SEOUL_API="https://example.org"), \
                mock.patch.object(S, "catalog", return_value=[row]):
            self.assertEqual(S.catalog_photo(self.product, "세븐일레븐"), self.url)
            self.product["barcodes"] = ["123"]
            self.assertIsNone(S.catalog_photo(self.product, "세븐일레븐"))

    def test_상세_출처가_있으면_검색_없이_공식_사진을_확인한다(self):
        self.product["sources"] = [{"url": "https://www.7-eleven.co.kr/product/presentView.asp?pCd=104686"}]
        with mock.patch.object(S, "request") as request, mock.patch.object(P, "photo_header", return_value=True):
            self.assertEqual(P.store_photo(self.product), S.SEVEN_IMAGES + "104686.jpg?w=400&h=400")
            request.assert_not_called()

    def test_다른_출처와_여러_상품번호는_사용하지_않는다(self):
        self.product["sources"] = [{"url": "https://example.org/product/presentView.asp?pCd=104686"}]
        self.assertIsNone(S.seven_source_photo(self.product))
        self.product["sources"] = [{"url": "https://www.7-eleven.co.kr/product/presentView.asp?pCd=123&pCd=456"}]
        self.assertIsNone(S.seven_source_photo(self.product))

    def test_공식_상품번호의_403은_브라우저에서만_확인한다(self):
        self.product["sources"] = [{"url": "https://www.7-eleven.co.kr/product/presentView.asp?pCd=104686"}]
        url = S.seven_source_photo(self.product)
        error = P.urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        with mock.patch.object(P, "photo_header", side_effect=error), mock.patch("builtins.print"), \
                mock.patch.object(P, "load", return_value=[self.product]), mock.patch.object(P, "save") as save:
            P.main(["--stores"])
            self.assertNotIn("browser_photo", self.product)
            P.main(["--stores", "--save"])
            save.assert_called_once()
            self.assertNotIn("photo", self.product)
            self.assertEqual(self.product["browser_photo"], url)

    def test_바코드와_사진이_모두_없는_공식_목록(self):
        row = {"title": self.hit["itemOnm"], "key": "세븐일레븐:104686",
               "url": "https://www.7-eleven.co.kr/product/presentView.asp?pCd=104686"}
        with mock.patch.dict("os.environ", SEOUL_API="https://example.org"), \
                mock.patch.object(S, "catalog", return_value=[row]):
            self.assertEqual(S.catalog_photo(self.product, "세븐일레븐"), S.SEVEN_IMAGES + "104686.jpg?w=400&h=400")

    def test_공식_썸네일의_유형이_누락되면_원본_헤더를_확인한다(self):
        url = S.SEVEN_IMAGES + "104686.jpg"
        with mock.patch.object(P.urllib.request, "urlopen") as open_url:
            thumb, original = mock.MagicMock(), mock.MagicMock()
            for response in (thumb, original):
                response.__enter__.return_value = response
                response.status = 200
                response.headers = {"Content-Length": "12000"}
            original.headers["Content-Type"] = "image/jpeg"
            open_url.side_effect = [thumb, original]
            self.assertTrue(P.photo_header(url + "?w=400&h=400"))
            self.assertEqual(open_url.call_args.args[0].full_url, url)
            self.assertTrue(all(call.args[0].get_method() == "HEAD" for call in open_url.call_args_list))

    def test_GS25는_오프라인_상품만_사용한다(self):
        row = {"itemName": self.product["name"], "itemCode": "123", "itemImageFilePath": "/item/123.jpg"}
        groups = [{"Collection": name, "Documentset": {"Document": [{"field": dict(row, itemCode=code)}]}}
                  for name, code in (("woodel_gs", "456"), ("offlineItem", "123"))]
        with mock.patch.object(S, "request", return_value={"SearchQueryResult": {"Collection": groups}}):
            self.assertEqual(list(S.gs25(self.product)), ["https://image.woodongs.com/item/123.jpg"])

    def test_CU는_바코드가_다르면_건너뛴다(self):
        url = "https://tqklhszfkvzk6518638.edge.naverncp.com/product/123.jpg"
        row = {"item_nm": self.product["name"], "item_cd": "123", "item_cdn_img": url}
        result = {"data": {"stockResult": {"result": {"items": [{"fields": row}]}}}}
        with mock.patch.object(S, "request", return_value=result):
            self.assertEqual(list(S.cu(self.product)), [url])
            self.product["barcodes"] = ["456"]
            self.assertEqual(list(S.cu(self.product)), [])

    def test_미리보기와_주소만_저장(self):
        response = mock.MagicMock(status=200, headers={"Content-Type": "image/jpeg", "Content-Length": "15000"})
        response.__enter__.return_value = response
        with mock.patch.dict(P.SEARCH, {"세븐일레븐": lambda p: [self.url]}), \
                mock.patch.object(P.urllib.request, "urlopen", return_value=response) as open_url, \
                mock.patch.object(P, "load", return_value=[self.product]), \
                mock.patch.object(P, "save") as save, mock.patch("builtins.print"):
            P.main(["--stores"])
            save.assert_not_called()
            self.assertNotIn("photo", self.product)
            P.main(["--stores", "--save", "p1"])
            save.assert_called_once_with("products.json", [self.product])
            self.assertEqual(self.product["photo"], self.url)
            self.assertEqual(self.product["images"], [self.url])
            self.assertEqual(open_url.call_args.args[0].get_method(), "HEAD")
            response.read.assert_not_called()
            P.main(["--stores", "--save"])
            self.assertEqual(open_url.call_count, 2)

    def test_차단된_주소와_이미지가_아닌_응답은_건너뜀(self):
        with mock.patch.dict(P.SEARCH, {"세븐일레븐": lambda p: [self.url]}), \
                mock.patch.object(P.urllib.request, "urlopen") as open_url:
            self.product["bad_images"] = [self.url]
            self.assertIsNone(P.store_photo(self.product))
            open_url.assert_not_called()
            self.product["bad_images"] = []
            response = open_url.return_value.__enter__.return_value
            response.status = 200
            response.headers = {"Content-Type": "text/html"}
            self.assertIsNone(P.store_photo(self.product))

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
