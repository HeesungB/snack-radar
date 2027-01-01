"""빌드된 페이지에서 상품별 사진 주소가 원본과 일치하는지 검사한다."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from collect import ROOT, load


def main():
    page = (ROOT / "docs/index.html").read_text("utf-8")
    data = page.split('<script id="data" type="application/json">', 1)[1].split("</script>", 1)[0]
    rows = {p["id"]: p for p in json.loads(data)}
    # 서버에서 확인한 사진이 없는 상품은, 같은 상품으로 묶인 인스타그램 쪽 기록에 사진이 있으면 그 사진이 먼저 쓰인다 (insta.merged)
    borrowed = {i["photo"] for i in load("insta.json", {}).get("products", []) if i.get("photo")}
    count = 0
    for product in load("products.json", []):
        url = product.get("photo") or product.get("browser_photo")
        if url in product.get("bad_images", []):
            raise SystemExit(f"{product['id']} 제외한 사진이 다시 지정됐습니다.")
        if not url:
            continue
        pid = product.get("shown_as", product["id"])
        shown = rows.get(pid, {}).get("photo")
        if shown != url and (product.get("photo") or shown not in borrowed):
            raise SystemExit(f"{pid} 사진 주소가 페이지와 다릅니다.")
        if url.startswith("img/") and not (ROOT / "docs" / url).is_file():
            raise SystemExit(f"{pid} 사진 파일이 없습니다.")
        count += 1
    print(f"상품 사진 {count}건 확인")


if __name__ == "__main__":
    main()
