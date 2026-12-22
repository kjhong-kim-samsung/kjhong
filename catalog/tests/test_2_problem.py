"""문제 2 재현 테스트: 고치기 전에는 실패하는 것이 정상이고, 고친 뒤에는 통과해야 한다."""

from django.test import TestCase, override_settings

from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import screen_prices
from harness.problems.p2_member_price import follow_report, source_report


@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceProblemTest(TestCase):
    def setUp(self):
        make_product("호두 깜빠뉴", make_category(), price=4350, slug="walnut-campagne")

    # 기능: 장바구니 단가도 상세 화면의 회원가와 같다 (C1) · F-PRICING-005 · T-PRICING-005-REG-001
    def test_c1_cart_matches_detail(self):
        # Given: setUp의 호두 깜빠뉴(4,350원)
        # When
        seen = screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold")
        # Then
        keys = ["detail", "cart_unit", "cart_total", "order_total"]
        expected = {"detail": "3,910원", "cart_unit": "3,910원", "cart_total": "7,820원", "order_total": "7,820원"}
        actual = {key: seen[key] for key in keys}
        self.assertEqual(actual, expected, f"장바구니 {seen['cart_unit']} / {seen['cart_total']}")

    # 기능: 할인율 설정만 바꾸면 다섯 화면이 모두 따라간다 (G1) · F-PRICING-006 · T-PRICING-006-REG-001
    def test_g1_screens_follow_rate_setting(self):
        # Given
        with override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 15}):
            # When
            report = follow_report(screen_prices(self.client, "walnut-campagne", quantity=2, tier="gold"))
        # Then
        behind = {name: value for name, (ok, value) in report.items() if not ok}
        self.assertEqual(behind, {}, "15%를 따르지 않는 화면: " + ", ".join(behind))

    # 기능: 할인율은 설정 한 곳에서만 읽고, 화면 코드에 숫자를 적지 않는다 (G2) · F-PRICING-007 · T-PRICING-007-REG-001
    def test_g2_rate_read_in_one_place(self):
        # Given: 지금의 앱 코드
        # When
        found = source_report()
        # Then
        reads, literals = len(found["setting_reads"]), len(found["literals"])
        self.assertEqual((reads, literals), (1, 0), f"설정 참조 {reads}곳 · 하드코딩 {literals}곳")
