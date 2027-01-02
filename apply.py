#!/usr/bin/env python3
"""data/decisions.json 의 판단을 data/products.json 에 반영한다.

decisions.json 은 목록이고, 한 칸이 상품 하나(또는 건너뛸 글 묶음)다.
  {"action": "add",  "keys": [...], "name", "maker", "category", "feature", "stores": [...],
   "exclusive": bool, "date": "YYYY-MM-DD", "date_type": "출시|소개|확인", "price": 1700,
   "different_from": [비슷하지만 다른 상품 id], "maybe_same": "같은 상품일 수도 있는 상품 이름",
   "old_hint": "오래전부터 팔던 상품이라고 보는 까닭"}
  {"action": "merge", "keys": [...], "id": "기존 상품 id", ...바꿀 칸}
  {"action": "skip", "keys": [...], "reason": "..."}
이름이나 바코드가 같으면 add 라도 자동으로 합친다. 비슷하기만 하면 멈추고 알려 준다.
"""
import datetime as dt
import difflib
import re
import sys

from collect import TODAY, load, save

CATEGORIES = ("과자", "디저트", "아이스크림")
STORES = ("CU", "GS25", "세븐일레븐", "이마트24", "마트·온라인")
DATE_RANK = {"출시": 3, "소개": 2, "확인": 1}
OFFICIAL = ("CU", "세븐일레븐", "GS리테일 보도자료", "크라운 보도자료", "롯데웰푸드 보도자료",
            "오리온 보도자료", "오리온 신제품", "빙그레 보도자료")


PHOTO_ORDER = ("CU", "세븐일레븐", "오리온 신제품", "퍅미")  # 상품만 찍힌 사진이 많은 순서


def photos(items):
    rank = {n: i for i, n in enumerate(PHOTO_ORDER)}
    return [g["image"] for g in sorted(items, key=lambda g: rank.get(g["source"], 9)) if g.get("image")]


def norm(name):
    """띄어쓰기, 용량, 회사 약칭처럼 상품과 상관없는 차이를 없앤다."""
    s = re.sub(r"^[^\s()]{1,8}\)", "", name.strip()).lower()
    s = re.sub(r"\d+(\.\d+)?\s*(kg|g|ml|l|입|개입|매입)(?![a-z가-힣])", "", s)
    s = re.sub(r"[^0-9a-z가-힣]", "", s)
    return re.sub(r"맛$", "", s)


def names(p):
    return {norm(n) for n in [p["name"], *p.get("aliases", [])]} - {""}


def same(a, b):
    if a.get("maker") and b.get("maker") and a["maker"] != b["maker"]:
        return False
    if set(a.get("barcodes", [])) & set(b.get("barcodes", [])):
        return True
    return bool(names(a) & names(b))


def similar(a, b):
    if a.get("maker") and b.get("maker") and a["maker"] != b["maker"]:
        return False
    for x in names(a):
        for y in names(b):
            short, long = sorted((x, y), key=len)
            if len(short) >= 4 and short in long:
                return True
            if difflib.SequenceMatcher(None, x, y).ratio() >= 0.82:
                return True
    return False


def absorb(old, new):
    """새 정보를 기존 상품에 합친다. 파는 곳과 출처는 모두 남긴다."""
    old["stores"] = [s for s in STORES if s in {*old["stores"], *new.get("stores", [])}]
    old["aliases"] = sorted({*old.get("aliases", []), *new.get("aliases", []), new.get("name", old["name"])} - {old["name"]})
    old["barcodes"] = sorted({*old.get("barcodes", []), *new.get("barcodes", [])})
    old["images"] = [u for u in dict.fromkeys(old.get("images", []) + new.get("images", []))
                     if u not in old.get("bad_images", [])]
    urls = {s["url"] + s["name"] for s in old["sources"]}
    old["sources"] += [s for s in new["sources"] if s["url"] + s["name"] not in urls]
    if new.get("date") and DATE_RANK[new["date_type"]] > DATE_RANK[old["date_type"]]:
        old["date"], old["date_type"] = new["date"], new["date_type"]
    for k in ("price", "feature", "maker"):
        if not old.get(k) and new.get(k):
            old[k] = new[k]
    if len(old["stores"]) > 1:
        old["exclusive"] = False


def check(d, inbox):
    bad = [k for k in d.get("keys", []) if k not in inbox]
    if bad or not d.get("keys"):
        return f"inbox 에 없는 글: {bad or '비어 있음'}"
    if d["action"] == "add":
        if d.get("category") not in CATEGORIES:
            return f"분류가 잘못됨: {d.get('category')}"
        if set(d.get("stores", [])) - set(STORES):
            return f"파는 곳이 잘못됨: {d['stores']}"
        if not d.get("name") or not d.get("feature"):
            return "이름이나 특징이 비어 있음"
    if d.get("date"):
        try:
            dt.date.fromisoformat(d["date"])
        except ValueError:
            return f"날짜가 잘못됨: {d['date']}"
        if d.get("date_type") not in DATE_RANK:
            return "date_type 은 출시, 소개, 확인 중 하나여야 함"
    return None


def apply(decisions, inbox, products, seen, today):
    errors, log, stamp = [], {"add": 0, "merge": 0, "skip": 0}, today.isoformat()
    by_id = {p["id"]: p for p in products}
    for d in decisions:
        err = check(d, inbox)
        if err:
            errors.append(f"{d.get('name') or d.get('id') or d.get('keys')}: {err}")
            continue
        if d["action"] == "skip":
            log["skip"] += len(d["keys"])
        else:
            got = [inbox[k] for k in d["keys"]]
            new = {k: d[k] for k in ("name", "maker", "category", "feature", "stores", "exclusive",
                                     "date", "date_type", "price", "maybe_same", "old_hint") if d.get(k) not in (None, "")}
            new["sources"] = sorted(({"name": g["source"], "url": g["url"]} for g in got),
                                    key=lambda s: s["name"] not in OFFICIAL)
            new["barcodes"] = sorted({g["barcode"] for g in got if g.get("barcode") and not g.get("shared")})
            new["images"] = photos(got)
            new["aliases"] = sorted({g["title"] for g in got if "보도자료" not in g["source"] and not g.get("shared")} - {new.get("name")})
            if d["action"] == "merge":
                target = by_id.get(d.get("id"))
                if not target:
                    errors.append(f"{d.get('id')}: 합칠 상품이 없음")
                    continue
            else:
                new.setdefault("stores", [])
                new.setdefault("date", stamp)
                new.setdefault("date_type", "확인")
                target = next((p for p in products if same(p, new)), None)
                if not target:
                    near = [p for p in products if similar(p, new) and p["id"] not in d.get("different_from", [])]
                    if near:
                        errors.append(f"{new['name']}: 비슷한 상품이 있음 {[(p['id'], p['name']) for p in near]}. "
                                      "같으면 merge, 다르면 different_from 에 id 를 적을 것")
                        continue
            if target:
                absorb(target, new)
                log["merge"] += 1
            else:
                new["id"] = f"p{max([int(p['id'][1:]) for p in products], default=0) + 1:04d}"
                new["first_seen"] = stamp
                products.append(new)
                by_id[new["id"]] = new
                log["add"] += 1
        for k in d["keys"]:
            seen[k] = stamp
    return errors, log


def main():
    inbox = {i["key"]: i for i in load("inbox.json", [])}
    products, seen = load("products.json", []), load("seen.json", {})
    errors, log = apply(load("decisions.json", []), inbox, products, seen, TODAY)
    save("products.json", products)
    save("seen.json", dict(sorted(seen.items())))
    left = [k for k in inbox if k not in seen]
    save("inbox.json", [inbox[k] for k in left])
    save("decisions.json", [])
    print(f"추가 {log['add']}, 합침 {log['merge']}, 건너뜀 {log['skip']}, 남은 후보 {len(left)}, 전체 {len(products)}")
    for e in errors:
        print("다시 볼 것:", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
