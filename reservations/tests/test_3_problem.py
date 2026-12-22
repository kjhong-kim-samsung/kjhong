"""문제 3 재현 테스트: 1단계에서 본 문제(harness/CONTRACT-3.md 「재현 테스트」). 고치기 전에는 실패가 정상이다.

지금 = 2026-12-01(화) 14:00.
"""

from django.test import TestCase

from catalog.tests.factories import make_category, make_product
from reservations.models import DailyCapacity, Reservation
from reservations.tests.flow import at, frozen_now, make_pickup_store, reserve, saved_counts

NOW = "2026-12-01 14:00"
SLUG = "walnut-campagne"
DONE = "예약 완료"
MSG_MONDAY = "선택한 날(월요일)은 본점 휴무일입니다."
MSG_SUNDAY = "선택한 날(일요일)은 강남점 휴무일입니다."
MSG_OVER = "선택한 날의 예약 가능 수량을 넘었습니다(남은 수량 2개)."


class PickupReservationProblemTest(TestCase):
    def setUp(self):
        self.store = make_pickup_store("본점")  # 08:00~20:00, 월요일 휴무
        self.product = make_product("호두 깜빠뉴", make_category(), slug=SLUG)
        DailyCapacity.objects.create(store=self.store, product=self.product, daily_limit=12)

    # 기능: 휴무 요일에는 거절하고, 휴무가 아닌 요일에는 받는다 (C1) · F-PICKUP-008 · T-PICKUP-008-REG-001
    def test_c1_closed_weekday(self):
        sunday_off = make_pickup_store("강남점", closed_weekday=6)
        for store, date, time, expected, saved in [
            (self.store, "2026-12-07", "11:00", MSG_MONDAY, 0),
            (self.store, "2026-12-06", "11:00", DONE, 1),
            (self.store, "2026-12-07", "19:31", MSG_MONDAY, 0),  # 휴무 안내가 영업시간 안내보다 앞선다
            (sunday_off, "2026-12-06", "11:00", MSG_SUNDAY, 0),
            (sunday_off, "2026-12-05", "11:00", DONE, 1),
        ]:
            with self.subTest(store=store.name, date=date, time=time):
                Reservation.objects.all().delete()  # Given
                with frozen_now(NOW):
                    result = reserve(self.client, store, SLUG, 2, date, time)  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": saved, "notifications": saved})

    # 기능: 하루 한도는 시각이 달라도 그날 합계로 센다 (C2) · F-PICKUP-009 · T-PICKUP-009-REG-001
    def test_c2_daily_limit_across_times(self):
        for prior, quantity, expected, added in [
            ("2026-12-02 11:00", 3, MSG_OVER, 0),
            ("2026-12-02 11:00", 2, DONE, 1),
            ("2026-12-02 08:00", 3, MSG_OVER, 0),  # 서울 08:00은 UTC로 전날이어도 그날로 센다
        ]:
            with self.subTest(prior=prior, quantity=quantity):
                Reservation.objects.all().delete()  # Given: 그날 다른 시각에 10개(한도 12)
                Reservation.objects.create(store=self.store, product=self.product, quantity=10, pickup_at=at(prior), created_at=at(NOW))
                with frozen_now(NOW):
                    result = reserve(self.client, self.store, SLUG, quantity, "2026-12-02", "12:00")  # When
                self.assertEqual(result["message"].split(":")[0] if result["ok"] else result["message"], expected)  # Then
                self.assertEqual(saved_counts(), {"reservations": 1 + added, "notifications": added})
