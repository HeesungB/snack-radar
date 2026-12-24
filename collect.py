#!/usr/bin/env python3
"""여러 사이트에서 신상 후보를 모아 data/inbox.json 에 적는다.

이미 처리한 글(data/seen.json)은 빼고 새것만 남긴다.
한 곳이 실패해도 나머지는 계속하고, 결과를 data/status.json 에 남긴다.
농심 홈페이지와 인스타그램 웹페이지는 자동 수집을 막아 두었으므로 읽지 않는다. 인스타그램은 공식 기능으로 insta.py 가 읽는다.
"""
import base64
import concurrent.futures as cf
import datetime as dt
import html
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).parent
DATA = ROOT / "data"
CACHE = ROOT / ".cache"  # 커밋하지 않는 임시 폴더
KST = dt.timezone(dt.timedelta(hours=9))
TODAY = dt.datetime.now(KST).date()
UA = "Mozilla/5.0 (compatible; snack-radar/1.0)"


def get(url, data=None, tries=2):
    body = urllib.parse.urlencode(data).encode() if data else None
    for n in range(tries):
        try:
            req = urllib.request.Request(url, body, {
                "User-Agent": UA, "Accept": "application/json, text/html, */*",
                "Accept-Language": "ko-KR,ko;q=0.9"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read().decode("utf-8", "ignore")
        except Exception:
            if n == tries - 1:
                raise
            time.sleep(2)


def text(s):
    s = re.sub(r"(?s)<(script|style).*?</\1>|<!--.*?-->", " ", s)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def won(s):
    m = re.search(r"([\d,]{3,})\s*원?", s or "")
    return int(m.group(1).replace(",", "")) if m else None


def item(source, key, title, url, **kw):
    return {"key": f"{source}:{key}", "source": source, "title": text(title), "url": url,
            **{k: v for k, v in kw.items() if v not in (None, "", [])}}


def month_day(s):
    """'12/24 출시' 를 가장 가까운 연도의 날짜로 바꾼다."""
    m = re.search(r"(\d{1,2})/(\d{1,2})", s or "")
    if not m:
        return None
    days = []
    for y in (TODAY.year - 1, TODAY.year, TODAY.year + 1):
        try:
            days.append(dt.date(y, int(m[1]), int(m[2])))
        except ValueError:
            pass
    return min(days, key=lambda d: abs(d - TODAY)).isoformat() if days else None


# ---- 편의점 -----------------------------------------------------------
def cu_page(code, kind, page=1, new=False):
    s = get("https://cu.bgfretail.com/product/productAjax.do", {
        "pageIndex": page, "searchMainCategory": code, "searchSubCategory": "", "listType": 0,
        "searchCondition": "setA", "searchUseYn": "N", "gdIdx": 0, "codeParent": code})
    out = []
    for li in re.findall(r'(?s)<li class="prod_list">(.*?)</li>', s):
        if new and 'class="new"' not in li:
            continue
        gid = re.search(r"view\((\d+)\)", li)
        name = re.search(r'(?s)class="name"[^>]*>(.*?)</div>', li)
        if not gid or not name:
            continue
        bar = re.search(r"/product/(\d{8,14})\.", li)
        price = re.search(r"<strong>([\d,]+)</strong>", li)
        url = f"https://cu.bgfretail.com/product/view.do?category=product&gdIdx={gid[1]}"
        img = re.search(r'<img src="(//[^"]+/product/[^"]+)"', li)
        out.append(item("CU", gid[1], name[1], url, kind=kind, store="CU",
                        price=won(price[1]) if price else None, barcode=bar[1] if bar else None,
                        image="https:" + img[1] if img else None))
    return out


CU_KINDS = (("30", "과자"), ("40", "아이스크림"))


def cu(seen):
    out = []
    for code, kind in CU_KINDS:
        out += cu_page(code, kind, new=True)
        time.sleep(1)
    def detail(it):
        try:
            t = text(get(it["url"]))
            m = re.search(r"상품 설명 (.*?)(?: 태그 (.*?))?(?: \+ 더보기| CU BGF리테일)", t)
            if m:
                it["body"], it["tags"] = m[1][:300], (m[2] or "")[:60]
        except Exception:
            pass  # 설명이 없어도 이름과 가격은 남긴다
        time.sleep(0.2)
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(detail, [i for i in out if i["key"] not in seen]))
    return out


def seven_page(tab, page=1, size=80):
    s = get("https://www.7-eleven.co.kr/product/listMoreAjax.asp",
            {"intPageSize": size, "intCurrPage": page, "cateCd1": "", "cateCd2": "", "cateCd3": "", "pTab": tab})
    out = []
    for m in re.finditer(r"""(?s)class="pic_product">((?:(?!class="tit_product").)*)class="tit_product">(.*?)</span>.*?class="price_list">(.*?)</dd>.*?fncGoView\('(\d+)'\)""", s):
        img = re.findall(r'src="(/upload/product/[^"]+)"', m[1])
        # 사진 주소 /upload/product/8801155/731632.1.jpg 의 두 숫자를 이으면 바코드다
        bar = re.search(r"/upload/product/(\d+)/(\d+)\.", img[-1]) if img else None
        out.append(item("세븐일레븐", m[4], m[2], f"https://www.7-eleven.co.kr/product/presentView.asp?pCd={m[4]}",
                        store="세븐일레븐", price=won(text(m[3])), barcode=bar[1] + bar[2] if bar else None,
                        image="https://www.7-eleven.co.kr" + img[-1] if img else None))
    return out


def seven(seen):
    """신상품 전체. 첫 쪽은 몇 개를 달라고 해도 13개만 주므로 끝까지 넘겨 가며 읽는다."""
    return pages(lambda n: seven_page(8, n), 20)


# 아래 세 가지는 신상이 아니라 지금 파는 상품 목록이다. match.py 가 다른 편의점에서도 파는지 볼 때 쓴다
def pages(read, last):
    """빈 쪽이 나올 때까지 네 쪽씩 읽는다."""
    out = {}
    with cf.ThreadPoolExecutor(4) as ex:
        for n in range(1, last, 4):
            for got in ex.map(read, range(n, n + 4)):
                if not got:
                    return list(out.values())
                out |= {i["key"]: i for i in got}
    return list(out.values())


def cu_all(seen):
    return [i for code, kind in CU_KINDS for i in pages(lambda n: cu_page(code, kind, n), 60)]


def seven_all(seen):
    """1+1, 2+1, 자체 상품, 신상품. 이 밖의 상품은 홈페이지에 없다."""
    return list({i["key"]: i for tab in (1, 2, 5, 8) for i in pages(lambda n: seven_page(tab, n, 100), 20)}.values())


def emart24_page(kind, page):
    s = get(f"https://emart24.co.kr/goods/event?search=&page={page}&category_seq=&base_category_seq={kind}&align=")
    out = []
    for m in re.finditer(r'(?s)/plu_image/500x500/(\d+)\.\w+"((?:(?!class="itemWrap").)*?)class="itemtitle">(.*?)</p>(.*?)class="price">(.*?)</a>', s):
        name = text(m[3])
        out.append(item("이마트24", m[1], name, "https://emart24.co.kr/goods/event?search=" + urllib.parse.quote(name),
                        store="이마트24", price=won(m[5]), barcode=m[1]))
    return out


def emart24_all(seen):
    """행사 상품 가운데 과자와 간편식사(디저트가 들어 있다). 행사가 아닌 상품은 홈페이지에 없다."""
    return list({i["key"]: i for kind in (2, 1) for i in pages(lambda n: emart24_page(kind, n), 80)}.values())


def gs25(seen):
    d = json.loads(get("https://www.gsretail.com/api/homepage/news/news/selectPressRelease?pageNo=1&pageSize=20"))
    return [item("GS리테일 보도자료", a["prrSeqno"], a["prrTitle"],
                 f"https://www.gsretail.com/news/press-releases/detail?prrSeqno={a['prrSeqno']}",
                 published=a["regDttm"][:10], store="GS25", body=text(a.get("prrCntnt") or "")[:1500])
            for a in d["list"]]


# ---- 과자 회사 --------------------------------------------------------
def with_body(items, seen):
    """신제품 소식으로 보이는 새 보도자료만 본문을 붙인다."""
    def body(it):
        try:
            page = re.sub(r"data:image/[^\"']+", "", get(it["url"]))
            if it["source"].startswith("빙그레"):
                img = re.search(r'(?i)<img[^>]+src="([^"]*(?:upload|editor|board|news)[^"]*\.(?:jpe?g|png|webp))"', page)
                if img:
                    it["image"] = urllib.parse.urljoin(it["url"], img[1])
            t = text(page)
            head = re.sub(r"\s*\.\.\.$", "", it["title"])[:18]
            at = t.rfind(head, 0, max(len(t) * 3 // 4, 1))
            it["body"] = t[max(at, 0):][:1500]
        except Exception:
            pass  # 본문을 못 읽어도 제목과 링크는 남긴다
        time.sleep(0.3)
    want = [i for i in items if i["key"] not in seen and (
        i["source"].endswith("신제품") or re.search(r"출시|신제품|선보|한정|에디션|귀환|선봬|새로|[‘']", i["title"]))]
    with cf.ThreadPoolExecutor(3) as ex:
        list(ex.map(body, want))
    return items


def crown(seen):
    s = get("https://www.crown.co.kr/sns/news")
    # 크라운은 사진 주소 없이 화면 안에 사진을 넣어 두므로, 새 글의 사진만 임시 폴더에 꺼내 둔다
    CACHE.mkdir(exist_ok=True)
    pics = {}
    for no, b64 in re.findall(r"""<img onclick="view\('(\d+)'\)"\s+src="data:image/\w+;base64,([^"]+)""", s):
        if f"크라운 보도자료:{no}" not in seen:
            (CACHE / f"crown_{no}").write_bytes(base64.b64decode(b64))
            pics[no] = f"cache:crown_{no}"
    s = re.sub(r"data:image/[^\"']+", "", s)
    return with_body([item("크라운 보도자료", m[1], m[2], f"https://www.crown.co.kr/sns/news/view?idx={m[1]}", published=m[3],
                 image=pics.get(m[1]))
            for m in re.finditer(r"""(?s)<a onclick="view\('(\d+)'\)" class="tit"[^>]*>(.*?)</a>.*?(20\d\d-\d\d-\d\d)""", s)], seen)


def lotte(seen):
    s = get("https://www.lottewellfood.com/prcenter/news")
    return with_body([item("롯데웰푸드 보도자료", m[1], m[2], f"https://www.lottewellfood.com/prcenter/news/{m[1]}", published=m[3],
                 image=(re.search(r'<img src="\s*(https?://[^"]+)"', m[0]) or [None, None])[1])
            for m in re.finditer(r'(?s)href="/prcenter/news/(\d+)\?[^"]*".*?fnt-title-s2">(.*?)</div>.*?(20\d\d-\d\d-\d\d)', s)], seen)


def orion(seen):
    s = get("https://www.orionworld.com/board/list/87")
    out = [item("오리온 보도자료", m[1], m[2], f"https://www.orionworld.com/board/view/87?boardno={m[1]}",
                published=m[3].replace(".", "-"))
           for m in re.finditer(r'(?s)href="/board/view/87\?boardno=(\d+)[^"]*".*?<h8>(.*?)</h8>\s*<span class="date">([\d.]+)', s)]
    time.sleep(1)
    s = get("https://www.orionworld.com/goods/list/25?badge=new")
    out += [item("오리온 신제품", m[1], m[3], f"https://www.orionworld.com/goods/view/25?goodsno={m[1]}", kind="과자",
                 image="https://www.orionworld.com" + m[2])
            for m in re.finditer(r'(?s)href="/goods/view/25\?[^"]*goodsno=(\d+)[^"]*".*?<img src="([^"]+)".*?<h8>(.*?)</h8>', s)]
    return with_body(out, seen)


def binggrae(seen):
    s = get("https://www.bing.co.kr/news/news_announced")
    return with_body([item("빙그레 보도자료", m[1], m[2], f"https://www.bing.co.kr/news/news_announced_view?anno_idx={m[1]}", published=m[3])
            for m in re.finditer(r'(?s)news_announced_view\?anno_idx=(\d+)">(.*?)</a>.*?(20\d\d-\d\d-\d\d)', s)], seen)


# ---- 모음 사이트 ------------------------------------------------------
def pyakmi(seen):
    out = []
    months = {TODAY.strftime("%Y-%m"), (TODAY + dt.timedelta(days=7)).strftime("%Y-%m")}
    for ym in sorted(months):
        try:
            s = get(f"https://pyakmi.com/new-products/monthly/{ym}/category/1")
        except Exception:
            if ym == TODAY.strftime("%Y-%m"):
                raise
            continue
        for c in re.findall(r'(?s)<a href="(https://pyakmi\.com/products/\d+)" class="new-card(.*?)</a>', s):
            name = re.search(r"(?s)new-card-name[^>]*>(.*?)</h", c[1])
            ps = [text(p) for p in re.findall(r"(?s)<p [^>]*>(.*?)</p>", c[1])]
            img = re.search(r'<img src="([^"]+)"', c[1])
            alt = re.search(r'alt="(CU|GS25|세븐일레븐|이마트24) ', c[1])
            if name:
                day = next((p for p in ps if re.search(r"\d+/\d+", p) and len(p) < 20), None)
                out.append(item("퍅미", c[0].rsplit("/", 1)[1], name[1], c[0], store=alt[1] if alt else None,
                                body=max(ps, key=len, default="")[:400], release=month_day(day),
                                image=img[1] if img else None,
                                price=next((won(p) for p in ps if re.fullmatch(r"[\d,]+원", p)), None)))
        time.sleep(1)
    s = get("https://pyakmi.com/new-products?category_id=7")
    for c in re.findall(r'(?s)<a href="(https://pyakmi\.com/products/\d+)" class="new-card(.*?)</a>', s):
        name = re.search(r"(?s)new-card-name[^>]*>(.*?)</h", c[1])
        ps = [text(p) for p in re.findall(r"(?s)<p [^>]*>(.*?)</p>", c[1])]
        img = re.search(r'<img src="([^"]+)"', c[1])
        if name:
            out.append(item("퍅미", c[0].rsplit("/", 1)[1], name[1], c[0], body=max(ps, key=len, default="")[:400],
                            image=img[1] if img else None))
    return out


def cocofun(seen):
    s = get("https://cocofun.com/new_products.php")
    out = []
    for no, c in re.findall(r'(?s)<a href="new_product\.php\?id=(\d+)" class="product-card"(.*?)</a>', s):
        name = re.search(r'(?s)class="product-name"[^>]*>(.*?)</div>', c)
        if not name:
            continue
        store = re.match(r"(CU|GS25|세븐일레븐|이마트24)\b", text(name[1]))
        ym, price = re.search(r"20\d\d\.\d\d", c), re.search(r'(?s)class="price-sale"[^>]*>(.*?)</div>', c)
        out.append(item("코코펀", no, name[1], f"https://cocofun.com/new_product.php?id={no}",
                        store=store[1] if store else None, month=ym[0] if ym else None,
                        price=won(text(price[1])) if price else None))
    return out


SOURCES = {"CU": cu, "세븐일레븐": seven, "GS25": gs25, "크라운": crown, "롯데웰푸드": lotte,
           "오리온": orion, "빙그레": binggrae, "퍅미": pyakmi, "코코펀": cocofun}
SHELVES = {"CU": cu_all, "세븐일레븐": seven_all, "이마트24": emart24_all}


def seoul(store):
    """GitHub 서버에서 열리지 않는 곳은 Vercel 서울 서버(api/posts.py)가 읽은 목록을 받는다."""
    def fn(seen):
        url = f"{os.environ['SEOUL_API']}/api/posts?store={store}"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=290 if "all=1" in store else 90) as r:
            return json.load(r)
    return fn


if os.environ.get("SEOUL_API"):
    SOURCES |= {"CU": seoul("cu"), "세븐일레븐": seoul("seven")}
    SHELVES = {"CU": seoul("cu&all=1"), "세븐일레븐": seoul("seven&all=1"), "이마트24": seoul("emart24&all=1")}


def load(name, default):
    p = DATA / name
    return json.loads(p.read_text("utf-8")) if p.exists() else default


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1) + "\n", "utf-8")


def main():
    seen, inbox, status = load("seen.json", {}), [], load("status.json", {})
    now = dt.datetime.now(KST).isoformat(timespec="minutes")
    with cf.ThreadPoolExecutor(len(SOURCES)) as ex:
        jobs = {name: ex.submit(fn, seen) for name, fn in SOURCES.items()}
        for name, job in jobs.items():
            old = status.get(name, {})
            try:
                got = job.result()
                if not got:
                    raise RuntimeError("읽었지만 상품을 하나도 찾지 못함")
                uniq = {i["key"]: i for i in got}
                fresh = [i for k, i in uniq.items() if k not in seen]
                inbox += fresh
                status[name] = {"ok": True, "checked": now, "last_ok": now, "found": len(uniq), "new": len(fresh)}
            except Exception as e:
                status[name] = {"ok": False, "checked": now, "last_ok": old.get("last_ok"),
                                "error": f"{type(e).__name__}: {e}"[:160]}
            print(name, status[name])
    save("inbox.json", inbox)
    save("status.json", status)
    print("새 후보", len(inbox))
    return 0 if any(status[n]["ok"] for n in SOURCES) else 1  # 모두 실패하면 뒤 작업을 멈춘다


if __name__ == "__main__":
    sys.exit(main())
