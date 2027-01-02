#!/usr/bin/env python3
"""새로 나온 상품이라는 근거가 약한 것은 페이지에 올리지 않고, 저장소 주인에게 이슈로 물어본다.

편의점 홈페이지의 상품 목록에는 전부터 팔던 상품도 섞여 올라온다. 2027-01-01 에 세븐일레븐 신상품 목록으로
구구콘, 엔초바 같은 상품이 한꺼번에 들어왔다. 그래서 목록에만 있고 다른 근거가 없는 상품은 기다리게 한다.
인스타그램 편의점 계정의 글 가운데 새로 나왔다는 말 없이 값만 적힌 글에서 온 상품도 같다.

상품의 fresh 칸
  없음   근거가 있어서 바로 올린 상품, 또는 이 규칙을 쓰기 전에 담은 상품
  wait   근거가 약해 주인의 답을 기다리는 상품. 페이지에 올리지 않는다
  old    CU 에 오래전에 등록되었거나 Gemini 가 오래된 상품이라고 본 상품. 까닭은 fresh_why 에 적는다
  yes    주인이 신상이라고 답한 상품
  no     주인이 신상이 아니라고 답한 상품

python fresh.py            주인의 답글을 읽어 반영하고, 근거가 약한 상품을 가려낸다 (파일만 고친다)
python fresh.py --report   바뀐 내용을 올린 뒤에 부른다. 새로 기다리게 된 상품을 이슈로 알리고, 열려 있는 이슈의 글을 고친다
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request

from collect import load, save
from insta import SINCE, merged, twin

HIDDEN = ("wait", "old", "no")  # 페이지에 올리지 않는 상품
LISTS = ("CU", "세븐일레븐", "이마트24")  # 편의점 상품 목록에서 온 출처. 목록에 있다는 것만으로는 신상인지 모른다
GAP = 10000  # CU 가 상품에 차례로 매기는 번호가 요즘 신상보다 이만큼 낮으면 오래된 상품이다. 12월 신상은 28153~29121 이었다
ROWS = 60  # 이슈 하나에 적는 상품 수
MARK = "<!-- snack-radar-fresh"
TITLE = "신상 확인"
BOT = "github-actions[bot]"
WORDS = {"wait": "기다림", "old": "오래된 상품이라 뺌", "yes": "신상 (올림)", "no": "신상 아님 (올리지 않음)", None: "근거가 생겨 올림"}


def cu_number(p):
    return next((int(m[1]) for s in p["sources"] if s["name"] == "CU" and (m := re.search(r"gdIdx=(\d+)", s["url"]))), None)


def newest(seen):
    """CU 가 NEW 표시를 붙여 올린 상품 가운데 가장 큰 번호."""
    return max((int(k[3:]) for k in seen if re.fullmatch(r"CU:\d+", k)), default=0)


def proof(p, seen):
    """새로 나온 상품이라는 근거. 없으면 빈 글자."""
    if p.get("date_type") in ("출시", "소개"):
        return "출시일이나 보도자료 날짜가 있음"
    for s in p["sources"]:
        if s["name"] not in LISTS:
            return f"{s['name']}에서 소개함"
    return marked_new(p, seen)


def marked_new(p, seen):
    return "CU 가 NEW 표시를 붙임" if f"CU:{cu_number(p)}" in seen else ""


def aged(p, seen):
    """오래전부터 팔던 상품이라는 근거. 없으면 빈 글자."""
    n, top = cu_number(p), newest(seen)
    if n and top - n > GAP:
        return f"CU 등록 번호가 {n}번 (요즘 신상은 {top}번 근처)"
    return f"Gemini 의견: {p['old_hint']}" if p.get("old_hint") else ""


def sort_out(products, items, seen, since=SINCE):
    """근거가 약한 상품에 fresh 를 적는다. items 는 인스타그램 쪽 상품이다.
    새로 나왔다는 말이 있는 글에서 온 것(weak 가 아닌 것)은 근거로 보고, 값만 적힌 글에서 온 것(weak)은 근거로 보지 않는다."""
    strong = {p["id"]: p for p in merged(products, [i for i in items if not i.get("weak")])}
    cards = {p["id"]: p for p in merged(products, items)}
    log = []

    def mark(p, ok, why):
        before, after = p.get("fresh"), None if ok else "old" if why else "wait"
        p.pop("fresh", None)
        p.pop("fresh_why", None)
        if after:
            p["fresh"] = after
        if after == "old":
            p["fresh_why"] = why
        if after != before:
            log.append(f"{p['id']} {p['name']}: {WORDS[after]}" + (f" ({why})" if after == "old" else ""))

    for p in products:
        if p["first_seen"] < since or p.get("fresh") in ("yes", "no"):  # 주인이 정한 것은 다시 따지지 않는다
            continue
        told = next((i["fresh"] for i in items if i.get("fresh") in ("yes", "no") and twin(i, p, True)), None)
        if told:  # 인스타그램에서 먼저 나왔을 때 주인이 이미 정했다
            p.pop("fresh_why", None)
            p["fresh"] = told
            log.append(f"{p['id']} {p['name']}: {WORDS[told]}")
        else:
            mark(p, proof(strong[p["id"]], seen), aged(p, seen))
    for i in items:
        if i["first_seen"] < since or i.get("fresh") in ("yes", "no"):
            continue
        card = cards.get(i["id"])  # 없으면 products 의 상품과 한 카드로 묶였다. 그때는 그 상품에서 따진다
        mark(i, not i.get("weak") or not card or marked_new(card, seen), card and aged(card, seen))
    return log


def listed(body):
    """이슈 글에 숨겨 둔 {번호: 상품 번호}."""
    m = re.search(re.escape(MARK) + r" (\{.*?\}) -->", body or "")
    try:
        return {int(k): v for k, v in json.loads(m[1]).items()} if m else {}
    except ValueError:
        return {}


NO = r"신상(?:이|은|이라고)?\s*(?:아님|아니|아닌|아냐)|아님|아니|아닌|아냐|올리지|빼|내려|내림"
YES = r"신상|맞아|맞음|올려|올림"
TOKEN = re.compile(rf"(?P<but>빼고|제외)|(?P<no>{NO})|(?P<yes>{YES})|(?P<all>전부|모두|전체)|(?P<rest>나머지)"
                   r"|(?<![\w.])(?P<a>\d+)(?:번|(?=\W|$|[은는도만이가을를과와]))(?:\s*[-~]\s*(?P<b>\d+)(?:번|(?=\W|$|[은는도만이가을를과와])))?")  # '8입' 처럼 이름에 든 수는 읽지 않는다


def answers(text, numbers, waiting, ids=None):
    """답글 하나에서 {번호: "yes" 또는 "no"} 를 읽는다. 물음과 인용한 줄, 뜻을 알 수 없는 줄은 읽지 않는다.
    numbers 는 그 이슈에 있는 번호, waiting 은 아직 기다리는 번호, ids 는 {상품 번호: 번호}."""
    picked, bulk, spared = {}, [], set()
    for line in text.splitlines():
        if "?" in line or line.lstrip().startswith(">"):
            continue
        for pid, n in (ids or {}).items():
            line = re.sub(rf"(?<!\w){pid}(?!\d)", f" {n} ", line)
        line = re.sub(r"(신상|아님)(?=\d)", r"\1 ", line)
        # '신상 1 3 아님 2' 처럼 말이 먼저인 줄과 '1 3은 신상, 2는 아님' 처럼 번호가 먼저인 줄을 모두 읽는다
        found = list(TOKEN.finditer(line))
        first = bool(found) and found[0].lastgroup in ("yes", "no")
        group, verdict = [], None

        def close():
            if verdict:
                picked.update({n: verdict for n in group if isinstance(n, int)})
                bulk.extend((g, verdict) for g in group if not isinstance(g, int))

        for m in found:
            word = m.lastgroup
            if word == "but":  # '3번 빼고 전부 신상' 에서 3번은 정하지 않은 채로 둔다
                spared.update(n for n in group if isinstance(n, int))
                group = []
            elif word in ("yes", "no"):
                if first:
                    close()
                    group, verdict = [], word
                else:
                    verdict = word
                    close()
                    group, verdict = [], None
            elif word in ("all", "rest"):
                group.append(word)
            else:
                a, b = int(m["a"]), int(m["b"] or m["a"])
                group += [n for n in sorted(numbers) if a <= n <= b]
        if first:
            close()
    out = {}
    for which, verdict in bulk:
        for n in numbers if which == "all" else waiting:
            if n not in picked and n not in spared:
                out[n] = verdict
    return out | picked


def decide(products, issues):
    """주인의 답글을 상품에 반영한다. issues 는 [{"body": 글, "comments": [{"author_association", "body"}]}].
    답글은 매번 처음부터 다시 읽으므로, 나중에 단 답글로 마음을 바꿀 수 있다."""
    by_id, before = {p["id"]: p for p in products}, {p["id"]: p.get("fresh") for p in products}
    for issue in issues:
        rows = {n: by_id[pid] for n, pid in listed(issue["body"]).items() if pid in by_id}
        ids = {p["id"]: n for n, p in rows.items()}
        for c in issue["comments"]:
            if c.get("author_association") != "OWNER":  # 누구나 답글을 달 수 있는 공개 저장소라서 주인의 답글만 읽는다
                continue
            waiting = [n for n, p in rows.items() if p.get("fresh") == "wait"]
            for n, verdict in answers(c.get("body") or "", set(rows), waiting, ids).items():
                rows[n]["fresh"] = verdict
                rows[n].pop("fresh_why", None)
    return [f"{p['id']} {p['name']}: {WORDS[p.get('fresh')]}" for p in products if p.get("fresh") != before[p["id"]]]


def note(p, seen):
    if p.get("fresh_why"):
        return p["fresh_why"]
    n = cu_number(p)
    where = ", ".join(dict.fromkeys(s["name"] for s in p["sources"]))
    return (f"{where} 글에 값만 적혀 있음" if p.get("weak") else f"{where} 상품 목록에만 있음") + (f". CU 등록 번호 {n}번 (요즘 신상은 {newest(seen)}번 근처)" if n else "")


def page(rows, seen):
    """이슈 글. rows 는 {번호: 상품}."""
    cell = lambda s: re.sub(r"[|\n\[\]<>@`]", " ", str(s)).strip()
    lines = []
    for n, p in sorted(rows.items()):
        links = ", ".join(f"[{cell(s.get('name') or s['store'])}]({s['url']})" for s in p["sources"] + p.get("sold", []))
        photo = p.get("photo") or p.get("browser_photo") or ""
        if photo.startswith("http") and "cdninstagram" not in photo:  # 인스타그램 사진 주소는 며칠 뒤 끊긴다
            links += f", [사진]({photo})"
        price = f"{p['price']:,}원" if p.get("price") else ""
        lines.append(f"| {n} | {cell(p['name'])} | {cell(p.get('maker', ''))} | {price} | {WORDS[p.get('fresh')]} | {links} | {cell(note(p, seen))} |")
    return f"""{MARK} {json.dumps({n: p["id"] for n, p in sorted(rows.items())})} -->
새로 나온 상품인지 근거가 약한 상품입니다. 페이지에 올리지 않고 기다리고 있습니다.

## 답하는 방법

이 글에 답글로 번호를 적어 주세요. 물음표가 있는 줄은 읽지 않습니다.

- `신상 1 3 5` 라고 적으면 1, 3, 5번을 페이지에 올립니다.
- `아님 2 4` 라고 적으면 2, 4번은 올리지 않습니다.
- `1 3은 신상, 나머지는 아님` 처럼 한 줄에 같이 적어도 됩니다.
- `6-9` 처럼 이어서 적을 수 있고, `전부 신상`, `전부 아님`, `나머지 신상`, `나머지 아님` 도 됩니다.
- 오래된 상품이라 프로그램이 뺀 것도 `신상 번호` 로 되살릴 수 있습니다.

저장소 주인이 쓴 답글만 읽습니다. 답글을 달면 몇 분 안에 반영하고, 모두 정해지면 이 글을 닫습니다. 닫힌 뒤에도 답글을 달아 바꿀 수 있습니다.

## 판단 기준

- 올리는 것: 새로 나온 상품, 전부터 있던 상품의 새 맛, 한정판, 다른 상표와 함께 만든 상품.
- 올리지 않는 것: 오래전부터 팔던 상품이 그대로 다시 목록에 올라온 것.
- 여기 올라온 까닭: 편의점 상품 목록에만 있고 출시일, 보도자료, NEW 표시, 다른 곳의 소개가 없습니다. 인스타그램에서 온 것은 새로 나왔다는 말 없이 값만 적힌 글에서 찾았습니다.

## 상품

| 번호 | 상품 | 회사 | 값 | 지금 | 링크 | 참고 |
|---|---|---|---|---|---|---|
""" + "\n".join(lines) + "\n"


def api(path, data=None, method=None):
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}{path}"
    req = urllib.request.Request(url, json.dumps(data).encode() if data is not None else None, method=method, headers={
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}", "Accept": "application/vnd.github+json", "User-Agent": "snack-radar"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def ours():
    """갱신 프로그램이 만든 신상 확인 이슈. 다른 사람이 같은 모양으로 만든 글은 읽지 않는다."""
    out = []
    for n in range(1, 11):
        got = api(f"/issues?state=all&per_page=100&page={n}")
        out += [i for i in got if "pull_request" not in i and i["user"]["login"] == BOT and MARK in (i.get("body") or "")]
        if len(got) < 100:
            break
    return out


def report(products, seen, every, api=api):
    """이슈(every)의 글을 지금 상태로 고치고 다 정해졌으면 닫는다. 아직 알리지 않은 상품은 새 이슈로 알린다."""
    by_id, log = {p["id"]: p for p in products}, []
    told = {pid for i in every for pid in listed(i["body"]).values()}
    for i in every:
        rows = {n: by_id[pid] for n, pid in listed(i["body"]).items() if pid in by_id}
        body = page(rows, seen)
        done = i["state"] == "open" and not any(p.get("fresh") == "wait" for p in rows.values())
        if done or i["state"] == "open" and body != i["body"]:
            api(f"/issues/{i['number']}", {"body": body, **({"state": "closed"} if done else {})}, "PATCH")
            log.append(f"이슈 {i['number']}번을 고침" + (", 다 정해져서 닫음" if done else ""))
    new = sorted((p for p in products if p.get("fresh") in ("wait", "old") and p["id"] not in told),
                 key=lambda p: (p["fresh"] != "wait", p["id"]))
    for n in range(0, len(new), ROWS):
        part = new[n:n + ROWS]
        waiting = sum(p["fresh"] == "wait" for p in part)
        if waiting:  # 프로그램이 뺀 것만 있으면 다음에 물어볼 것이 생겼을 때 함께 보여 준다
            made = api("/issues", {"title": f"{TITLE}: {waiting}개를 봐 주세요", "body": page(dict(enumerate(part, 1)), seen),
                                   "assignees": [os.environ.get("GITHUB_REPOSITORY_OWNER")]}, "POST")
            log.append(f"이슈 {made['number']}번을 만듦: 기다리는 상품 {waiting}개")
    return log


def main(args):
    products, box, seen = load("products.json", []), load("insta.json", {}), load("seen.json", {})
    items = box.get("products", [])
    both, issues, log = products + items, [], []
    online = os.environ.get("GH_TOKEN") and os.environ.get("GITHUB_REPOSITORY")
    try:
        issues = ours() if online else []
        if args[:1] == ["--report"]:
            log = report(both, seen, issues) if online else ["접속 열쇠가 없어 이슈를 건너뜀"]
        else:
            log = decide(both, [{**i, "comments": api(f"/issues/{i['number']}/comments?per_page=100")} for i in issues if i["comments"]])
    except OSError as e:  # 이슈를 다루지 못해도 갱신은 계속한다. 답글은 다음 갱신에서 다시 읽는다
        print(f"::warning::신상 확인 이슈를 다루지 못함: {str(e)[:150]}")
    if args[:1] != ["--report"]:
        log += sort_out(products, items, seen)
        save("products.json", products)
        if items:
            save("insta.json", box)
    for line in log:
        print(line)
    print(f"올리지 않는 상품 {sum(p.get('fresh') in HIDDEN for p in both)}개 (기다림 {sum(p.get('fresh') == 'wait' for p in both)})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
