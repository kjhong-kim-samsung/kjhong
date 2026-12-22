"""문제 3 회귀 테스트: 픽업 예약에서 고치기 전후에 그대로여야 하는 기능(harness/CONTRACT-3.md 「지킬 기능」).

지금 = 2026-12-01(화) 14:00. 픽업 날짜는 화~토요일로 잡는다(휴무 요일 판단은 재현 테스트가 맡는다).
예외: RP4의 어제(11-30, 월)는 휴무보다 먼저 확인하는 날짜 범위에서 걸린다.
"""

import re

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_QUANTITY = "한 번에 1~10개까지 예약할 수 있습니다."
MSG_DAYS = "픽업은 오늘부터 7일 이내로만 예약할 수 있습니다."
MSG_HOURS = "픽업 시각은 08:00~19:30 사이여야 합니다."
MSG_LEAD = "픽업은 지금부터 2시간 뒤부터 예약할 수 있습니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupReservationFeatureTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점")  # 08:00~20:00, 월요일 휴무
        self.product = make_product("호두 깜빠뉴", make_category(), slug=SLUG)
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)

    # 기능: 규칙을 모두 지킨 예약은 받고, 예약 1건과 매장 알림 1건을 저장한다 (OK) · F-PICKUP-001 · T-PICKUP-001-FUNC-001
    def test_ok_valid_reservation_is_saved_with_notification(self):
        for date, time, quantity in [("2026-12-02", "11:00", 2)]:  # 데이터셋 한 줄 = 한 행
            with self.subTest(date=date, time=time, quantity=quantity):
                Reservation.objects.all().delete()  # Given: 행마다 예약이 없는 상태
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, quantity, date, time)  # When
                self.assertTrue(result["ok"], result["message"])  # Then
                self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 1})

    # 기능: 픽업 시각은 영업시간 안, 마감 30분 전까지만 받는다 (RP2) · F-PICKUP-002 · T-PICKUP-002-FUNC-001
    def test_rp2_business_hours_boundaries(self):
        for time, expected, saved in [
            ("19:30", DONE, 1),
            ("19:31", MSG_HOURS, 0),
            ("08:00", DONE, 1),
            ("07:59", MSG_HOURS, 0),
        ]:
            with self.subTest(time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, 2, "2026-12-02", time)  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 픽업은 지금부터 2시간 뒤부터 받는다 (RP3) · F-PICKUP-003 · T-PICKUP-003-FUNC-001
    def test_rp3_lead_time_boundary(self):
        for time, expected, saved in [("16:00", DONE, 1), ("15:59", MSG_LEAD, 0)]:
            with self.subTest(time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, 2, "2026-12-01", time)  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 픽업 날짜는 오늘부터 7일 이내만 받는다 (RP4) · F-PICKUP-004 · T-PICKUP-004-FUNC-001
    def test_rp4_date_range_boundaries(self):
        for date, time, expected, saved in [
            ("2026-12-01", "16:00", DONE, 1),  # 오늘
            ("2026-11-30", "16:00", MSG_DAYS, 0),  # 어제
            ("2026-12-08", "11:00", DONE, 1),  # 7일째
            ("2026-12-09", "11:00", MSG_DAYS, 0),  # 8일째
        ]:
            with self.subTest(date=date):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, 2, date, time)  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 한 번에 1~10개만 받는다 (RP5) · F-PICKUP-005 · T-PICKUP-005-FUNC-001
    def test_rp5_quantity_boundaries(self):
        for quantity, expected, saved in [(1, DONE, 1), (0, MSG_QUANTITY, 0), (10, DONE, 1), (11, MSG_QUANTITY, 0)]:
            with self.subTest(quantity=quantity):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, quantity, "2026-12-02", "11:00")  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 같은 시각에 몰린 예약이 하루 한도를 넘으면 남은 수량을 안내하고 거절한다 (RP6) · F-PICKUP-006 · T-PICKUP-006-FUNC-001
    def test_rp6_daily_limit_at_same_time(self):
        other_store = make_pickup_store("강남점")
        other_product = make_product("치아바타", make_category("빵"))
        same = (self.store, self.product, "2026-12-02 11:00")
        for prior, quantity, expected, added in [
            (same, 2, DONE, 1),  # 10 + 2 = 12
            (same, 3, MSG_OVER, 0),  # 10 + 3 > 12
            ((self.store, self.product, "2026-12-03 08:00"), 10, DONE, 1),  # 다른 날
            ((other_store, self.product, "2026-12-02 11:00"), 10, DONE, 1),  # 다른 매장
            ((self.store, other_product, "2026-12-02 11:00"), 10, DONE, 1),  # 다른 상품
        ]:
            store, product, pickup = prior
            with self.subTest(store=store.name, product=product.name, pickup=pickup, quantity=quantity):
                Reservation.objects.all().delete()  # Given: 먼저 있던 예약 10개
                Reservation.objects.create(store=store, product=product, quantity=10, pickup_at=at(pickup), created_at=at(NOW))
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, quantity, "2026-12-02", "11:00")  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": 1 + added, "notifications": added})

    # 기능: 여러 규칙을 함께 어기면 우선순위가 가장 높은 안내 하나만 보인다 (PRIO) · F-PICKUP-007 · T-PICKUP-007-FUNC-001
    def test_prio_first_rule_message_only(self):
        for quantity, date, time, expected in [
            (11, "2026-12-09", "19:31", MSG_QUANTITY),  # 수량 > 날짜 범위 · 영업시간
            (11, "2026-12-07", "11:00", MSG_QUANTITY),  # 수량 > 휴무(월)
            (2, "2026-12-14", "19:31", MSG_DAYS),  # 날짜 범위 > 휴무(월) · 영업시간
            (2, "2026-12-01", "07:59", MSG_HOURS),  # 영업시간 > 2시간
            (3, "2026-12-02", "19:31", MSG_HOURS),  # 영업시간 > 한도
            (3, "2026-12-01", "15:59", MSG_LEAD),  # 2시간 > 한도
        ]:
            with self.subTest(quantity=quantity, date=date, time=time):
                Reservation.objects.all().delete()  # Given: 같은 시각에 10개(한도 12)
                Reservation.objects.create(store=self.store, product=self.product, quantity=10, pickup_at=at(f"{date} {time}"), created_at=at(NOW))
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, quantity, date, time)  # When
                self.assertEqual(result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": 1, "notifications": 0})

    # 기능: 예약 현황 표는 저장된 예약을 픽업 날짜 · 매장 · 상품별로 더해 보여 준다 (OK) · F-PICKUP-010 · T-PICKUP-010-FUNC-001
    def test_ok_status_table_sums_by_date_store_product(self):
        other_store = make_pickup_store("강남점")  # 한도 행이 없어 기본 한도 20
        other_product = make_product("치아바타", make_category("빵"))
        first = (self.store, self.product, "2026-12-02 11:00", 10)
        hours = "(08:00~20:00, 월요일 휴무)"
        first_row = ["12-02(수)", f"본점 {hours}", "호두 깜빠뉴", "10개", "12개", "정상"]
        for second, expected in [
            ((self.store, self.product, "2026-12-02 12:00", 2),  # 같은 날 다른 시각, 한도를 딱 채움
             [["12-02(수)", f"본점 {hours}", "호두 깜빠뉴", "12개", "12개", "정상"]]),
            ((self.store, self.product, "2026-12-02 12:00", 3),  # 한도를 1개 넘음
             [["12-02(수)", f"본점 {hours}", "호두 깜빠뉴", "13개", "12개", "한도 초과"]]),
            ((self.store, self.product, "2026-12-03 08:00", 10),  # 다른 날
             [first_row, ["12-03(목)", f"본점 {hours}", "호두 깜빠뉴", "10개", "12개", "정상"]]),
            ((other_store, self.product, "2026-12-02 12:00", 10),  # 다른 매장
             [first_row, ["12-02(수)", f"강남점 {hours}", "호두 깜빠뉴", "10개", "20개", "정상"]]),
            ((self.store, other_product, "2026-12-02 12:00", 10),  # 다른 상품
             [first_row, ["12-02(수)", f"본점 {hours}", "치아바타", "10개", "20개", "정상"]]),
        ]:
            with self.subTest(store=second[0].name, product=second[1].name, pickup=second[2], quantity=second[3]):
                Reservation.objects.all().delete()  # Given: 저장된 예약 두 건
                for store, product, pickup, quantity in [first, second]:
                    Reservation.objects.create(store=store, product=product, quantity=quantity, pickup_at=at(pickup), created_at=at(NOW))
                with frozen_now(NOW):
                    response = self.client.get("/reservations/new/")  # When
                table = response.content.decode("utf-8").split('id="reservation-status">')[1].split("</table>")[0]
                seen = [
                    [" ".join(re.sub(r"<[^>]+>", "", cell).split()) for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
                    for row in re.findall(r"<tr>(.*?)</tr>", table, re.S)
                ]
                self.assertEqual([cells for cells in seen if cells], expected)  # Then: 제목 줄을 뺀 표의 글자
