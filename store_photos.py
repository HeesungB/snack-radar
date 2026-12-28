"""편의점 상품 검색 결과에서 대표 사진 주소를 찾는다. 매장 재고 조회는 하지 않는다."""
import json
import os
import re
import urllib.parse
import urllib.request
from functools import lru_cache

from collect import SHELVES, UA

SEVEN = "https://new.7-elevenapp.co.kr/api/v1/"
SEVEN_IMAGES = "https://static.7-elevenapp.co.kr/products/images/"
GS = "https://b2c-apigw.woodongs.com/search/v3/totalSearch"
CU = "https://www.pocketcu.co.kr/api/search/rest/stock/main"


def request(url, body=None):
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(url, data, {"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=12) as response:
        return json.load(response)


def key(name):
    # 용량, 맛, 상품 종류를 유지하고 띄어쓰기와 영문 대소문자만 정리한다.
    return re.sub(r"\s+", "", name).lower()


def match(p, rows, code_field, name_field):
    codes = set(p.get("barcodes", []))
    names = {key(n) for n in [p["name"], *p.get("aliases", [])]}
    hits = {}
    for row in rows:
        code = str(row.get(code_field) or "")
        name = key(row.get(name_field) or "")
        if not code or not name or (codes and code not in codes):
            continue
        if name in names or (not any(")" in n for n in names) and name.partition(")")[2] in names):
            hits[code] = row
    if len(hits) == 1:
        return next(iter(hits.values()))


def search_word(p):
    alias = next((a for a in p.get("aliases", []) if ")" in a), p["name"])
    return re.sub(r"\s+", "", alias.split(")", 1)[-1])


def documents(result, collection=None):
    for group in result["SearchQueryResult"]["Collection"]:
        if collection and collection not in (group.get("Collection"), group.get("collection"), group.get("Name"),
                                             group.get("CollectionName"), group.get("Id")):
            continue
        for doc in group["Documentset"].get("Document", []):
            yield doc["field"]


def image_url(value, domains, base=""):
    if not isinstance(value, str) or not value:
        return None
    if value.startswith("//"):
        value = "https:" + value
    elif base and not urllib.parse.urlsplit(value).scheme:
        value = urllib.parse.urljoin(base.rstrip("/") + "/", value)
    parts = urllib.parse.urlsplit(value)
    if parts.scheme == "https" and parts.netloc in domains and not parts.query and not parts.fragment:
        return value


def seven_source_photo(p):
    """공식 상세 페이지의 pCd는 대표 사진 파일명에 쓰는 상품번호다."""
    codes = set()
    for source in p.get("sources", []):
        parts = urllib.parse.urlsplit(source.get("url", ""))
        if parts.netloc != "www.7-eleven.co.kr" or parts.path != "/product/presentView.asp":
            continue
        for code in urllib.parse.parse_qs(parts.query).get("pCd", []):
            if re.fullmatch(r"[0-9]+", code):
                codes.add(code)
    if len(codes) == 1:
        return seven_image(codes.pop() + ".jpg")


def seven_image(filename):
    base = os.getenv("SEVEN_IMAGE_BASE") or SEVEN_IMAGES
    url = image_url(filename, ("static.7-elevenapp.co.kr", "new.7-elevenapp.co.kr",
                               "www.7-eleven.co.kr", "webimage.ldcc.co.kr"), base)
    if url and base == SEVEN_IMAGES:
        return url + "?w=400&h=400"
    return url


def seven(p):
    # 앱 상품코드를 이미 보유했다면 검색을 생략하고 상품 확인 API부터 사용한다.
    codes = [code for code in p.get("barcodes", []) if re.fullmatch(r"\d{13}", code)]
    if len(codes) == 1:
        yield from seven_detail(p, codes[0])
        return
    word = search_word(p)
    plain = key(p["name"])
    for query in dict.fromkeys((word, plain)):
        result = request(SEVEN + "open/search/goods", {
            "collection": "stock", "query": query, "sort": "quantity/desc,itemOnm/asc",
            "startCount": 0, "listCount": 10})
        hit = match(p, documents(result["data"]), "itemCd", "itemOnm")
        if hit:
            break
    if not hit:
        return
    yield from seven_detail(p, hit["itemCd"], hit)


def seven_detail(p, code, hit=None):
    detail = request(SEVEN + "open/product/search/stock?" + urllib.parse.urlencode({"itemCd": code}))
    if detail.get("itemCd") != code or not match(p, [detail], "itemCd", "itemOnm"):
        return
    if hit and key(detail.get("itemOnm") or "") != key(hit["itemOnm"]):
        return
    domains = ("static.7-elevenapp.co.kr", "new.7-elevenapp.co.kr", "www.7-eleven.co.kr", "webimage.ldcc.co.kr")
    for row in (detail, hit or {}):
        for field in ("productImageUrl", "productImageFileNm"):
            value = row.get(field)
            if field == "productImageFileNm" and isinstance(value, str) and re.fullmatch(
                    r"[\w-]+\.(?:jpe?g|png|webp)", value, re.I):
                url = seven_image(value)
            else:
                url = image_url(value, domains)
            if url:
                yield url
    # 공식 홈페이지의 상품 사진 주소는 collect.seven_page에서 읽는 형식이다.
    # 앱 상품코드의 앞쪽 0은 상세 조회에 필요하고 홈페이지 주소에서는 생략된다.
    digits = str(code).lstrip("0")
    if re.fullmatch(r"\d{8}|\d{13}", digits):
        split = 5 if len(digits) == 8 else 7
        yield f"https://www.7-eleven.co.kr/upload/product/{digits[:split]}/{digits[split:]}.1.jpg"


def gs25(p):
    result = request(GS, {"query": search_word(p)})
    rows = list(documents(result, "offlineItem"))
    hit = match(p, rows, "itemCode", "itemName") or match(p, rows, "itemCode", "itemNm")
    if hit:
        for field in ("itemImageUrl", "itemImageFilePath", "itemImgUrl"):
            url = image_url(hit.get(field), ("image.woodongs.com",), "https://image.woodongs.com/")
            if url:
                yield url


def cu(p):
    result = request(CU, {"searchWord": search_word(p), "prevSearchWord": "", "spellModifyUseYn": "Y",
                         "offset": 0, "limit": 8, "searchSort": "recom"})
    results = result["data"]["stockResult"]["result"]
    rows = results.get("items", results.get("item", []))
    hit = match(p, (row["fields"] for row in rows), "item_cd", "item_nm")
    if hit:
        for field in ("item_cdn_img", "itemCdnImg"):
            url = image_url(hit.get(field), ("tqklhszfkvzk6518638.edge.naverncp.com",
                                             "arqachylpmku8348141.edge.naverncp.com"))
            if url:
                yield url


SEARCH = {"세븐일레븐": seven, "GS25": gs25, "CU": cu}


@lru_cache(maxsize=2)
def catalog(store):
    """이미 운영 중인 공식 홈페이지 목록을 한 실행에서 한 번만 조회한다."""
    try:
        return SHELVES[store]({})
    except (OSError, ValueError) as e:
        print(store, "공식 상품 목록 확인 실패:", str(e)[:100])
        return []


def catalog_photo(p, store):
    if store not in ("CU", "세븐일레븐") or not os.getenv("SEOUL_API"):
        return
    if store == "세븐일레븐" and not p.get("barcodes"):
        hit = match(p, catalog(store), "key", "title")
        if hit:
            return seven_source_photo({"sources": [hit]}) or hit.get("image")
        return
    rows = [row for row in catalog(store) if row.get("image") and row.get("barcode")]
    hit = match(p, rows, "barcode", "title")
    if hit:
        return hit["image"]
