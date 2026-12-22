"""ID 검사: 매핑(notes/FEATURE_MAP.md)과 reservations 테스트 주석의 ID가 맞는지 본다."""

from django.test import SimpleTestCase

from catalog.tests import ids


class ReservationIdTest(SimpleTestCase):
    def test_ids_match_feature_map(self):
        errors = ids.check("reservations")
        self.assertEqual(errors, [], "\n".join(errors))
