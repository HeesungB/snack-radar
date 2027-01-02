#!/usr/bin/env python3
"""새 상품의 사진을 정해 products.json 의 photo 에 적는다.

1. 원본 주소가 다른 사이트에서도 열리면 주소만 적는다.
2. 이마트24 상품은 공식 홈페이지에서 같은 이름의 사진을 찾아본다.
3. 불러올 주소가 아예 없는 사진(cache:)만 작게 줄여 docs/img 에 저장한다.
밖에서 불러오는 것을 막아 둔 사진은 복사하지 않는다.

  python3 photos.py                      새 상품 처리
  python3 photos.py --stores [상품id ...]  편의점 검색 결과에서 사진 주소 미리 보기
  python3 photos.py --stores --save [상품id ...]  확인한 주소 저장
  python3 photos.py --drop p0012         상품과 다른 사진 빼기 (다시 쓰지 않음)
  python3 photos.py --look p0012 페이지주소 [페이지주소...]
                                         제품명으로 검색해 찾은 페이지에서 사진 후보 뽑기
  python3 photos.py --set p0012 사진주소  후보를 눈으로 확인한 뒤 넣기
확인용 사진은 .cache/상품id.* 에 잠깐 받아 둔다.
"""
import collections
import concurrent.futures as cf
import io
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

from apply import names, norm
from collect import CACHE, ROOT, TODAY, UA, get, load, save, text
from store_photos import SEARCH, SEVEN_IMAGES, catalog_photo, seven_source_photo

NO_REUSE = re.compile(r"재판매|DB\s*금지|무단\s*(사용|복제)")

IMG = ROOT / "docs" / "img"
SIZE = 400  # 앨범형에서 200 정도로 보이므로 두 배로 저장한다
NO_FETCH = ("https://www.7-eleven.co.kr/", "https://www.orionworld.com/", SEVEN_IMAGES)
PAGE = "https://snack-radar-seoul.vercel.app/"  # 외부 이미지에 브라우저가 보내는 출처


NOT_PRODUCT = re.compile(r"logo|banner|/ico|icon|reporter|/member/|/btn/|\.svg|\.gif", re.I)


def usable(url, pid):
    if url.startswith(NO_FETCH):
        return True
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": PAGE})
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read(15_000_000)
        if not r.headers.get("Content-Type", "").startswith("image/") or len(raw) < 5000:
            return False  # 5KB 가 안 되면 상품 사진이 아니라 아이콘일 때가 많다
    from PIL import Image
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        if min(im.size) < 200:
            return False
    (CACHE / f"{pid}.jpg").write_bytes(raw)
    return True


def photo_header(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": PAGE}, method="HEAD")
    with urllib.request.urlopen(req, timeout=12) as response:
        size = int(response.headers.get("Content-Length") or 0)
        mime = response.headers.get("Content-Type", "")
        # 세븐일레븐 리사이즈 응답은 Content-Type이 빠지기도 한다.
        if not mime and url.startswith(SEVEN_IMAGES) and url.endswith(".jpg?w=400&h=400"):
            return response.status == 200 and size >= 5000 and photo_header(url.split("?")[0])
        return response.status == 200 and mime.startswith("image/") and size >= 5000


def store_candidates(p, store):
    if store == "세븐일레븐":
        yield seven_source_photo(p)
    try:
        yield from SEARCH[store](p)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(p["id"], store, "상품 조회 실패:", str(e)[:100])
    yield catalog_photo(p, store)


def find_store_photo(p, preview=False):
    """(사진 주소, 브라우저 확인 필요 여부)를 반환한다."""
    if p.get("photo") or "," in p["name"] or p["name"].endswith("종"):
        return None, False
    for store in p["stores"]:
        if store not in SEARCH:
            continue
        tried = set(p.get("bad_images", []))
        for url in store_candidates(p, store):
            if not url or url in tried:
                continue
            tried.add(url)
            try:
                if preview or store == "세븐일레븐":
                    if photo_header(url):
                        return url, False
                elif usable(url, p["id"]):
                    return url, False
                print(p["id"], store, "사진 형식 또는 크기 확인 실패")
            except (OSError, ValueError) as e:
                if (getattr(e, "code", None) == 403 and store == "세븐일레븐"
                        and url.startswith(SEVEN_IMAGES) and url == seven_source_photo(p)):
                    print(p["id"], "공식 상품번호로 주소 생성, 서버 403으로 브라우저 확인 필요")
                    return url, True
                print(p["id"], store, "사진 주소 확인 실패:", str(e)[:100])
    return None, False


def store_photo(p, preview=False):
    """서버에서 확인한 주소만 대표 사진으로 쓰고, 나머지는 화면에서 시도한다."""
    url, browser_only = find_store_photo(p, preview)
    p.pop("browser_photo", None)
    if browser_only:
        p["browser_photo"] = url
        return None
    return url


def add_store_photo(p, url):
    p.pop("browser_photo", None)
    p["images"] = [url, *[u for u in p.get("images", []) if u != url]]
    p["photo"] = url


def shrink(raw):
    from PIL import Image
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    im.thumbnail((SIZE, SIZE), Image.LANCZOS)
    flat = Image.new("RGB", im.size, "white")
    flat.paste(im, (0, 0), im)
    buf = io.BytesIO()
    flat.save(buf, "WEBP", quality=68, method=6)
    return buf.getvalue()


def emart24(p):
    """이마트24 공식 홈페이지에서 이름이 같은 상품의 사진 주소를 찾는다."""
    word = re.sub(r"^\S*\d+\s+", "", p["name"])
    page = get("https://emart24.co.kr/goods/pl?search=" + urllib.parse.quote(word.replace(" ", "")))
    for box in page.split('class="itemWrap"')[1:]:
        name = re.search(r'(?s)class="itemtitle">.*?<a[^>]*>(.*?)</a>', box)
        img = re.search(r'src="(https://msave\.emart24\.co\.kr/[^"]+)"', box)
        if name and img:
            got = norm(re.sub(r"\((냉장|냉동)\)", "", text(name[1])))
            if any(got == n or n.endswith(got) and len(got) >= 5 for n in names(p)):
                return img[1]
    return None


def allowed(url):
    """사이트가 자동으로 읽는 것을 허용하는지 robots.txt 로 확인한다."""
    root = "{0.scheme}://{0.netloc}".format(urllib.parse.urlsplit(url))
    try:
        body = get(root + "/robots.txt", tries=1)
    except urllib.error.HTTPError as e:
        return e.code in (404, 410)
    except Exception:
        return False
    if "<html" in body.lower():
        return True
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(body.splitlines())
    return rp.can_fetch(UA, url)


def candidates(page, base):
    """페이지에서 (사진 주소, 설명) 을 뽑는다. 다시 쓰지 말라고 적힌 사진은 뺀다."""
    out = {}
    for m in re.finditer(r"<img\b[^>]*>", page):
        src = re.search(r"""(?:data-src|data-original|src)=["']([^"']+)["']""", m[0])
        if not src or src[1].startswith("data:"):
            continue
        alt = re.search(r"""alt=["']([^"']*)["']""", m[0])
        note = text((alt[1] if alt else "") + " " + page[m.end():m.end() + 500])
        out[urllib.parse.urljoin(base, text(src[1]))] = note
    top = re.search(r"""<meta[^>]+og:image["'][^>]+content=["']([^"']+)|<meta[^>]+content=["']([^"']+)["'][^>]+og:image["']""", page)
    if top and not NO_REUSE.search(page):  # 대표 사진에는 설명이 없으므로 페이지 전체를 보고 정한다
        url = urllib.parse.urljoin(base, text(top[1] or top[2]))
        out = {url: out.pop(url, "대표 사진"), **out}
    return [(u.replace("http://", "https://", 1), n) for u, n in out.items() if not NO_REUSE.search(n)]


def big(f):
    """작은 그림은 아이콘이나 기자 얼굴일 때가 많아 뺀다."""
    from PIL import Image
    try:
        return min(Image.open(f).size) >= 300
    except Exception:
        return False


def look(p, pages):
    """후보 사진을 .cache 에 받아 두고 목록을 보여 준다. 고르는 것은 사람이나 Claude 가 한다."""
    import PIL  # noqa: F401  없으면 여기서 바로 멈춰야 "후보 0" 으로 잘못 보이지 않는다
    words = [w for w in re.split(r"[\s,]+", p["name"]) if len(w) >= 2]
    n = 0
    for page in pages:
        try:
            if not allowed(page):
                print("자동으로 읽지 말라고 한 곳이라 건너뜀:", page)
                continue
            html_ = get(page, tries=1)
        except Exception as e:
            print("페이지를 못 읽음:", page, str(e)[:60])
            continue
        found = candidates(html_, page)
        found.sort(key=lambda c: (c[1] != "대표 사진", -sum(w in c[1] for w in words)))
        for url, note in found[:8]:
            if NOT_PRODUCT.search(url):
                continue
            tmp = f"look_{p['id']}_{n + 1}"
            try:
                if url not in p.get("bad_images", []) and usable(url, tmp) and big(CACHE / f"{tmp}.jpg"):
                    n += 1
                    print(f".cache/{tmp}.jpg | {url} | {note[:60]}")
            except Exception:
                pass  # 밖에서 불러오는 것을 막아 둔 사진
    print(p["name"], "후보", n)


def pick(p):
    bad = p.get("bad_images", [])
    urls = [u for u in p.get("images", []) if u not in bad]
    for url in [u for u in urls if u.startswith("https://")]:
        try:
            if usable(url, p["id"]):
                p["photo"] = url
                return
        except Exception as e:
            print("사진 주소를 쓸 수 없음:", p["name"], str(e)[:60])
    if "이마트24" in p["stores"]:
        try:
            url = emart24(p)
            if url and url not in bad and usable(url, p["id"]):
                p["images"], p["photo"] = [url, *urls], url
                return
        except Exception as e:
            print("이마트24 사진 찾기 실패:", p["name"], str(e)[:60])
    for url in [u for u in urls if u.startswith("cache:")]:
        f = CACHE / url[6:]
        if f.exists():
            (IMG / f"{p['id']}.webp").write_bytes(shrink(f.read_bytes()))
            p["photo"] = f"img/{p['id']}.webp"
            return
    if TODAY.weekday() == 0 or p.get("first_seen") == TODAY.isoformat():
        url = store_photo(p)
        if url:
            add_store_photo(p, url)


def main(args):
    if args[:1] == ["--stores"]:
        products = load("products.json", [])
        ids = set(args[1:]) - {"--save"}
        count = 0
        browser_count = 0
        changed = False
        preview = "--save" not in args
        if not preview:
            CACHE.mkdir(exist_ok=True)
        for p in products:
            if p.get("photo") or (ids and p["id"] not in ids):
                continue
            before = p.get("browser_photo")
            item = p.copy() if preview else p
            url = store_photo(item, preview)
            print(p["id"], p["name"], url or item.get("browser_photo") or "확인된 주소 없음")
            changed |= before != item.get("browser_photo")
            if item.get("browser_photo"):
                browser_count += 1
                continue
            if url:
                if not preview:
                    add_store_photo(p, url)
                count += 1
        if (count or changed) and not preview:
            save("products.json", products)
        print("미리 보기" if preview else "저장", count, "건, 브라우저 확인 대상", browser_count, "건")
        return
    CACHE.mkdir(exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    products = load("products.json", [])
    if args[:1] == ["--drop"]:
        for p in products:
            if p["id"] in args[1:]:
                old = p.pop("photo", "") or p.pop("browser_photo", "")
                if old.startswith("img/"):
                    (ROOT / "docs" / old).unlink(missing_ok=True)
                    p["images"] = [u for u in p["images"] if not u.startswith("cache:")]
                elif old:
                    p["bad_images"] = sorted({*p.get("bad_images", []), old})
                    p["images"] = [u for u in p["images"] if u != old]
    elif args[:1] == ["--look"]:
        return look(next(p for p in products if p["id"] == args[1]), args[2:])
    elif args[:1] == ["--set"]:
        p = next(p for p in products if p["id"] == args[1])
        p["images"] = [args[2], *[u for u in p.get("images", []) if u != args[2]]]
        p.pop("photo", None)
    todo = [p for p in products if not p.get("photo")]
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(pick, todo))
    save("products.json", products)
    print(f"사진 있는 상품 {sum(bool(p.get('photo')) for p in products)}/{len(products)}, "
          f"저장한 사진 {len(list(IMG.glob('*.webp')))}장 {sum(f.stat().st_size for f in IMG.glob('*.webp')) // 1024}KB")
    print("눈으로 확인할 새 사진:", ", ".join(f"{p['id']} {p['name']}" for p in todo if p.get("photo")) or "없음")
    print("사진 없는 상품:", ", ".join(f"{p['id']} {p['name']}" for p in products if not p.get("photo")) or "없음")
    same = collections.Counter(p["photo"] for p in products if p.get("photo"))
    for url in [u for u, n in same.items() if n > 1]:
        print("같은 사진이 붙은 상품:", [p["name"] for p in products if p.get("photo") == url])


if __name__ == "__main__":
    main(sys.argv[1:])
