#!/usr/bin/env python3
"""data/products.json 으로 docs/index.html 을 만든다."""
import datetime as dt
import html
import json
import re

from collect import KST, ROOT, load
from fresh import HIDDEN
from insta import merged

PAGE = (ROOT / "template.html").read_text("utf-8").replace("__SYNC__", (ROOT / "sync.js").read_text("utf-8"))


APPS = ("CU", "GS25", "세븐일레븐", "이마트24")  # 재고 찾기를 열 수 있는 앱. 여는 주소는 template.html 의 apps 에 있다


SHELF = re.compile(r"[^()\s]{1,8}\)(.+)")  # 편의점 목록의 "회사)이름" 모양


def listed(p, store):
    """그 편의점이 등록한 이름. 다른 편의점이 줄여 쓴 이름은 그 앱에서 찾아지지 않아 쓰지 않는다."""
    name = p.get("listed", {}).get(store)
    if not name and {s["name"] for s in p.get("sources", [])} & {"CU", "세븐일레븐", "이마트24"} == {store}:
        name = next((a for a in p.get("aliases", []) if SHELF.match(a)), "")  # 목록을 한 곳에서만 읽었으면 그곳의 이름이다
    m = SHELF.match(name or "")
    return m[1] if m else name or ""


def stock_words(p):
    """편의점 앱마다 재고를 찾을 때 쓸 이름. 파는 곳으로 적히지 않은 편의점에서도 찾아볼 수 있게 모두 적는다. CU와 세븐일레븐은 줄여서 등록한 이름이 많아 그 편의점의 이름을 알면 먼저 쓴다."""
    # 여러 맛을 묶은 "미니쉘 딸기, 아몬드"는 편의점마다 파는 맛이 달라 첫 낱말만 쓴다
    plain = p["name"].split()[0].rstrip(",") if "," in p["name"] else re.sub(r"\s*\d+종$", "", p["name"])
    return {s: s in ("CU", "세븐일레븐") and listed(p, s) or plain for s in APPS}


def main():
    status = load("status.json", {})
    products = merged(load("products.json", []), load("insta.json", {}).get("products", []))
    products = [p for p in products if p.get("fresh") not in HIDDEN]  # 신상인지 확인을 기다리거나 신상이 아닌 상품
    for p in products:
        if not p.get("photo") and p.get("browser_photo") and p["browser_photo"] not in p.get("bad_images", []):
            p["photo"] = p["browser_photo"]  # 이미지가 열리지 않으면 화면이 회사명으로 대체한다.
    first = min((p["first_seen"] for p in products), default="")
    # 첫날 한꺼번에 담은 상품 중 출시일을 모르는 것은 뒤로 보낸다
    products.sort(key=lambda p: (not (p["date_type"] == "확인" and p["first_seen"] == first), p["date"], p["id"]),
                  reverse=True)
    keep = ("id", "name", "maker", "category", "feature", "stores", "exclusive", "date", "date_type",
            "price", "first_seen", "maybe_same", "photo", "photo_by")
    rows = [{**{k: p[k] for k in keep if k in p}, "id": p.get("shown_as", p["id"]), "sources": p["sources"],
             "find": " ".join(p.get("aliases", [])), "stock": stock_words(p)}
            for p in products]
    failed = [n for n, s in status.items() if not s.get("ok")]
    checked = max((s["checked"] for s in status.values()), default=dt.datetime.now(KST).isoformat())
    when = dt.datetime.fromisoformat(checked)
    note = f"{when.month}월 {when.day}일 {when:%H:%M}에 {len(status)}곳을 확인했습니다."
    if failed:
        note += f" {', '.join(failed)}에서는 이번에 새 정보를 읽지 못했습니다."
    data = json.dumps(rows, ensure_ascii=False).replace("<", "\\u003c")
    out = PAGE.replace("__NOTE__", html.escape(note)).replace("__DATA__", data)
    out = out.replace("__HIDE__", json.dumps(load("hidden_reviews.json", [])))
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "index.html").write_text(out, "utf-8")
    print(f"상품 {len(rows)}개로 페이지를 만들었습니다. 실패한 곳: {failed or '없음'}")


if __name__ == "__main__":
    main()
