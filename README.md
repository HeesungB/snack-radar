# 신상 과자 모음

편의점과 과자 회사의 신상 과자, 디저트, 아이스크림을 매일 아침 모아 한 페이지로 보여 줍니다.
페이지 주소는 https://heesungb.github.io/snack-radar/ 입니다.

매일 아침 7시 40분쯤 GitHub Actions(`.github/workflows/daily.yml`)가 아래 순서로 돌립니다.

- `collect.py` 새 글 모으기. CU와 세븐일레븐은 GitHub 서버에서 열리지 않아 Vercel 서울 서버(`api/posts.py`)가 읽습니다.
- `judge.py` Gemini가 새 글을 판단해 상품 목록에 반영하기. 판단 기준은 `TASK.md`에 있습니다.
- `match.py` 이미 담은 상품을 다른 편의점에서도 파는지 찾기. 편의점 홈페이지의 상품 목록과 바코드로 맞춰 보고, 이름만 비슷하면 Gemini가 판단합니다. 세븐일레븐과 이마트24는 행사 상품 위주로만, GS25는 전혀 확인하지 못합니다.
- `photos.py` 사진 주소를 확인하고, 주소가 없는 사진만 작게 줄여 저장하기
- `judge.py --photos` Gemini가 새 사진이 맞는지 확인하기
- `build.py` 페이지(`docs/index.html`) 만들기

관심 있음, 관심 없음, 먹어봄은 상품마다 하나만 고르며, 페이지를 여는 모든 사람이 목록 하나를 함께 씁니다. 후기는 기기마다 상품 하나에 하나씩 남기며, 쓴 기기에서만 고치고 지울 수 있습니다. 모두 기기에 먼저 저장하고 서버와 맞춥니다.

재고 찾기 버튼은 휴대폰에서 CU, GS25, 세븐일레븐 앱의 재고 화면을 엽니다. 이마트24의 주소는 앱 파일에서 찾은 것이라 실제 휴대폰에서 확인이 필요합니다. 여는 주소는 `template.html`의 `apps`에, 앱에 넘기는 상품 이름을 정하는 규칙은 `build.py`의 `stock_words`에 있습니다. 편의점이 공식으로 안내한 주소가 아니어서 앱이 바뀌면 고쳐야 할 수 있습니다.

보여 주고 싶지 않은 후기가 있으면 서버가 주는 후기 이름(`p0001~r~`로 시작하는 글자)을 `data/hidden_reviews.json` 목록에 넣고 페이지를 다시 만듭니다. 화면에서만 감추며 서버에는 남습니다.

- `sync.js` 기기 쪽 규칙. `build.py`가 페이지에 넣습니다.
- `api/marks.py` 서버 쪽 규칙. 누가 이기는지 정하는 순서가 맨 위에 적혀 있습니다. 저장 공간은 Vercel에 연결한 Upstash Redis입니다.
- `node tests/sync_sim.mjs` 가상의 기기들로 충돌과 끊김을 시험합니다. `redis-server`가 있어야 합니다. 두 규칙 중 하나라도 고치면 꼭 돌려 봅니다.

`api` 폴더나 `collect.py`를 고치면 Vercel 서울 서버에도 다시 올려야 합니다.

`apply.py`는 중복을 거르는 규칙이고, `TASK.md`는 Claude에게 직접 정리를 맡길 때 쓰는 지시서입니다.

파이썬 3.9 이상에서 `pip install -r requirements.txt` 를 한 번 실행하면 됩니다.
Gemini 키는 저장소 설정의 Secrets에 `GEMINI_API_KEY` 라는 이름으로 넣습니다. 파일에는 적지 않습니다.
