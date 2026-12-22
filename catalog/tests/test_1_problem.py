"""문제 1 재현 테스트: 목록을 여는 쿼리 수가 상품 수에 따라 늘어난다."""

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from catalog.tests.factories import make_category, make_products, make_store


class ProductListProblemTest(TestCase):
    def query_count(self):
        with CaptureQueriesContext(connection) as captured:
            self.assertEqual(self.client.get("/products/").status_code, 200)
        return len(captured.captured_queries)

    # 목록을 여는 쿼리 수가 상품 수와 무관하다
    def test_g1_query_count_does_not_grow(self):
        category = make_category("대량", "bulk", display_order=1)
        stores = [make_store(), make_store(), make_store(is_open=False)]
        make_products(5, category, stores)
        few = self.query_count()
        make_products(20, category, stores)
        many = self.query_count()
        message = f"상품 5개 → 쿼리 {few}개, 상품 25개 → 쿼리 {many}개({many - few}개 증가)"
        self.assertEqual(many, few, message)
        self.assertLessEqual(many, 8, message)
