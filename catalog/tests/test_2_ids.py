"""ID 검사: 매핑(notes/FEATURE_MAP.md)과 catalog 테스트 주석의 ID가 맞는지 본다."""

from django.test import SimpleTestCase

from catalog.tests import ids


class CatalogIdTest(SimpleTestCase):
    def test_ids_match_feature_map(self):
        errors = ids.check("catalog")
        self.assertEqual(errors, [], "\n".join(errors))
