"""인스타그램 글의 사진 가운데 상품에 맞는 것을 골라 주소를 적는다. insta.py 가 글을 읽은 뒤에 부른다.

사진은 저장하지 않고 주소만 적는다. 이 주소는 며칠 뒤 끊기므로 갱신할 때마다 새로 받은 주소로 바꾼다.
한 글에 여러 상품이 있으면 사진에 적힌 글자를 tesseract 로 읽어 상품 이름이 적힌 장을 고른다. 다른 회사의 AI 에는 보내지 않는다.
이미 다른 곳에서 찾은 사진이 있으면 그것을 그대로 쓴다.
"""
import concurrent.futures as cf
import io
import os
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request

ENOUGH = 0.6  # 이름의 글자 가운데 이만큼 사진에서 읽히면 그 상품의 사진으로 본다
MADE = re.compile(r"만들어진이미지")  # AI 로 만든 그림이라고 적힌 사진. 다른 사진이 없을 때만 쓴다


def slides(post):
    """글에 든 사진 주소들. 동영상은 표지 사진을 쓰고, 없으면 자리를 비워 둔다."""
    parts = (post.get("children") or {}).get("data") or [post]
    return [p.get("thumbnail_url") or (None if p.get("media_type") == "VIDEO" else p.get("media_url")) for p in parts]


def expired(url, now=None):
    """주소에 적힌 끊기는 때(16진수 초)가 지났는지."""
    end = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).get("oe", [""])[0]
    return bool(re.fullmatch(r"[0-9A-Fa-f]+", end)) and int(end, 16) < (now or time.time())


def words(url):
    """사진에 적힌 글자."""
    from PIL import Image
    with urllib.request.urlopen(url, timeout=20) as r:
        im = Image.open(io.BytesIO(r.read(15_000_000))).convert("L")
    im.thumbnail((1400, 1400))
    out = ""
    for mode in ("11", "6"):  # 흩어진 글자와 줄글을 따로 읽는 것이 더 많이 찾는다
        buf = io.BytesIO()
        im.save(buf, "PNG")
        out += subprocess.run(["tesseract", "-", "-", "-l", "kor+eng", "--psm", mode], input=buf.getvalue(), timeout=90,
                              capture_output=True, env={**os.environ, "OMP_THREAD_LIMIT": "1"}).stdout.decode("utf-8", "replace") + "\n"
    return re.sub(r"[^가-힣A-Za-z0-9]", "", out).lower()


def score(names, seen):
    """이름을 두 글자씩 끊었을 때 사진에서 읽힌 비율."""
    best = 0
    for n in names:
        n = re.sub(r"[^가-힣a-z0-9]", "", n.lower())
        pairs = {n[i:i + 2] for i in range(len(n) - 1)}
        if pairs:
            best = max(best, sum(p in seen for p in pairs) / len(pairs))
    return best


def choose(item, posts, shared, how, read):
    """(글 주소, 몇 번째 장) 을 고른다. 맞는 장을 모르면 None.
    shared 는 상품이 둘 이상 나온 글, how 는 {글 주소: 읽는 방식}, read 는 사진 주소로 글자를 얻는 함수."""
    names, found = [item["name"], *item.get("aliases", [])], []
    for s in item["sources"]:
        link = s["url"]
        urls = slides(posts[link]) if link in posts else []
        for n, url in enumerate(urls):
            if not url:
                continue
            seen = read(url)
            got = score(names, seen)
            # 사진이 한 장뿐이거나 상품 하나만 다룬 글이면, 글자를 못 읽어도 첫 장은 그 상품의 것이다
            # 상품 하나만 다룬 글은 뒷장이 성분표나 속 사진일 때가 많아 첫 장을 먼저 쓴다
            alone = how[link] != "store" and link not in shared
            if got >= ENOUGH or n == 0 and (alone or len(urls) == 1):
                found.append((not MADE.search(seen), got >= ENOUGH or alone and n == 0, alone and n == 0, round(got, 1), -n, link))
    if found:
        best = max(found, key=lambda f: f[:5])
        return best[5], -best[4]
    return None


def fill(items, posts, how, has_photo, older=lambda links: {}, read=words):
    """상품마다 사진 주소를 새로 적는다. posts 는 {글 주소: 글}, has_photo 는 다른 목록에 사진이 있는 상품인지 묻는 함수,
    older 는 최근 글에 없는 글 주소들을 받아 더 찾아보는 함수."""
    for p in items:  # 글이 지워졌거나 빼 달라고 한 것이면 사진도 함께 뺀다
        if "shot" in p and p["shot"]["url"] not in {s["url"] for s in p["sources"]}:
            p.pop("shot")
            p.pop("photo", None)
    far = {p["shot"]["url"] for p in items if "shot" in p} - set(posts)
    posts = {**(older(far) if far else {}), **posts}
    for p in items:
        if "shot" in p:
            urls = slides(posts[p["shot"]["url"]]) if p["shot"]["url"] in posts else []
            if len(urls) > p["shot"]["n"] and urls[p["shot"]["n"]]:
                p["photo"] = urls[p["shot"]["n"]]
            elif expired(p.get("photo", "")):
                p.pop("photo", None)
    todo = [p for p in items if not p.get("photo") and not p.get("no_photo") and not has_photo(p)]
    links = [s["url"] for p in items for s in p["sources"]]
    shared = {u for u in links if links.count(u) > 1}
    urls = {u for p in todo for s in p["sources"] if s["url"] in posts for u in slides(posts[s["url"]]) if u}
    if urls and read is words and not shutil.which("tesseract"):
        print("::warning::사진의 글자를 읽는 tesseract 가 없어 인스타그램 사진을 고르지 못함")
        return 0
    seen = {}

    def one(u):
        try:
            seen[u] = read(u)
        except Exception as e:  # 사진 하나를 못 읽어도 나머지는 고른다
            print("인스타그램 사진을 읽지 못함:", type(e).__name__)
            seen[u] = ""
    with cf.ThreadPoolExecutor(4) as ex:
        list(ex.map(one, urls))
    done = 0
    for p in todo:
        got = choose(p, posts, shared, how, seen.get)
        if got:
            p["shot"] = {"url": got[0], "n": got[1]}
            p["photo"] = slides(posts[got[0]])[got[1]]
            done += 1
    return done
