"""빌드된 페이지에서 상품별 사진 주소가 원본과 일치하는지 검사한다."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from collect import ROOT, load
from fresh import HIDDEN
from insta import merged


def main():
    page = (ROOT / "docs/index.html").read_text("utf-8")
    data = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
    rows = {p["id"]: p for p in json.loads(data)}
    products = load("products.json", [])
    # 페이지를 만들 때와 같은 방법으로 인스타그램 쪽 기록과 묶어 본다. 같은 상품으로 묶인 기록의 사진만 그 상품의 사진으로 본다
    joined = {p["id"]: p for p in merged(products, load("insta.json", {}).get("products", []))}
    count = 0
    for product in products:
        url = product.get("photo") or product.get("browser_photo")
        if url in product.get("bad_images", []):
            raise SystemExit(f"{product['id']} 제외한 사진이 다시 지정됐습니다.")
        pid = product.get("shown_as", product["id"])
        if product.get("fresh") in HIDDEN:
            if pid in rows:
                raise SystemExit(f"{pid} 신상인지 확인되지 않은 상품이 페이지에 있습니다.")
            continue
        if not url:
            continue
        # 서버에서 확인한 사진이 없으면, 묶인 인스타그램 쪽 기록의 사진이 확인하지 못한 주소보다 먼저 쓰인다
        url = joined[product["id"]].get("photo") or url
        if rows.get(pid, {}).get("photo") != url:
            raise SystemExit(f"{pid} 사진 주소가 페이지와 다릅니다.")
        if url.startswith("img/") and not (ROOT / "docs" / url).is_file():
            raise SystemExit(f"{pid} 사진 파일이 없습니다.")
        count += 1
    print(f"상품 사진 {count}건 확인")


if __name__ == "__main__":
    main()
