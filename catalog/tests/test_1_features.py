"""문제 1 회귀 테스트: 상품 목록을 고치기 전후에 화면에 보이는 값이 그대로인지 확인한다."""

import re

from django.test import TestCase

from catalog.models import Review, Stock
from catalog.tests.factories import make_category, make_product, make_store
from catalog.tests.pages import by_name, names, read_rows


class ProductListFeatureTest(TestCase):
    def setUp(self):
        self.cake = make_category("케이크", "cake", display_order=1)
        self.main = make_store("본점")

    def rows(self, url="/products/"):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return read_rows(response.content)

    def row_count_label(self):
        html = self.client.get("/products/").content.decode("utf-8")
        return re.search(r'id="row-count">([^<]*)<', html).group(1)

    def detail_rating(self, slug):
        html = self.client.get(f"/products/{slug}/").content.decode("utf-8")
        return re.search(r"<h2>리뷰\s*<span[^>]*>(.*?)</span>", html, re.S).group(1).strip()

    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_active_products(self):
        for name in ["가", "나", "다"]:
            make_product(name, self.cake)
        make_product("중지", self.cake, is_active=False)
        self.assertEqual(names(self.rows()), ["가", "나", "다"])

    # 판매 중인 상품만 목록에 보인다
    def test_r1_only_inactive_shows_empty_message(self):
        make_product("중지", self.cake, is_active=False)
        response = self.client.get("/products/")
        self.assertEqual(read_rows(response.content), [])
        self.assertContains(response, "판매 중인 상품이 없습니다.")

    # 종류 순서대로, 같은 종류 안에서는 상품명 가나다순으로 나열한다
    def test_r2_order_by_category_then_name(self):
        bread = make_category("식빵", "bread", display_order=2)
        make_product("우유 식빵", bread)
        make_product("호두 롤", self.cake)
        make_product("녹차 롤", self.cake)
        self.assertEqual(names(self.rows()), ["녹차 롤", "호두 롤", "우유 식빵"])

    # 주요 재료는 가나다순 3개까지 보이고, 더 있으면 「외 N개」로 줄인다
    def test_r3_ingredients_around_three(self):
        cases = [
            ("재료0", [], ""),
            ("재료3", ["호두", "버터", "밀가루"], "밀가루, 버터, 호두"),
            ("재료4", ["호두", "버터", "밀가루", "설탕"], "밀가루, 버터, 설탕 외 1개"),
            ("재료5", ["호두", "버터", "밀가루", "설탕", "달걀"], "달걀, 밀가루, 버터 외 2개"),
        ]
        for name, ingredients, _ in cases:
            make_product(name, self.cake, ingredients=ingredients)
        rows = by_name(self.rows())
        for name, _, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(rows[name]["ingredients"], expected)

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_sold_out_boundary(self):
        make_product("행 없음", self.cake)
        make_product("0개", self.cake, stocks=[(self.main, 0)])
        make_product("1개", self.cake, stocks=[(self.main, 1)])
        rows = by_name(self.rows())
        self.assertEqual(rows["행 없음"]["stock"], "품절")
        self.assertEqual(rows["0개"]["stock"], "품절")
        self.assertEqual(rows["1개"]["stock"], "1개")

    # 재고는 영업 중인 매장만 더하고, 0이면 「품절」로 보인다
    def test_r4_closed_store_excluded(self):
        gangnam = make_store("강남점")
        closed = make_store("수원점", is_open=False)
        # 리뷰를 함께 둔다: 재고와 리뷰를 조인해 합계가 부풀려지는 코드를 잡는다
        make_product("섞임", self.cake, stocks=[(self.main, 3), (gangnam, 4), (closed, 10)], reviews=[4, 5])
        make_product("휴업만", self.cake, stocks=[(self.main, 0), (closed, 5)])
        rows = by_name(self.rows())
        self.assertEqual(rows["섞임"]["stock"], "7개")
        self.assertEqual(rows["휴업만"]["stock"], "품절")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_average_rounds_half_up_without_hidden(self):
        make_product("4.25", self.cake, reviews=[4, 4, 5, 4, (1, True)])
        make_product("4.24", self.cake, reviews=[4] * 19 + [5] * 6)
        make_product("5.0", self.cake, reviews=[5])
        rows = by_name(self.rows())
        self.assertEqual(rows["4.25"]["rating"], "4.3 (4)")
        self.assertEqual(rows["4.24"]["rating"], "4.2 (25)")
        self.assertEqual(rows["5.0"]["rating"], "5.0 (1)")

    # 별점은 숨김 리뷰를 뺀 평균과 리뷰 수로 보이고, 없으면 「리뷰 없음」이다
    def test_r5_no_visible_review(self):
        make_product("0개", self.cake)
        make_product("숨김만", self.cake, reviews=[(5, True)])
        make_product("1개", self.cake, reviews=[3])
        rows = by_name(self.rows())
        self.assertEqual(rows["0개"]["rating"], "리뷰 없음")
        self.assertEqual(rows["숨김만"]["rating"], "리뷰 없음")
        self.assertEqual(rows["1개"]["rating"], "3.0 (1)")

    # 상품명을 누르면 그 상품의 상세 화면으로 간다
    def test_r6_name_links_to_detail(self):
        make_product("호두 파운드", self.cake, slug="cake-001")
        row = self.rows()[0]
        self.assertEqual(row["name"], "호두 파운드")
        self.assertEqual(row["href"], "/products/cake-001/")
        self.assertEqual(self.client.get(row["href"]).status_code, 200)

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_stock_change_shows_next_request(self):
        gangnam = make_store("강남점")
        product = make_product("상품", self.cake, stocks=[(self.main, 3), (gangnam, 4)])
        self.assertEqual(self.rows()[0]["stock"], "7개")
        Stock.objects.filter(product=product, store=self.main).update(quantity=8)
        self.assertEqual(self.rows()[0]["stock"], "12개")

    # 재고 · 리뷰를 바꾸면 다음 요청에 바로 보인다
    def test_r7_review_change_shows_next_request(self):
        product = make_product("상품", self.cake, reviews=[4])
        self.assertEqual(self.rows()[0]["rating"], "4.0 (1)")
        Review.objects.create(product=product, rating=5)
        self.assertEqual(self.rows()[0]["rating"], "4.5 (2)")

    # 종류 칸에는 그 상품의 종류 이름이 보인다
    def test_r8_category_column(self):
        bread = make_category("식빵", "bread", display_order=2)
        make_product("롤", self.cake)
        make_product("우유 식빵", bread)
        rows = by_name(self.rows())
        self.assertEqual(rows["롤"]["category"], "케이크")
        self.assertEqual(rows["우유 식빵"]["category"], "식빵")

    # 정가는 세 자리마다 쉼표를 찍은 금액으로 보인다
    def test_r9_price_format(self):
        for price in [999, 1000, 4350]:
            make_product(str(price), self.cake, price=price)
        rows = by_name(self.rows())
        self.assertEqual(rows["999"]["price"], "999원")
        self.assertEqual(rows["1000"]["price"], "1,000원")
        self.assertEqual(rows["4350"]["price"], "4,350원")

    # 골드 회원에게만 회원가 칸이 보이고, 10원 미만을 버린다
    def test_r10_member_price_only_for_gold(self):
        make_product("5000", self.cake, price=5000)
        make_product("4350", self.cake, price=4350)
        for row in self.rows():
            self.assertNotIn("member_price", row)
        self.client.post("/member/tier/", {"tier": "gold"})
        rows = by_name(self.rows())
        self.assertEqual(rows["5000"]["member_price"], "4,500원")
        self.assertEqual(rows["4350"]["member_price"], "3,910원")

    # 상품 상세의 별점도 숨김 리뷰를 뺀 평균과 리뷰 수로 보인다
    def test_r11_detail_rating(self):
        make_product("평균", self.cake, slug="avg", reviews=[4, 4, 5, 4, (1, True)])
        make_product("숨김만", self.cake, slug="hidden", reviews=[(5, True)])
        self.assertEqual(self.detail_rating("avg"), "4.3 (4)")
        self.assertEqual(self.detail_rating("hidden"), "리뷰 없음")

    # 종류를 고르면 그 종류의 상품만 나오고, 없는 종류는 404다
    def test_r12_category_filter(self):
        bread = make_category("식빵", "bread", display_order=2)
        make_product("가 롤", self.cake)
        make_product("나 롤", self.cake)
        make_product("우유 식빵", bread)
        self.assertEqual(names(self.rows("/products/?category=cake")), ["가 롤", "나 롤"])
        self.assertEqual(self.client.get("/products/?category=nothing").status_code, 404)

    # 제목 옆의 상품 수는 목록에 보이는 줄 수와 같다
    def test_r13_row_count_label(self):
        self.assertEqual(self.row_count_label(), "0개")
        for name in ["가", "나", "다"]:
            make_product(name, self.cake)
        make_product("중지", self.cake, is_active=False)
        self.assertEqual(self.row_count_label(), "3개")

    # 판매 중인 상품은 페이지를 나누지 않고 모두 보인다
    def test_r14_all_products_on_one_page(self):
        for i in range(101):
            make_product(f"상품 {i:03d}", self.cake)
        self.assertEqual(len(self.rows()), 101)
