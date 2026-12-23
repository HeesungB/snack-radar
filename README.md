# 신상 과자 모음

편의점과 과자 회사의 신상 과자, 디저트, 아이스크림을 매일 아침 모아 한 페이지로 보여 줍니다.
페이지 주소는 https://heesungb.github.io/snack-radar/ 입니다.

매일 아침 7시 40분쯤 GitHub Actions(`.github/workflows/daily.yml`)가 아래 순서로 돌립니다.

- `collect.py` 새 글 모으기. CU와 세븐일레븐은 GitHub 서버에서 열리지 않아 Vercel 서울 서버(`api/posts.py`)가 읽습니다.
- `judge.py` Gemini가 새 글을 판단해 상품 목록에 반영하기. 판단 기준은 `TASK.md`에 있습니다.
- `photos.py` 사진 주소를 확인하고, 주소가 없는 사진만 작게 줄여 저장하기
- `judge.py --photos` Gemini가 새 사진이 맞는지 확인하기
- `build.py` 페이지(`docs/index.html`) 만들기

`apply.py`는 중복을 거르는 규칙이고, `TASK.md`는 Claude에게 직접 정리를 맡길 때 쓰는 지시서입니다.

파이썬 3.9 이상에서 `pip install -r requirements.txt` 를 한 번 실행하면 됩니다.
Gemini 키는 저장소 설정의 Secrets에 `GEMINI_API_KEY` 라는 이름으로 넣습니다. 파일에는 적지 않습니다.
