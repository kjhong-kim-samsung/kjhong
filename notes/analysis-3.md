# 문제 3 원인 분석 — 받으면 안 되는 픽업 예약

## 결론

원인은 두 개이고 서로 독립이다. 둘 다 `reservations/views.py`의 `reservation_new`에 있다.
추천: 이 파일의 2줄(휴무 요일 비교, 하루 한도 합계 조건)을 고친다.

## 따라간 순서

1. 주소: `bakery/urls.py:5` → `reservations/urls.py:8` → `views.reservation_new`
2. 뷰: 입력 해석(`views.py:30~44`) → 규칙 판단(`47~70`: 수량 → 날짜 범위 → 휴무 → 영업시간 → 2시간 → 한도) → 저장 · 알림(`78~83`)
3. 모델: `PickupSetting.closed_weekday`는 0=월 … 6=일(`models.py:9, 14`), `DailyCapacity.daily_limit`(`models.py:21~29`)
4. 데이터: 본점 휴무 0(`seeding.py:13`), 본점 호두 깜빠뉴 한도 12(`seeding.py:23`)
5. 화면: `new.html`, `done.html`, 둘 다 `_status.html`을 포함. 표의 값은 `status.daily_status`

## 원인 1 — 휴무 요일 (`views.py:51`)

`int(pickup_date.strftime("%w")) == setting.closed_weekday`. `%w`는 0=일, 1=월 … 6=토다. 저장 값은 0=월이다.

| 픽업 날짜 | `%w` | 본점 closed_weekday | 비교 | 코드의 결과 | 잰 값 |
|---|---|---|---|---|---|
| 12-07(월) | 1 | 0 | 1 ≠ 0 | 다음 규칙으로 넘어가 예약 완료 | 「예약 완료: 확인 번호 P00001」 일치 |
| 12-06(일) | 0 | 0 | 0 == 0 | 거절. 문구의 요일은 `WEEKDAYS[0]`="월" | 「선택한 날(월요일)은 본점 휴무일입니다.」 일치 |

안내 문구와 화면의 휴무 표시(`models.py:18`)는 0=월 기준이라 맞게 보이고, 판단만 하루 어긋난다.
다른 매장도 같은 식으로 실제 휴무일의 전날을 거절한다(코드로 계산, 재지 않음): 강남점(6)은 토요일을 거절하고 일요일을 받는다. 판교점(1)은 월요일, 일산점(2)은 화요일을 거절한다.

## 원인 2 — 하루 한도 (`views.py:65~69`)

`Reservation.objects.filter(store=store, product=product, pickup_at=pickup_at)` — `pickup_at`은 날짜+시각(`views.py:42`)이라 같은 시각의 예약만 더한다.

| 먼저 있던 예약 | 이번 예약 | already | 판단 | 코드의 결과 | 잰 값 |
|---|---|---|---|---|---|
| 12-02 11:00 10개 | 12:00 3개 | 0 | 0+3 ≤ 12 | 예약 완료 | P00002 일치(규칙은 남은 수량 2개 거절) |
| 12-02 11:00 10개 | 12:00 2개 | 0 | 0+2 ≤ 12 | 예약 완료 | P00002 일치(규칙과 같지만 우연) |
| 12-02 11:00 10개 | 12:00 10개 | 0 | 0+10 ≤ 12 | 예약 완료, 그날 합계 20 | 사람이 본 20개와 일치(측정 명령의 경우에는 없음, 코드로 계산) |
| 12-03 11:00 10개 | 12-02 12:00 10개 | 0 | 0+10 ≤ 12 | 예약 완료 | P00002 일치 |

20개가 상한은 아니다. 시각을 더 바꾸면 더 받아진다.
「예약 현황」 표는 날짜 단위로 더하므로(`status.py:25~26`) 합계 20과 「한도 초과」를 보여 주지만, 표는 판단에 쓰이지 않는다(`status.py:3`).

## 한 원인인가

아니다. 휴무 판단(51줄)은 `pickup_date`의 요일 번호를, 한도 판단(66줄)은 예약 조회 조건을 쓴다. 서로의 값을 쓰지 않는다. 한도 측정의 날짜 12-02(수)는 휴무 판단에 걸리지 않으므로 51줄과 무관하게 재현되고, 휴무 두 경우는 기존 예약이 없어 66줄과 무관하다. 한쪽만 고치면 다른 쪽은 남는다.

## 방법 두 가지

| | A (추천) | B |
|---|---|---|
| 방법 | 51줄 `pickup_date.weekday()`, 66줄 `pickup_at__date=pickup_date` | 저장 요일을 `%w` 기준으로 바꾸고, 날짜 합계 함수를 `status.py`에 만들어 뷰가 쓴다 |
| 바꾸는 파일 | `views.py` 1개 | `views.py` · `status.py` · `models.py` · `seeding.py`(고치지 않는 파일) |
| 예상 결과 | 다섯 경우 모두 규칙과 같음(계산, 재지 않음) | 같음 |
| 약점 | 날짜 합계를 뷰와 `status.py`가 각자 계산한다 | 저장 데이터를 바꿔야 하고 `flow.py`의 0=월 가정과 어긋남. 금지 파일을 건드림 |

`pickup_at__date`는 현재 시간대로 바꾼 날짜를 비교한다(Django `db/models/functions/datetime.py`, `settings.py:59~61` Asia/Seoul, USE_TZ). UTC 저장 때문에 08:00 서울 예약이 전날이 되는 문제는 생기지 않는다(소스로 확인, 실행하지 않음. 08:00 예약의 합계를 테스트로 확인하는 것이 좋다).
`harness/problems/p3_pickup.py`의 뮤테이션이 찾는 줄(47, 49, 58, 60, 69, 79)은 A에서 바뀌지 않는다.

## 범위 (검색 근거)

- `reservation_new`를 부르는 곳: `reservations/urls.py:8` 하나
- `closed_weekday`: `models.py:14, 18`, `views.py:51~52`, `seeding.py:34, 44`, `tests/flow.py:40, 42`, 마이그레이션. 날짜와 비교하는 곳은 `views.py:51`뿐
- `Reservation` 조회: `views.py:66`(판단), `status.py:23`(표시), `catalog/management/commands/seed.py:25`(삭제)
- 바뀐 코드를 실행하는 요청: `POST /reservations/new/`. GET은 `views.py:23~27`에서 끝난다
- 건드리지 않을 파일: `models.py` · `status.py` · `seeding.py` · `urls.py`(reservations), `bakery/settings.py`, `templates/reservations/*.html`

## 영향받는 기능

휴무일 거절 · 접수(C1), 시각이 다른 같은 날 한도(C2), 같은 시각 한도(RP6), 안내 우선순위(PRIO), 예약 · 알림 저장(OK), 휴무 판단 뒤에 오는 RP2 · RP3. RP4 · RP5는 안내가 바뀌지 않지만 받는 쪽 경계는 바뀐 두 줄을 지난다.
체크리스트 `notes/keep-3.md`에는 RP2만 있다.

## 범위 밖으로 둔 것

- 합계 조회와 저장이 한 트랜잭션으로 잠겨 있지 않아 동시 요청이면 한도를 넘을 수 있다(추측, 재현하지 않음). 이번 세 결과의 원인이 아니다.
- 이미 저장된 휴무일 · 한도 초과 예약은 고친 뒤에도 남는다.
