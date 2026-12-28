"""실제 편의점 API와 사진 주소를 확인한다. 상품 목록을 저장하지 않는다."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import photos
from collect import load


def main():
    # INVENTORY_API.md에서 확인한 상품을 기존 사진과 무관하게 다시 검색한다.
    samples = [
        {"id": "seven", "stores": ["세븐일레븐"], "name": "로아커 카카오 45g",
         "aliases": ["삼경)로아커카카오45g"], "barcodes": ["0000080001263"],
         "sources": [{"url": "https://www.7-eleven.co.kr/product/presentView.asp?pCd=104686"}]},
        {"id": "gs25", "stores": ["GS25"], "name": "로로멜로 딸기꾸덕바 90ML",
         "barcodes": ["8809984170790"]},
        {"id": "cu", "stores": ["CU"], "name": "빅콘 레드벨벳",
         "aliases": ["크라운)빅콘레드벨벳"], "barcodes": ["8801111967891"]},
    ]
    missing = [p for p in load("products.json", []) if not p.get("photo")]
    found = 0
    recovered = 0
    with tempfile.TemporaryDirectory() as tmp:
        photos.CACHE = Path(tmp)
        for p in samples + missing:
            url = photos.store_photo(p)
            print(p["id"], p["name"], url or "확인된 주소 없음")
            if not url:
                print(f"::warning::{p['id']} {p['name']} 사진 미확인")
                continue
            if p in samples:
                found += 1
            else:
                recovered += 1
            if (photos.CACHE / f"{p['id']}.jpg").exists():
                print("이미지 디코딩 성공")
            else:
                print("사진 헤더 확인 성공")
    print(f"기준 상품 {found}/{len(samples)}건 확인")
    print(f"사진이 비어 있던 상품 {recovered}/{len(missing)}건 확인")
    if missing:
        return int(recovered == 0)
    return int(found == 0)


if __name__ == "__main__":
    sys.exit(main())
