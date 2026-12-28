"""편의점 상품 검색 결과에서 대표 사진 주소를 찾는다. 매장 재고 조회는 하지 않는다."""
import json
import os
import re
import urllib.parse
import urllib.request

from collect import UA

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


def seven(p):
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
    code = hit["itemCd"]
    detail = request(SEVEN + "open/product/search/stock?" + urllib.parse.urlencode({"itemCd": code}))
    if detail.get("itemCd") != code or key(detail.get("itemOnm") or "") != key(hit["itemOnm"]):
        return
    domains = ("static.7-elevenapp.co.kr", "new.7-elevenapp.co.kr", "www.7-eleven.co.kr", "webimage.ldcc.co.kr")
    for row in (detail, hit):
        for field in ("productImageUrl", "productImageFileNm"):
            value = row.get(field)
            if field == "productImageFileNm" and isinstance(value, str) and re.fullmatch(
                    r"[\w-]+\.(?:jpe?g|png|webp)", value, re.I):
                base = os.getenv("SEVEN_IMAGE_BASE") or SEVEN_IMAGES
                url = image_url(value, domains, base)
                if url and base == SEVEN_IMAGES:
                    url += "?w=400&h=400"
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
    hit = match(p, documents(result, "offlineItem"), "itemCode", "itemName")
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
