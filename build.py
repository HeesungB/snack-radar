#!/usr/bin/env python3
"""data/products.json 으로 docs/index.html 을 만든다."""
import datetime as dt
import html
import json

from collect import KST, ROOT, load

PAGE = (ROOT / "template.html").read_text("utf-8").replace("__SYNC__", (ROOT / "sync.js").read_text("utf-8"))


def main():
    products, status = load("products.json", []), load("status.json", {})
    first = min((p["first_seen"] for p in products), default="")
    # 첫날 한꺼번에 담은 상품 중 출시일을 모르는 것은 뒤로 보낸다
    products.sort(key=lambda p: (not (p["date_type"] == "확인" and p["first_seen"] == first), p["date"], p["id"]),
                  reverse=True)
    keep = ("id", "name", "maker", "category", "feature", "stores", "exclusive", "date", "date_type",
            "price", "first_seen", "maybe_same", "photo")
    rows = [{**{k: p[k] for k in keep if k in p}, "sources": p["sources"], "find": " ".join(p.get("aliases", []))}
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
