"""이미 답을 아는 글을 Gemini 에게 다시 판단하게 하고, 지금 목록과 비교한다. 파일은 바꾸지 않는다."""
import concurrent.futures as cf
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import judge  # noqa: E402
from apply import similar  # noqa: E402
from collect import SOURCES, load  # noqa: E402

PICK = {"GS25": 10, "롯데웰푸드": 6, "빙그레": 6, "크라운": 6, "퍅미": 16, "코코펀": 10}
with cf.ThreadPoolExecutor(6) as ex:
    got = {n: ex.submit(SOURCES[n], {}) for n in PICK}
    items = [i for n, job in got.items() for i in job.result()[:PICK[n]]]
right = {}
for p in load("products.json", []):
    for s in p["sources"]:
        right.setdefault(s["url"], []).append(p)
products, seen, ok, wrong = [], {}, 0, []
for n in range(0, len(items), judge.BATCH):
    log, left = judge.judge(items[n:n + judge.BATCH], products, seen)
    print(log, "남은 것:", left)
mine = {s["url"]: p for p in products for s in p["sources"]}
for i in items:
    a, b = right.get(i["url"], []), mine.get(i["url"])
    if i["source"] == "GS리테일 보도자료":  # 모든 글의 주소가 같아 하나씩 비교할 수 없다
        continue
    good = (not a and not b) or bool(a and b and any(similar(x, b) or x["name"] in b["name"] for x in a))
    ok += good
    if not good:
        wrong.append(f"{i['title'][:50]} | 지금 목록: {[x['name'] for x in a] or '안 담음'} | Gemini: {b['name'] if b else '안 담음'}")
print(f"\n같은 판단 {ok}, 다른 판단 {len(wrong)}")
print("\n".join(wrong))
print("\nGemini 가 담은 상품")
for p in products:
    print("-", p["name"], "|", p.get("maker"), "|", p["category"], "|", p["stores"], "|", p["date"], p["date_type"],
          "|", p.get("price"), "|", p["feature"])
