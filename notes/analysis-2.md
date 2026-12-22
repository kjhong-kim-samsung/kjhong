# 문제 2 원인 분석 — 골드 회원 금액

## 원인

회원가 계산이 네 곳에 따로 적혀 있다. 그중 두 곳(장바구니 · 주문)은 할인율을 코드에 직접 적었고, 배너 문구도 직접 적혀 있다.

### 따라간 순서

1. 주소: `catalog/urls.py:9-16` → 목록 `views.product_list`, 상세 `shop_views.product_detail`(`:10`), 장바구니 `cart_view`(`:12`), 주문 `order_create`(`:15`) · `order_complete`(`:16`)
2. 뷰: `catalog/shop_views.py`
3. 템플릿: `product_list.html:22`, `product_detail.html:9`, `cart.html:13-20`, `order_complete.html:12-19`, `base.html:57` → `partials/header_extra.html`
4. 공용: `templatetags/member.py`, `templatetags/bakery_format.py:won`(표시 형식만), `context_processors.py:member`(등급만 넘기고 금액 계산 없음), `bakery/settings.py:69`

### 계산과 잰 값 비교 (골드 · 호두 깜빠뉴 4,350원 2개 · 10%)

| 화면 | 코드 | 계산 | 잰 값 |
|---|---|---|---|
| 목록 | `member.py:16-18` | 4,350×90//100=3,915 → 3,915−3,915%10=3,910 | 3,910 |
| 상세 | `shop_views.py:17-19` | 같은 식 → 3,910 | 3,910 |
| 장바구니 | `shop_views.py:70` | 4,350×0.9=3915.0 → `quantize(1E1, ROUND_HALF_UP)`=3,920, ×2=7,840 | 3,920 / 7,840 |
| 주문 | `shop_views.py:92` | int(3915.0)//10×10=3,910, ×2=7,820 | 7,820 |
| 배너 | `header_extra.html:11` | 고정 글자 「골드 회원 10% 할인」 | 같음 |

업무 규칙 P2는 「10원 미만 버림」이므로 3,910원이 맞고 장바구니가 틀렸다. 목록 · 상세 · 주문은 10%에서만 값이 맞는다. 시드 정가는 50원 단위(`catalog/seeding.py:92`)라, 90%한 값의 일의 자리가 5인 상품은 장바구니가 10원 비싸다(계산으로만 확인).

### 할인율을 15%로 바꿀 때 지금 코드에서 고칠 곳: 4곳

| # | 파일:줄 | 내용 | 안 고치면 (15% 덮어쓰기 측정) |
|---|---|---|---|
| 1 | `bakery/settings.py:69` | 설정값 `"gold": 10` | 바꿔야 하는 설정 |
| 2 | `catalog/shop_views.py:70` | `product.price * 0.9` | 장바구니 3,920 (규칙 3,690) |
| 3 | `catalog/shop_views.py:92` | `product.price * 0.9` | 주문 3,910 (규칙 3,690) |
| 4 | `templates/partials/header_extra.html:11` | 「골드 회원 10% 할인」 | 배너 10% |

- 목록과 상세는 설정을 읽어 따라온다(측정 「설정 반영 화면 2/5」, 「15%로 바꿀 곳 4」).
- `shop_views.py:69` · `:92`의 주석에도 10%가 적혀 있다. 동작과 무관해 수에 넣지 않았다.
- 앱 코드 밖: `catalog/tests/test_1_features.py`의 R10 테스트는 10% 값(4,500원 · 3,910원)을 할인율 덮어쓰기 없이 기대한다. 운영팀이 실제 설정을 15%로 바꾸면 실패할 것이다(추측, 돌려 보지 않았다).

## 두 방법 비교

| 항목 | A. `member.py`를 계산의 한 곳으로 (추천) | B. 새 `catalog/pricing.py` |
|---|---|---|
| 바꾸는 파일 | 3개: `member.py`, `shop_views.py`, `header_extra.html` | 4개: `pricing.py`(새), `member.py`, `shop_views.py`, `header_extra.html` |
| 방식 | `discount_rate`(새 함수 · 필터)만 설정을 읽음. 뷰는 `member_price`를 부르고 배너는 필터 사용 | 계산과 설정 읽기를 `pricing.py`에 두고 필터는 감싸기만 함 |
| 예상 결과(추측) | 장바구니 3,910 · 7,820, 15%에서 5/5, 설정 참조 1곳, 하드코딩 0곳 | 같음 |
| 약점 | 뷰가 템플릿 필터 모듈을 가져다 씀 | 파일이 하나 많음 |

바꾸는 파일이 적은 A를 추천한다.

구현할 때 주의할 점:
- 지금 `member_price`를 일반 등급(0%)에 부르면 10원 미만을 버려 999원이 990원이 된다. 장바구니 · 주문까지 이 함수로 합칠 때는 할인율이 0이면 정가를 그대로 돌려줘야 한다(P1).
- `header_extra.html`은 include되는 템플릿이라 `{% load member %}`를 그 파일에 넣어야 한다.
- `context_processors.py`는 고치지 않아도 된다.
- 지난 주문은 저장된 `unit_price`(`catalog/models.py:111`)를 보여 주므로 바뀌지 않고, 마이그레이션도 없다. 세션 장바구니에는 수량만 있다(`shop_views.py:47-49`).

## 범위

- 수정 파일: `catalog/templatetags/member.py` · `catalog/shop_views.py` · `templates/partials/header_extra.html`
- 건드리지 않을 파일: `bakery/settings.py`(제약 3), `context_processors.py`, `views.py`, `models.py`, `bakery_format.py`, `templates/catalog/`, `base.html`, `reservations/`, seed, `diagnostics.py`, `harness/`
- 함께 영향받는 화면: 홈, 목록, 상세, 장바구니, 주문 완료, 픽업 예약(new · done)

### 쓰는 곳 검색 (`catalog` · `reservations` · `bakery` · `templates`의 `.py` · `.html`)

| 이름 | 쓰는 곳 | 판단 |
|---|---|---|
| `member_price` 필터 | `product_list.html:2,22` | `member.py` 수정, 뷰에서도 부름 |
| `product_detail` | `catalog/urls.py:10` | 수정 |
| `cart_view` | `catalog/urls.py:12` | 수정 |
| `order_create` | `catalog/urls.py:15`, `cart.html:21` | 수정 |
| `header_extra.html` | `base.html:57` (`base.html`은 홈 · 목록 · 상세 · 장바구니 · 주문 · 예약 new/done이 extends) | 수정, 모든 화면 |
| `set_tier` · `cart_add` · `cart_clear` · `order_complete` | `catalog/urls.py:11,13,14,16` | 고치지 않음 |
| `MEMBER_DISCOUNT_RATES` | `settings.py:69`, `shop_views.py:17`, `member.py:16` | 읽는 곳을 1곳으로 |

## 지킬 기능 후보

`notes/keep-2.md`에는 F-PRICING-001만 있다. 빠진 것:
- P2 골드 회원가(10원 미만 버림)
- P3 줄 금액 · 합계
- P4 배너 할인율
- 회원 등급 선택
- 주문 저장과 장바구니 비우기

상세 별점 · 이름 링크는 CONTRACT-1 R11 · R6이 이미 지킨다.

테스트 단계 참고: 지금 장바구니가 P2를 어기므로, P2 회귀 테스트가 4,350원을 장바구니에서 확인하면 고치기 전에 실패한다. 장바구니의 4,350원 확인은 C1에 맡기고, 회귀에서는 5,000원처럼 두 계산이 같은 값을 쓰는 것이 맞다.
