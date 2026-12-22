# 문제 1 원인 분석 — 상품 목록

## 원인

상품 목록은 상품만 한 번에 읽고, 상품에 딸린 값은 행을 그릴 때마다 따로 조회한다(N+1).

### 따라간 순서

1. 주소: `/products/` → `catalog/urls.py:9` → `views.product_list`
2. 뷰: `catalog/views.py:29` 상품 쿼리(종류 선택은 `:31-34`), `:37` `category_nav()`
3. 템플릿: `templates/catalog/product_list.html` 의 `{% for product in products %}` 안
4. 모델: `catalog/models.py` 의 속성 3개

| 행마다 나가는 쿼리 | 부르는 곳 | 쿼리를 만드는 곳 | 수 |
|---|---|---|---|
| 종류 1건 | `product_list.html:20` `product.category.name` | 외래 키 지연 로딩 | 1 |
| 재료 | `product_list.html:23` `ingredient_names` | `models.py:54` | 1 |
| 영업 매장 재고 합 | `product_list.html:24` `stock_total` | `models.py:62` | 1 |
| 리뷰 별점 합 · 개수 | `product_list.html:27` `rating_summary` (두 번 부름) | `models.py:68` | 2 |

회원가 칸(`member_price`)은 정가로 계산만 해서 쿼리가 없다.

### 계산과 측정 비교

고정 쿼리는 상품 1 + 종류 필터(`category_nav`) 1이고, 종류를 고르면 그 종류 조회 1이 더해진다.

| 화면 | 계산 | 측정 |
|---|---|---|
| 케이크 | 3 + 5 × 20 = 103 | 103 |
| 식빵·하드빵 | 3 + 5 × 120 = 603 | 603 |
| 전체 | 2 + 5 × 600 = 3,002 | 3,002 |

세 화면 모두 일치한다.

## 추천 방법 — prefetch (채택)

목록에 필요한 행을 상품 수와 상관없는 수의 쿼리로 미리 읽는다. 서브쿼리는 쓰지 않는다.

1. 종류: `select_related("category")` — 상품 쿼리에 함께 읽는다.
2. 재료: `prefetch_related("ingredients")` — `ingredient_names`는 `self.ingredients.all()`로 읽어 파이썬에서 정렬한다. 지금처럼 `order_by`를 부르면 미리 읽은 값을 쓰지 않고 다시 조회한다.
3. 재고: `Prefetch("stocks", queryset=Stock.objects.filter(store__is_open=True), to_attr=...)` — `stock_total`이 수량을 더한다.
4. 리뷰: `Prefetch("reviews", queryset=Review.objects.filter(is_hidden=False), to_attr=...)` — `rating_summary`가 합과 개수를 낸다.

`stock_total` · `rating_summary`는 미리 읽은 목록이 있으면 그것을 쓰고, 없으면(상품 상세) 지금처럼 조회한다. 목록이 비어 있는 것과 미리 읽지 않은 것은 구분한다.

예상 쿼리 수(추측, 아직 재지 않음): 전체 화면 5개, 종류를 고른 화면 6개.

### 고를 때 본 것

- 장점: 조건과 계산이 읽기 쉽고, 서브쿼리에서 생길 수 있는 집계 실수가 없다.
- 단점: 합계만 필요한데 영업 매장 재고와 보이는 리뷰의 행을 모두 메모리에 올린다. 리뷰가 많아질수록 시간과 메모리가 늘어난다. 쿼리 수는 고정되지만 처리 시간까지 고정되지는 않는다.
- 숨김 리뷰와 휴업 매장 조건은 `Prefetch`의 `queryset`에 건다(R4 · R5).
- 페이지 나누기(제약 1)와 화면 · 값 저장(제약 2)은 쓰지 않는다.
- 반올림은 지금처럼 파이썬의 `ROUND_HALF_UP`에 둔다(R5).

## 두 방법 비교

| 항목 | A. prefetch (추천) | B. 서브쿼리 |
|---|---|---|
| 재고 · 별점 | 행을 읽어 파이썬에서 계산 | DB에서 합계를 내 상품 쿼리에 붙임 |
| 바꾸는 파일 | 2개 (`views.py` · `models.py`) | 2개 (`views.py` · `models.py`) |
| 예상 쿼리 수(전체 / 종류 선택, 추측) | 5 / 6 | 3 / 4 |
| 화면 값 | 그대로 | 그대로 |
| 약점 | 리뷰가 늘수록 메모리 · 시간 증가 | 코드가 복잡함 |

바꾸는 파일 수는 두 방법이 같아 이 기준으로는 갈리지 않는다. 읽기 쉽다는 점으로 A를 추천한다.

파일 1개로는 안 된다. `views.py`에서 미리 읽어도 지금 속성은 `order_by` · `filter` · `aggregate`로 다시 조회하므로 `models.py`도 바꿔야 하고, `models.py`만 바꾸면 행마다 조회가 남는다.

## 범위

- 수정 파일: `catalog/views.py` · `catalog/models.py`
- 건드리지 않을 파일: 템플릿, `catalog/shop_views.py`, `catalog/templatetags/`, `catalog/context_processors.py`, seed, `bakery/diagnostics.py`, `harness/`
- 함께 영향받는 화면: 상품 상세(`/products/<slug>/`) — `product_detail.html:21`이 `rating_summary`를 함께 쓴다.

## 수정 파일의 근거 — 쓰는 곳 검색

`catalog` · `reservations` · `bakery` · `templates` · `harness`의 `.py` · `.html`에서 이름을 검색했다(`grep -rnwE`). 설명 글과 검증 도구의 파일 목록은 호출이 아니라서 뺐다.

| 이름 | 정의 | 쓰는 곳 | 판단 |
|---|---|---|---|
| `product_list` (뷰) | `catalog/views.py:27` | `catalog/urls.py:9` | `views.py` 수정. `{% url %}` 링크들은 주소만 가리켜 영향 없음 |
| `ingredient_names` | `catalog/models.py:52` | `product_list.html:23` | `models.py` 수정 |
| `stock_total` | `catalog/models.py:60` | `product_list.html:24` | `models.py` 수정 |
| `rating_summary` | `catalog/models.py:66` | `product_list.html:27` · `product_detail.html:21` | `models.py` 수정, 상세 화면 함께 확인 |
| `category_nav` | `catalog/views.py:9` | `catalog/views.py:22`(홈) · `:37`(목록) | 고치지 않음 |

## 지킬 기능 후보

`notes/keep-1.md`에는 지금 「품절」 표시 한 가지만 있다. 아래는 빠져 있다.

- 판매 중지 상품은 목록에 없다 (R1)
- 종류 순서, 같은 종류 안에서는 가나다순 (R2)
- 재료는 가나다순 3개까지, 나머지는 「외 N개」 (R3) — 3개와 4개
- 재고는 영업 매장만 더한다 (R4)
- 별점은 숨김 리뷰를 빼고 반올림, 없으면 「리뷰 없음」 (R5) — 4.25 → 4.3
- 상품명을 누르면 상세 화면 (R6)
- 재고 · 리뷰 변경이 다음 요청에 보인다 (R7)
- 종류를 고르면 그 종류만 보이고, 없는 종류는 404
- 종류 · 정가 · 골드 회원가 칸과 상품 수 표시
- 상품 상세의 별점 표시
