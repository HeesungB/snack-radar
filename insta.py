#!/usr/bin/env python3
"""인스타그램 계정들의 새 글에서 신상 과자를 골라 data/insta.json 에 적는다.

인스타그램 웹페이지는 읽지 않는다. 메타가 공식으로 주는 기능(Business Discovery)으로 공개된 글의 내용만 읽는다.
인스타그램에서 얻은 것은 메타 약관에 따라 다른 회사에 넘기지 않는다. 그래서 Gemini 를 쓰지 않고 아래 규칙으로만 고르며,
products.json 이나 inbox.json 에 섞지 않는다. 두 목록은 페이지를 만들 때(build.py)만 합친다.
남기는 것은 상품 이름, 회사, 파는 곳, 가격, 날짜, 글 주소, 상품이 나온 사진의 주소다. 글 내용, 사진 파일, 댓글, 프로필은 저장하지 않는다.
사진을 고르는 일은 insta_photos.py 가 한다.

  python3 insta.py           새 글을 읽어 목록에 반영하기
  python3 insta.py --check   마지막으로 읽는 데 실패했으면 실패로 끝내기 (GitHub 가 알림 메일을 보내게 한다)

접속 열쇠는 환경변수 IG_TOKEN, 우리 계정 번호는 IG_USER_ID 로만 받는다. 없으면 아무것도 하지 않는다.
이름을 확실히 알 수 없는 글은 담지 않는다.
"""
import copy
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

from apply import STORES, absorb, names, norm, same, similar
from collect import CACHE, KST, TODAY, load, save
from insta_photos import fill
from judge import MAKERS

API = "https://graph.facebook.com/v27.0/"
DAYS, POSTS = 30, 50  # 처음 읽을 때 담는 기간과 계정마다 읽는 글 수
PAGES = 6  # 사진 주소를 새로 받으려고 지난 글을 찾을 때 넘겨 보는 쪽 수
MEDIA = "caption,permalink,timestamp,media_type,media_url,thumbnail_url,children{media_type,media_url,thumbnail_url}"
FIRST_ID = 5001  # products.json 의 번호와 겹치지 않게 뒤쪽 번호를 쓴다
SINCE = "2027-01-01"  # 이날부터 담은 상품은 새로 나왔다는 말이 있는 글에서 왔는지 함께 적는다 (fresh.py)
TOO_DEAR = 20000  # 이보다 비싼 것은 선물 세트나 예약 상품이다

# 이름만 보고 회사와 분류를 알 수 있는 상품들
BRANDS = {
    "해태": "오예스 버터링 사브레 롤리폴리 오사쯔 허니버터칩 구운감자 생생감자칩 신쫄이 연양갱 아이비 황치즈픽 초코픽 프리츠 맛동산 홈런볼 에이스 자유시간 후렌치파이 구운황치즈볼 로슈",
    "크라운": "빅콘 키커바 산도 그레이스 하임 콘칲 콘칩 빅파이 카라멜콘 쿠크다스 뽀또 어썸 디샤 마이쮸 죠리퐁 메이플콘 새콤달콤 미니쉘 참쌀",
    "롯데웰푸드": "칸쵸 빼빼로 마가렛트 몽쉘 카스타드 찰떡파이 빈츠 씨리얼 꼬깔콘 가나쇼콜라 에이비씨 도리토스 크런키",
    "오리온": "꼬북칩 마켓오 닥터유 조청쌀팝 고래밥 포카칩 스윙칩 오징어땅콩 촉촉한초코칩 초코송이 비쵸비",
    "농심": "오징어집 닭다리너겟 바나나킥 고구마깡 새우깡 감자깡 포테토칩 빵부장 양파링 꿀꽈배기",
    "삼립": "누네띠네 보름달 호떡에빠진",
    "빙그레": "꽃게랑 쟈키쟈키 삼겹살칩",
    "오뚜기": "뿌셔뿌셔",
}
BRAND = {b: m for m, names in BRANDS.items() for b in names.split()}
KNOWN = {*BRANDS, *MAKERS, "라라스윗", "모모즈랩", "모리나가", "성수310", "널담", "하겐다즈", "초판제과", "비달", "조이", "그릭타임"}

ICE = r"아이스크림|모나카|쫀득바|미니컵|파인트|소르베|아이스바|파리파리샌드|밀크콘|인절미바|바밤바|빵또아|끌레도르"
SNACK = (r"과자|칩|깡$|스낵|쿠키|비스킷|비스켓|크래커|웨하스|초콜릿|초콜렛|초코볼|초코바|젤리|구미|사탕|캔디|캐러멜|"
         r"팝콘|팝콩|프로틴팝|감자스틱|고구마스틱|쌀팝|초코파이|전병|강정|약과|솜사탕|사우어|밀카|하리보")
SWEET = (r"케이크|케익|모찌|찹쌀떡|찹쌀롤|찰떡|롤$|빵|브레드|도넛|타르트|푸딩|카스테라|마카롱|크루아상|크로와상|딸기샌드|크림샌드|두바이샌드|"
         r"티라미수|호떡|베이글|파운드|브라우니|데니쉬|설기|맘모스|소보로|소보루|에그타르트|휘낭시에|마들렌|크림슈|딸기슈")
GOODS = r"기획|키링|인형|선물|세트|박스|캘린더|피규어|다이어리|파우치|키트|굿즈|스마트톡"
OTHER = (r"김밥|버거|샌드위치|도시락|덮밥|비빔밥|[국술]밥|품은밥|정찬|라면|우동|칼국수|칼면|비빔면|짬뽕|파스타|사발면|누들|어묵|[국찌]탕|"
         r"어묵탕|탕수육|닭강정|샐러드|닭가슴살|닭안심|피자돈|소세지|소시지|프랑크|핫도그|만두|탕바오|눈꽃치즈|스테이크|플래터|카나페|"
         r"주스|커피(?!.*(비스킷|캔디))|콜라|사이다|하이볼|할맥|맥주|와인|샴페인|막걸리|라떼$|원컵|음료|에이드|"
         r"쿠폰|상품권|할인|혜택|행사|결제|배송|택배|정상가|증정|콤보|스파클링|"
         r"식빵|모닝롤|구운란|고기가득|야호빵|소세지호빵")

ACCOUNTS = {  # 계정: (페이지에 적을 이름, 글 읽는 방식, 파는 곳이나 회사)
    "gs25_official": ("GS25 인스타그램", "store", "GS25"),
    "emart24_official": ("이마트24 인스타그램", "store", "이마트24"),
    "7elevenkorea": ("세븐일레븐 인스타그램", "store", "세븐일레븐"),
    "cu_official": ("CU 인스타그램", "store", "CU"),
    "haitai_co": ("해태제과 인스타그램", "maker", "해태"),
    "crownsns": ("크라운제과 인스타그램", "maker", "크라운"),
    "lottewellfood": ("롯데웰푸드 인스타그램", "maker", "롯데웰푸드"),
    "orion_world": ("오리온 인스타그램", "maker", "오리온"),
    "yumjji_": ("욤찌 인스타그램", "yumjji", None),
    "golmoks_daejang": ("골목대장 인스타그램", "golmok", None),
}


def tidy(s):
    """이모지와 꾸밈 글자, 앞뒤 기호를 지운다."""
    s = re.sub(r"[\U0001F000-\U0001FAFF\u2190-\u2BFF\u3164\u2800\uFE0F\u200b-\u200d]", " ", s)
    return re.sub(r"\s+", " ", s).strip(" -~!?.,:;|/*'\"‘’“”❝❞•ㆍ·")


def key(name):
    return norm(name).replace("big", "빅")


def brand(name):
    """이름에 든 상품군. 두 글자짜리는 다른 낱말 속에 우연히 들어가기 쉬워 맨 앞에 있을 때만 본다. '하임'은 뒤에 붙는다."""
    flat = re.sub(r"\s", "", name)
    return max((b for b in BRAND if b in flat and (len(b) > 2 or b == "하임" or re.match(f"[A-Za-z]?{b}", flat))),
               key=len, default=None)


def owner(name):
    """상품군 이름으로 시작할 때만 회사를 적는다. '고구마깡'처럼 다른 회사도 쓰는 말이 뒤에 붙은 것은 모르는 것으로 둔다."""
    b = brand(name)
    return BRAND[b] if b and (b == "하임" or re.match(f"[A-Za-z]?{b}", re.sub(r"\s", "", name))) else None


def kind(name):
    """과자, 디저트, 아이스크림 가운데 무엇인지. 확실하지 않으면 None."""
    flat = re.sub(r"\s", "", name)
    drink = re.search(r"\d+m?l$", flat, re.I)
    bare = re.sub(r"\d+(\.\d+)?(kg|g|ml|l|입|개입|p)$", "", flat, flags=re.I)
    if re.search(ICE, bare) or drink and re.search(r"샌드|콘$|바$|컵$", bare):
        return "아이스크림"
    if brand(bare) and not re.search(r"호빵", bare) and not re.search(GOODS, bare):
        return "디저트" if "보름달" in bare else "과자"
    if drink or re.search(OTHER, bare) or re.search(GOODS, bare):
        return None
    return "과자" if re.search(SNACK, bare) else "디저트" if re.search(SWEET, bare) else None


def split(raw):
    """'크라운)빅콘레드벨벳56G' 나 '[삼립] 꿀고구마보름달' 을 (회사, 이름) 으로 나눈다."""
    raw = tidy(raw)
    m = re.match(r"([^\s()\[\]]{1,10})\)\s*(.+)", raw) or re.match(r"\[([^\]]+)\]\s*(.+)", raw)
    who, name = (m[1].strip(), m[2]) if m else (None, raw)
    if not m and " " in name and name.split()[0] in KNOWN:
        who, name = name.split(" ", 1)
    name = re.sub(r"\([^)]*(?:\d|한정|출시|단독|랜덤|개입)[^)]*\)", "", name).replace("(", " ").replace(")", " ")
    name = tidy(re.sub(r"\s*\d+(\.\d+)?\s*(kg|g|ml|l|입|개입|p)\s*$", "", name, flags=re.I))
    maker = MAKERS.get(who, who) if who in KNOWN else owner(name)
    return maker, name


def spaced(name, words):
    """붙여 쓴 이름을 글 안에 띄어 쓴 표기가 있으면 그대로 따른다. 없으면 상품군 뒤만 띄운다."""
    flat = re.sub(r"\s", "", name)
    found = re.findall(r"[ &]{0,3}".join(map(re.escape, flat)), words)
    best = max([name, *found], key=lambda s: s.count(" "))
    b = brand(name)
    if " " not in best and b and best.startswith(b) and len(best) > len(b) + 1:
        best = f"{b} {best[len(b):]}"
    return re.sub(r"\s+", " ", re.sub(r"\s+맛$", "맛", best))


def day(post):
    return dt.datetime.fromisoformat(post["timestamp"].replace("+0000", "+00:00")).astimezone(KST).date()


def release(line, posted):
    """줄 안에 '12/23 출시' 처럼 적힌 날."""
    m = re.search(r"(\d{1,2})/(\d{1,2})\s*(?:점포\s*)?(?:출시|NEW)", line)
    if not m:
        return None
    try:
        near = [dt.date(posted.year + n, int(m[1]), int(m[2])) for n in (-1, 0, 1)]
    except ValueError:
        return None
    return min(near, key=lambda d: abs(d - posted))


def found(raw, words, posted, line="", stores=(), exclusive=False, price=None, category=None, maker=None):
    who, name = split(raw)
    category = category or kind(re.sub(r"^[^\s()\[\]]{1,10}\)|^\[[^\]]+\]", "", tidy(raw)))
    if not category or not 3 <= len(key(name)) <= 30:
        return None
    out = {"name": spaced(name, words), "category": category, "stores": [s for s in STORES if s in stores],
           "date": posted.isoformat(), "date_type": "소개"}
    if who or maker:
        out["maker"] = who or maker
    if price:
        out["price"] = price
    if exclusive and len(out["stores"]) == 1:
        out["exclusive"] = True
    on = release(line, posted)
    if on:
        out |= {"date": on.isoformat(), "date_type": "출시"}
    return out


def store(words, posted, where):
    """편의점 글. 주마다 올리는 신상 목록의 📍 줄과, 이름 뒤에 가격이 붙은 줄을 읽는다."""
    out = []
    album = re.search(r"신상 앨범|주차 이마트24 신상", words)
    only = re.search(r"오직 CU에서만|단독", words) if where == "CU" else None
    new = album or re.search(r"신상|신제품|신메뉴|출시|\bNEW\b|새로\s*나|새롭게", words, re.I)
    for line in words.split("\n"):
        if album and "📍" in line:
            raw, _, tail = line.split("📍")[1].partition(" / ")
            for one in raw.split("/") if re.search(r"\w/\w", raw) else [raw]:
                out.append(found(one, words, posted, line, [where], bool(re.search(r"Only\s*24", tail))))
        elif not re.search(r"→|->|할인|이상|상품권|예약|전체|당첨|캔에|캔당", re.sub(r"\(.*?\)", "", line)):
            m = re.match(r"\W*(.+?)\s*[:❚(\-🏷\uFE0F]*\s*(\d{1,3}(?:,\d{3})+)\s*원", line.strip())
            price = int(m[2].replace(",", "")) if m else 0
            if m and price <= TOO_DEAR:
                raw = line.strip()[m.start(1):m.end(1)]
                out.append(found(raw, words, posted, line, [where], bool(only) or f"{where} 단독" in line, price))
    return out if new else [{**g, "weak": True} for g in out if g]


GENERIC = r"신상|신제품|이벤트|협찬|체험단|출시|제과|추천|스타그램|세일|캘린더|한정|콜라보|에디션$"


def maker(words, posted, who):
    """과자 회사 글. 새로 나왔다고 적힌 글에서, 우리가 아는 상품군 이름이 든 해시태그와 문구만 쓴다."""
    head = "\n".join(words.split("\n")[:12])
    if not re.search(r"#?NEW\b|신제품|출시|신상|나왔", head) or "리뉴얼" in words:
        return []
    mine = [b for b in BRAND if BRAND[b] == who]
    tags = [re.sub(r"^(크라운|해태|롯데|오리온)(?=.)", "", t) for t in re.findall(r"#([^\s#]+)", words)]
    names = [t for t in tags if any(b in t and len(t) > len(b) for b in mine) and not re.search(GENERIC, t)]
    plain = re.sub(r"\s", "", re.sub(r"#\S+", "", words))
    names = [t for n, t in enumerate(names) if n == 0 or t in plain]  # 뒤쪽 해시태그에는 전부터 팔던 상품도 붙는다
    names += [f"{a} {b}" for a, b in re.findall(r"#NEW\s+#(\S+)\s+#(\S+)", words) if a in mine and brand(b) != a]
    for b in mine:
        for line in head.split("\n"):
            m = re.search(rf"((?:찍먹 )?[^\s“❝【‘#]*{b}[^\n!?,“❞】’#]*?)(?:이|가)?\s*(?:나왔|출시|등장|신상선발대)", tidy(line))
            if m and not re.search(r"(?:로|의|에|을|를|은|는|에서|with)(?: |$)| 재$", m[1]) and (len(re.sub(r"\s", "", m[1])) > len(b) or "선발대" in line):
                names.append(re.sub(r"\s*신제품$", "", m[1]))
    names = [n for n in names if re.sub(r"\s", "", n) not in mine or "선발대" in head]
    full = {key(n): n for n in names}
    keep = [n for k, n in full.items() if not any(k != o and k in o for o in full)]
    return [found(n, words, posted, maker=who) for n in keep]


PLACES = {"CU": r"CU|씨유", "GS25": r"GS\s*25", "세븐일레븐": r"세븐\s*일레븐", "이마트24": r"이마트\s*24",
          "마트·온라인": r"이마트(?!\s*24)|롯데마트|홈플러스|코스트코|다이소|올리브영|온라인|쿠팡"}


def places(s):
    return [k for k, r in PLACES.items() if re.search(r, s)]


def yumjji(words, posted, _):
    """'#상품이름 / 🌱산 곳 / 🌱가격 / 이마트에서 구입한 해태 신상 스낵 ...' 모양."""
    m = re.search(r"구[입매]한\s+(?:(\S+)\s+)?신상\s*(스낵|과자|젤리|초콜릿|사탕|빵|디저트|아이스크림)", words)
    tags = re.findall(r"#([^\s#]+)", words.split("🌱")[0])
    if not m or len(tags) != 1:
        return []
    marks = re.findall(r"🌱([^\n🌱]+)", words)
    price = next((int(p[1].replace(",", "")) for s in marks if (p := re.fullmatch(r"\s*([\d,]+)원\s*", s))), None)
    category = {"빵": "디저트", "디저트": "디저트", "아이스크림": "아이스크림"}.get(m[2], "과자")
    who = MAKERS.get(m[1], m[1]) if m[1] in KNOWN else None
    return [found(tags[0], words, posted, stores=places(marks[0] if marks else ""), price=price, category=category, maker=who)]


def golmok(words, posted, _):
    """'제목 / 새로나온 신상과자 / #상품이름 / 설명' 모양."""
    m = re.search(r"새로\S*\s+(신상과자|신상젤리|신상아이스크림|(?:편의점|CU|GS25|세븐일레븐)신상)\s*\n\s*#?([^\n#]+)", words)
    if not m:
        return []
    names = [m[2]]
    if re.search(r"(신상|신메뉴)\s*$", m[2]):  # 여러 상품을 묶은 글은 뒤쪽 해시태그에 이름이 있다
        names = [t for t in re.findall(r"#([^\s#]+)", words) if (b := brand(t)) and t.startswith(b) and len(t) > len(b) + 1]
    category = {"신상과자": "과자", "신상젤리": "과자", "신상아이스크림": "아이스크림"}.get(m[1])
    where = [s for s in places(words) if s != "마트·온라인"]
    return [found(n, words, posted, stores=where, category=category, exclusive="단독" in words) for n in names]


READ = {"store": store, "maker": maker, "yumjji": yumjji, "golmok": golmok}


def pick(account, post):
    """글 하나에서 상품들을 골라낸다."""
    label, how, arg = ACCOUNTS[account]
    got = [g for g in READ[how](post.get("caption") or "", day(post), arg) if g]
    out = {}
    for g in got:
        out.setdefault(key(g["name"]), g)
    for g in out.values():
        g["feature"] = f"{label}에서 소개한 {g['category']}"
        g["sources"] = [{"name": label, "url": post["permalink"]}]
    return list(out.values())


def twin(new, old, loose=False):
    """이름을 조금 다르게 적었을 뿐 같은 상품인지. loose 는 편의점 홈페이지의 이름과 맞춰 볼 때만 쓴다.
    같은 계정에는 값이 같고 맛만 다른 상품이 나란히 올라오므로 비슷한 이름을 같다고 보면 안 된다."""
    if new.get("maker") and old.get("maker") and new["maker"] != old["maker"]:
        return False
    mine, theirs = [{key(n) for n in [p["name"], *p.get("aliases", [])]} - {""} for p in (new, old)]
    if same(new, old) or mine & theirs:
        return True
    shared = set(new["stores"]) & set(old["stores"]) and new.get("price") and new.get("price") == old.get("price")
    for a in mine:
        for b in theirs:
            short, long = sorted((a, b), key=len)
            if len(short) >= 6 and long.endswith(short):  # 앞에 이름난 사람이나 상표만 더 붙은 것
                return True
            x, y = [{s[i:i + 2] for i in range(len(s) - 1)} for s in (a, b)]
            if loose and shared and short not in long and len(x & y) >= max(4, 0.7 * min(len(x), len(y))):
                return True
    return False


def update(box, posts, today=TODAY):
    """읽은 글(posts 는 {계정: 글 목록})을 box 에 반영한다. 지워진 글에서 온 것은 함께 지운다."""
    items, hidden = box["products"], set(box.get("hidden", []))
    alive = {a: {p["permalink"] for p in got} for a, got in posts.items()}
    oldest = {a: min(map(day, got)).isoformat() for a, got in posts.items() if got}
    labels = {ACCOUNTS[a][0]: a for a in ACCOUNTS}

    def stays(s):
        a = labels.get(s["name"])
        if not a or s["url"] in hidden:  # 읽지 않기로 한 계정이나 지워 달라고 한 글
            return False
        return a not in oldest or s["posted"] <= oldest[a] or s["url"] in alive[a]

    for p in items:
        p["sources"] = [s for s in p["sources"] if stays(s)]
    items[:] = [p for p in items if p["sources"]]
    fresh = [(day(post), a, post) for a, got in posts.items() for post in got
             if (today - day(post)).days <= DAYS and post["permalink"] not in hidden]
    told, quiet = set(), set()  # 새로 나왔다는 말이 있는 글에서 본 상품과, 그런 말이 없는 글에서 본 상품
    for posted, a, post in sorted(fresh, key=lambda f: (f[0], f[2]["permalink"])):
        for new in pick(a, post):
            new["sources"][0]["posted"] = posted.isoformat()
            weak = new.pop("weak", False)
            old = next((p for p in items if twin(new, p)), None)
            if old:
                absorb(old, new)
                a, b = key(new["name"]), key(old["name"])
                if a == b and new["name"].count(" ") > old["name"].count(" ") or a != b and b.endswith(a):
                    old["name"] = new["name"]
                old["aliases"] = [n for n in old["aliases"] if n != old["name"]]
            else:
                new = {"id": f"p{box['next']:04d}", "first_seen": today.isoformat(), "aliases": [], "barcodes": [], "images": [], **new}
                box["next"] += 1
                items.append(new)
            (quiet if weak else told).add((old or new)["id"])
    for p in items:
        if p["first_seen"] >= SINCE and p["id"] in told | quiet and p.get("weak") is not False:
            p["weak"] = p["id"] not in told  # 한 번이라도 새로 나왔다고 했으면 그 글이 밀려난 뒤에도 그대로 둔다
    return box


def merged(products, items):
    """페이지에 보여 줄 목록. 두 목록에 다 있는 상품은 하나로 만든다. 받은 목록은 고치지 않는다."""
    out = copy.deepcopy(products)
    base = list(out)
    for i in copy.deepcopy(items):
        sold = i.pop("sold", [])
        i["sources"] = [{k: s[k] for k in ("name", "url")} for s in i["sources"]]
        if i.get("photo") and "shot" in i:
            i["photo_by"] = next(s["name"] for s in i["sources"] if s["url"] == i["shot"]["url"])
        p = next((p for p in base if key(p["name"]) == key(i["name"]) and twin(i, p, True)), None) \
            or next((p for p in base if twin(i, p, True)), None)
        if p:
            absorb(p, i)
            if i.get("photo") and not p.get("photo"):
                p |= {k: i[k] for k in ("photo", "photo_by") if k in i}
        else:
            near = next((p["name"] for p in base if similar(i, p)), None)
            if near:
                i["maybe_same"] = near
            out.append(i)
        for s in sold:  # 편의점 목록에서 이름이 똑같은 상품을 찾은 곳 (shelved)
            absorb(p or i, {"stores": [s["store"]], "sources": [{"name": s["store"], "url": s["url"]}]})
            (p or i).setdefault("listed", {}).setdefault(s["store"], s["title"])
    return out


EXACT = 5  # 이보다 짧은 이름은 흔한 말이라 이름만으로 같다고 보지 않는다


def shelved(items, shelves):
    """편의점 목록(shelves 는 {편의점: 상품 목록})에 이름이 똑같은 상품이 있으면 sold 에 적는다. merged 가 파는 곳에 더한다.
    인스타그램에서 본 이름은 밖으로 보내지 않기로 해서 Gemini 에게 묻지 않고, 받아 둔 목록과 여기서만 맞춘다."""
    log = []
    for store, shelf in shelves.items():
        named = {}
        for i in shelf:
            named.setdefault(norm(i["title"]), i)
        for p in items:
            if "," in p["name"] or p["name"].endswith("종") or any(s["store"] == store for s in p.get("sold", [])):
                continue  # 여러 상품을 묶은 이름은 그중 하나와만 같다
            i = next((named[n] for n in sorted(names(p)) if len(n) >= EXACT and n in named), None)
            if i:
                p.setdefault("sold", []).append({"store": store, "title": i["title"], "url": i["url"]})
                log.append(f"이름이 같음: {p['id']} {p['name']} = {store} {i['title']}")
    return log


def keep_marks(products, items):
    """인스타그램에서 먼저 보여 준 상품이 다른 곳에서도 나오면, 관심 표시와 후기가 이어지도록 먼저 쓰던 번호로 보여 준다."""
    for i in items:
        p = next((p for p in products if twin(i, p, True)), None)
        if p and p["first_seen"] > i["first_seen"]:
            p.setdefault("shown_as", i["id"])


class Refused(Exception):
    """메타가 접속 열쇠를 받아 주지 않음."""


def page(account, user, token, after=None):
    """계정 하나의 글 한 쪽과 다음 쪽 표시. 오류에 주소나 열쇠가 섞이지 않게 번호만 옮긴다."""
    skip = f".after({after})" if after else ""
    q = urllib.parse.urlencode({"fields": f"business_discovery.username({account})"
                                          f"{{media{skip}.limit({POSTS}){{{MEDIA}}}}}", "access_token": token})
    try:
        with urllib.request.urlopen(f"{API}{user}?{q}", timeout=30) as r:
            media = json.load(r)["business_discovery"].get("media", {})
            return media.get("data", []), media.get("paging", {}).get("cursors", {}).get("after")
    except urllib.error.HTTPError as e:
        try:
            code = json.loads(e.read(4000))["error"]["code"]
        except (ValueError, KeyError, TypeError):
            code = None
        if code in (102, 190):
            raise Refused from None
        raise RuntimeError(f"HTTP {e.code}, 메타 오류 번호 {code}") from None
    except (OSError, ValueError, KeyError) as e:
        raise RuntimeError(type(e).__name__) from None


def read(account, user, token):
    """계정 하나의 최근 글."""
    return page(account, user, token)[0]


def older(links, accounts, user, token):
    """최근 글에 없는 글을 몇 쪽 더 넘겨 찾는다. 사진 주소를 새로 받을 때만 쓴다."""
    out = {}
    for a, want in accounts.items():
        want, after = want & links, None
        try:
            for n in range(PAGES):
                if not want - set(out):
                    break
                got, after = page(a, user, token, after)
                out |= {p["permalink"]: p for p in got if p["permalink"] in want}
                if not after:
                    break
        except (Refused, RuntimeError) as e:
            print(f"{a} 의 지난 글을 읽지 못함: {type(e).__name__}")
    return out


def add_photos(items, products, posts, user, token):
    """상품에 인스타그램 사진 주소를 적는다."""
    label = {v[0]: a for a, v in ACCOUNTS.items()}
    owner_of = {s["url"]: label[s["name"]] for p in items for s in p["sources"] if s["name"] in label}
    mine = {a: {u for u, o in owner_of.items() if o == a} for a in posts}
    return fill(items, {p["permalink"]: p for got in posts.values() for p in got},
                {u: ACCOUNTS[a][1] for u, a in owner_of.items()},
                lambda i: any(p.get("photo") and twin(i, p, True) for p in products),
                lambda links: older(links, mine, user, token))


def main():
    token, user = os.environ.get("IG_TOKEN"), os.environ.get("IG_USER_ID")
    if not token or not user:
        print("인스타그램 접속 열쇠(IG_TOKEN)나 계정 번호(IG_USER_ID)가 없어 건너뜁니다.")
        return 0
    posts, failed, why = {}, [], None
    for account in ACCOUNTS:
        try:
            posts[account] = read(account, user, token)
        except Refused:
            why = "접속 열쇠가 만료되었거나 취소됨. 새 열쇠를 저장소 설정의 IG_TOKEN 에 넣어야 함"
            break
        except RuntimeError as e:
            failed.append(f"{account} ({e})")
    if failed:
        print("::warning::읽지 못한 인스타그램 계정:", ", ".join(failed))
    if not why and not any(posts.values()):
        why = "계정을 하나도 읽지 못함"
    status, now = load("status.json", {}), dt.datetime.now(KST).isoformat(timespec="minutes")
    if why:
        print("::warning::인스타그램:", why)
        status["인스타그램"] = {"ok": False, "checked": now, "last_ok": status.get("인스타그램", {}).get("last_ok"), "error": why}
    else:
        box, products = load("insta.json", {"next": FIRST_ID, "hidden": [], "products": []}), load("products.json", [])
        before = box["next"]
        update(box, posts)
        keep_marks(products, box["products"])
        shots = add_photos(box["products"], products, posts, user, token)
        shelves = CACHE / "shelves.json"  # match.py 가 조금 전에 받아 둔 편의점 목록
        for line in shelved(box["products"], json.loads(shelves.read_text("utf-8")) if shelves.exists() else {}):
            print(line)
        save("insta.json", box)
        save("products.json", products)
        status["인스타그램"] = {"ok": True, "checked": now, "last_ok": now, "found": len(box["products"]), "new": box["next"] - before}
        print(f"인스타그램 계정 {len(posts)}곳, 새 상품 {box['next'] - before}, 전체 {len(box['products'])}, 새로 찾은 사진 {shots}")
    save("status.json", status)
    return 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        last = load("status.json", {}).get("인스타그램", {"ok": True})
        sys.exit(None if last["ok"] else f"인스타그램을 읽지 못했습니다: {last['error']}")
    sys.exit(main())
