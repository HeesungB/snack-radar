"""이미 답을 아는 글을 Gemini 에게 다시 판단하게 하고, 지금 목록과 비교한다. 파일은 바꾸지 않는다."""
import concurrent.futures as cf
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import judge  # noqa: E402
import photos  # noqa: E402
from apply import norm, similar  # noqa: E402
from collect import CACHE, SOURCES, load  # noqa: E402

start = time.time()
with cf.ThreadPoolExecutor(9) as ex:
    jobs = {n: ex.submit(fn, {}) for n, fn in SOURCES.items()}
    items = []
    for n, job in jobs.items():
        try:
            items += job.result()
        except Exception as e:
            print("못 읽은 곳:", n, str(e)[:120])
print("모은 글", len(items), f"{time.time() - start:.0f}초")

known = load("products.json", [])


def answer(i):
    """지금 목록에서 이 글이 들어간 상품을 찾는다."""
    if i["source"] in ("세븐일레븐", "GS리테일 보도자료"):  # 모든 글의 주소가 같아 이름으로 찾는다
        return [p for p in known if any(s["name"] == i["source"] for s in p["sources"])
                and (i["title"] in p.get("aliases", []) or norm(i["title"]) == norm(p["name"]))]
    return [p for p in known if any(s["url"] == i["url"] for s in p["sources"])]


# 여러 곳에 함께 나온 상품(중복 거르기 시험)을 먼저 담고, 나머지는 고르게 섞는다
multi = [i for i in items if any(len(p["sources"]) > 1 for p in answer(i))][:50]
rest = [i for i in items if i not in multi]
pick = multi + rest[::max(1, len(rest) // 30)][:30]
pick.sort(key=lambda i: items.index(i))
pick = pick[:int(os.environ.get("TRIAL_LIMIT") or len(pick))]
print("시험할 글", len(pick), "(여러 곳에 나온 상품의 글", len(multi), ")")

products, seen = [], {}
for n in range(0, len(pick), judge.BATCH):
    t = time.time()
    log, left = judge.judge(pick[n:n + judge.BATCH], products, seen)
    print(log, "미룬 것:", left, f"{time.time() - t:.0f}초", flush=True)

ok, wrong, split = 0, [], 0
where = {}
for i in pick:
    a = answer(i)
    b = [p for p in products if any(s["url"] == i["url"] and s["name"] == i["source"] for s in p["sources"])
         and (i["source"] not in ("세븐일레븐",) or i["title"] in p.get("aliases", []) or norm(i["title"]) == norm(p["name"]))]
    if i["source"] == "GS리테일 보도자료":
        continue
    good = bool(a) == bool(b)
    ok += good
    if not good:
        wrong.append(f"{i['source']} {i['title'][:50]} | 지금: {[x['name'] for x in a] or '안 담음'} | Gemini: {[x['name'] for x in b] or '안 담음'}")
    for x in a:
        where.setdefault(x["id"], set()).update(y["id"] for y in b)
print(f"\n담을지 말지: 같은 판단 {ok}, 다른 판단 {len(wrong)}")
print("\n".join(wrong))
name = {p["id"]: p["name"] for p in [*known]}
mine = {p["id"]: p["name"] for p in products}
print("\n하나여야 하는데 나뉜 상품:", [(name[k], [mine[v] for v in vs]) for k, vs in where.items() if len(vs) > 1] or "없음")
back = {}
for k, vs in where.items():
    for v in vs:
        back.setdefault(v, set()).add(k)
print("다른데 합쳐진 상품:", [(mine[v], [name[k] for k in ks]) for v, ks in back.items() if len(ks) > 1] or "없음")
print("\nGemini 가 담은 상품", len(products))
for p in products:
    print("-", p["name"], "|", p.get("maker"), "|", p["category"], "|", ",".join(p["stores"]), "|", p["date"], p["date_type"],
          "|", p.get("price"), "|", p["feature"])

print("\n사진 확인: 맞는 사진과 일부러 바꾼 사진")
CACHE.mkdir(exist_ok=True)
good = [p for p in known if p.get("photo", "").startswith("https://") and not p["photo"].startswith(photos.NO_FETCH)]
good = good[::max(1, len(good) // 4)][:4]
for n, p in enumerate(good):
    for label, src in (("맞는 사진", p), ("바꾼 사진", good[(n + 1) % len(good)])):
        try:
            if not photos.usable(src["photo"], p["id"]):
                print(p["name"], label, "사진을 쓸 수 없음")
                continue
            print(p["name"], "|", label, "|", judge.look_at(p))
        except Exception as e:
            print(p["name"], "|", label, "| 실패", str(e)[:150])
print(f"전체 {time.time() - start:.0f}초")
