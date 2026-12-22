"""문제 2 회귀 테스트: 회원가를 고치기 전후에 화면에 보이는 금액과 문구가 업무 규칙 P1~P4 그대로인지 확인한다."""

from django.test import TestCase, override_settings

from catalog.models import Order, OrderLine
from catalog.tests.factories import make_category, make_product
from catalog.tests.pricing_flow import _rows, _text, screen_prices, set_tier
from reservations.tests.flow import frozen_now, make_pickup_store


@override_settings(MEMBER_DISCOUNT_RATES={"basic": 0, "gold": 10})
class MemberPriceFeatureTest(TestCase):
    # 기능: 일반 등급에는 모든 화면에서 정가가 보인다 (P1) · F-PRICING-001 · T-PRICING-001-FUNC-001
    def test_p1_list_price_for_basic(self):
        category = make_category()
        # 골드 4,350원의 장바구니 단가는 이번 문제라서 재현 테스트(C1)가 맡는다
        cases = [
            (4350, "basic", 1, {"list": "4,350원", "detail": "4,350원", "cart_unit": "4,350원", "order_unit": "4,350원", "banner": ""}),
            (4350, "gold", 1, {"list": "3,910원", "detail": "3,910원", "order_unit": "3,910원"}),
            (2995, "basic", 3, {"list": "2,995원", "detail": "2,995원", "cart_unit": "2,995원", "cart_line": "8,985원",
                                "cart_total": "8,985원", "order_unit": "2,995원", "order_total": "8,985원", "banner": ""}),
        ]
        for price, tier, quantity, expected in cases:  # 데이터셋 한 줄 = 한 행
            with self.subTest(price=price, tier=tier, quantity=quantity):
                product = make_product(f"상품 {price} {tier}", category, price=price)  # Given
                seen = screen_prices(self.client, product.slug, quantity=quantity, tier=tier)  # When
                self.assertEqual({key: seen[key] for key in expected}, expected)  # Then

    # 기능: 골드 회원가는 정가에서 할인율만큼 깎고 10원 미만을 버린 값이다 (P2) · F-PRICING-002 · T-PRICING-002-FUNC-002
    def test_p2_member_price(self):
        category = make_category()
        # 4,350원의 장바구니 단가는 이번 문제라서 재현 테스트(C1)가 맡는다
        cases = [
            (4350, "3,910원", ["list", "detail", "order_unit"]),
            (5000, "4,500원", ["list", "detail", "cart_unit", "order_unit"]),
        ]
        for price, expected, screens in cases:  # 데이터셋 한 줄 = 한 행
            with self.subTest(price=price):
                product = make_product(f"상품 {price}", category, price=price)  # Given
                seen = screen_prices(self.client, product.slug, tier="gold")  # When
                self.assertEqual({key: seen[key] for key in screens}, dict.fromkeys(screens, expected))  # Then

    # 기능: 줄 금액은 단가 × 수량이고, 합계는 줄 금액을 더한 값이다 (P3) · F-PRICING-003 · T-PRICING-003-FUNC-001
    def test_p3_line_and_total(self):
        category = make_category()
        # 정가 4,345원의 회원가는 3,910원이고, 지금의 반올림 계산과도 값이 같다
        walnut = make_product("회원가 3,910원 상품", category, price=4345)
        plain = make_product("회원가 4,500원 상품", category, price=5000)
        cases = [
            ([(walnut, 2)], ["7,820원"], "7,820원"),
            ([(walnut, 2), (plain, 1)], ["7,820원", "4,500원"], "12,320원"),
        ]
        for items, line_totals, total in cases:  # 데이터셋 한 줄 = 한 행
            with self.subTest(total=total):
                # Given
                set_tier(self.client, "gold")
                for product, quantity in items:
                    self.client.post(f"/cart/add/{product.slug}/", {"quantity": quantity})
                orders_before = Order.objects.count()
                # When
                cart = self.client.get("/cart/").content.decode("utf-8")
                done = self.client.post("/order/", follow=True).content.decode("utf-8")
                emptied = self.client.get("/cart/")
                # Then
                self.assertEqual([row["line_total"] for row in _rows(cart, "data-line")], line_totals)
                self.assertEqual(_text(cart, "cart-total"), total)
                self.assertEqual([row["line_total"] for row in _rows(done, "data-line")], line_totals)
                self.assertEqual(_text(done, "order-total"), total)
                self.assertEqual(Order.objects.count(), orders_before + 1)
                self.assertContains(emptied, "장바구니가 비어 있습니다.")

    # 기능: 헤더 배너의 할인율은 실제로 적용하는 할인율과 같다 (P4) · F-PRICING-004 · T-PRICING-004-FUNC-001
    def test_p4_banner_on_every_screen(self):
        product = make_product("상품", make_category(), price=5000)
        store = make_pickup_store()
        cases = [("gold", "골드", "골드 회원 10% 할인"), ("basic", "일반", "")]
        for tier, label, banner in cases:  # 데이터셋 한 줄 = 한 행(일반 행은 배너가 없는 반대쪽)
            with self.subTest(tier=tier):
                # Given
                set_tier(self.client, tier)
                self.client.post(f"/cart/add/{product.slug}/", {"quantity": 1})
                # When
                urls = ["/", "/products/", f"/products/{product.slug}/", "/cart/", "/reservations/new/"]
                pages = {url: self.client.get(url) for url in urls}
                pages["주문 완료"] = self.client.post("/order/", follow=True)
                with frozen_now("2026-12-01 14:00"):
                    pages["예약 완료"] = self.client.post(
                        "/reservations/new/",
                        {"store": store.pk, "product": product.slug, "quantity": 1,
                         "pickup_date": "2026-12-02", "pickup_time": "11:00"},
                    )
                # Then
                self.assertContains(pages["예약 완료"], "예약 완료")
                seen = {name: _text(page.content.decode("utf-8"), "member-banner") for name, page in pages.items()}
                self.assertEqual(seen, dict.fromkeys(pages, banner))
                for page in pages.values():
                    self.assertInHTML(f'<option value="{tier}" selected>{label}</option>', page.content.decode("utf-8"))

    # 기능: 머리글에서 회원 등급을 고른다 (P4) · F-COMMON-001 · T-COMMON-001-FUNC-001
    def test_p4_choose_tier_in_header(self):
        cases = [
            (None, "basic", "일반", ""),
            ("gold", "gold", "골드", "골드 회원 10% 할인"),
            ("basic", "basic", "일반", ""),
        ]
        for choice, tier, label, banner in cases:  # 고른 값 한 가지 = 한 행(None은 고르기 전)
            with self.subTest(choice=choice):
                # Given: 앞 행에서 고른 등급이 남아 있다
                if choice:
                    set_tier(self.client, choice)
                # When
                page = self.client.get("/").content.decode("utf-8")
                # Then
                self.assertInHTML(f'<option value="{tier}" selected>{label}</option>', page)
                self.assertEqual(_text(page, "member-banner"), banner)

    # 기능: 주문하면 주문 기록이 저장되고 장바구니가 비워진다 (P3) · F-COMMON-002 · T-COMMON-002-FUNC-001
    def test_p3_order_saved_and_cart_emptied(self):
        category = make_category()
        cases = [
            ("gold", 5000, 2, 1, "9,000원"),
            ("basic", 2995, 3, 1, "8,985원"),
            ("basic", 2995, 0, 0, ""),  # 빈 장바구니로 주문하면 저장되지 않는다
        ]
        for tier, price, quantity, saved, total in cases:  # 주문 한 가지 = 한 행
            with self.subTest(tier=tier, quantity=quantity):
                # Given
                set_tier(self.client, tier)
                if quantity:
                    product = make_product(f"상품 {tier}", category, price=price)
                    self.client.post(f"/cart/add/{product.slug}/", {"quantity": quantity})
                before = (Order.objects.count(), OrderLine.objects.count())
                # When
                done = self.client.post("/order/", follow=True).content.decode("utf-8")
                cart = self.client.get("/cart/")
                # Then
                self.assertEqual((Order.objects.count(), OrderLine.objects.count()), (before[0] + saved, before[1] + saved))
                self.assertEqual(_text(done, "order-total"), total)
                self.assertContains(cart, "장바구니가 비어 있습니다.")
