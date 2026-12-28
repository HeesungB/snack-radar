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
    products = load("products.json", [])
    missing = [p for p in products if not p.get("photo")]
    # 배포된 공식 사진도 사진이 없던 상태로 검색해 같은 주소가 나오는지 확인한다.
    saved = [p for p in products if (p.get("photo") or "").startswith(photos.SEVEN_IMAGES)
             and photos.seven_source_photo(p)]
    found = 0
    recovered = 0
    browser = 0
    reproduced = 0
    with tempfile.TemporaryDirectory() as tmp:
        photos.CACHE = Path(tmp)
        for p in samples + missing + saved:
            url, browser_only = photos.find_store_photo(dict(p, photo=None))
            print(p["id"], p["name"], url or "확인된 주소 없음")
            if p in saved:
                if url == p["photo"]:
                    reproduced += 1
                else:
                    print(f"::error::{p['id']} 기존 공식 사진 주소 재현 실패")
                continue
            if browser_only:
                if p in missing:
                    browser += 1
                continue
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
    print(f"기존 공식 사진 주소 재현 {reproduced}/{len(saved)}건")
    print(f"사진이 비어 있던 상품 {len(missing)}건 중 서버 확인 {recovered}건, 브라우저 확인 대상 {browser}건")
    if reproduced != len(saved):
        return 1
    if missing:
        if browser:
            print(f"::warning::공식 주소 {browser}건은 브라우저에서 이미지 표시 확인 필요")
        return int(recovered + browser == 0)
    return int(found == 0)


if __name__ == "__main__":
    sys.exit(main())
