"""
Pengujian unit murni Python untuk engine SmartConflictRecommender (scheduler.py).
Dapat dijalankan langsung tanpa instalasi Django:
    python -m unittest reservations.services.test_scheduler_standalone -v
"""
import unittest
from datetime import datetime
from reservations.services.scheduler import (
    BookingSlot,
    RoomSpec,
    find_conflicts,
    intervals_overlap,
    recommend_alternative_rooms,
    recommend_alternative_slots,
    validate_booking_request,
)


def dt(hour: int, minute: int = 0, day: int = 20) -> datetime:
    return datetime(2026, 12, day, hour, minute)


class SmartSchedulerTestCase(unittest.TestCase):
    def setUp(self):
        self.rooms = [
            RoomSpec(1, "R-101", "Lab Jaringan", "Gedung T", 30, True),
            RoomSpec(2, "R-102", "Ruang Seminar", "Gedung T", 80, True),
            RoomSpec(3, "R-103", "Ruang Diskusi", "Gedung T", 35, True),
            RoomSpec(4, "R-104", "Ruang Kelas", "Gedung A", 40, True),
            RoomSpec(5, "R-105", "Ruang Nonaktif", "Gedung A", 32, False),
        ]
        self.bookings = [
            BookingSlot(10, 1, dt(9, 0), dt(11, 0), "APPROVED", "Praktikum A"),
            BookingSlot(11, 1, dt(13, 0), dt(15, 0), "PENDING", "Rapat Pending"),
            BookingSlot(12, 3, dt(9, 30), dt(10, 30), "APPROVED", "Diskusi Himpunan"),
        ]

    def test_01_partial_overlap_detected(self):
        self.assertTrue(intervals_overlap(dt(9, 0), dt(11, 0), dt(10, 30), dt(12, 0)))

    def test_02_boundary_adjacent_booking_allowed(self):
        # Kasus batas: selesai 11:00 lalu mulai 11:00 TIDAK bentrok
        self.assertFalse(intervals_overlap(dt(9, 0), dt(11, 0), dt(11, 0), dt(13, 0)))
        conflicts = find_conflicts(1, dt(11, 0), dt(13, 0), self.bookings)
        self.assertEqual(conflicts, [])

    def test_03_one_minute_overlap_blocked(self):
        conflicts = find_conflicts(1, dt(10, 59), dt(12, 0), self.bookings)
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0].id, 10)

    def test_04_pending_booking_does_not_block_by_default(self):
        conflicts = find_conflicts(1, dt(13, 0), dt(15, 0), self.bookings)
        self.assertEqual(conflicts, [])

    def test_05_validation_rejects_past_and_invalid_duration(self):
        errs = validate_booking_request(
            dt(8, 0), dt(8, 15), 10, 30, now=dt(9, 0)
        )
        self.assertTrue(any("lewat" in e for e in errs))
        self.assertTrue(any("minimum" in e for e in errs))

    def test_06_validation_rejects_over_capacity_and_outside_hours(self):
        errs = validate_booking_request(
            dt(6, 30), dt(8, 0), 45, 30, now=dt(6, 0)
        )
        self.assertTrue(any("operasional" in e for e in errs))
        self.assertTrue(any("kapasitas" in e for e in errs))

    def test_07_validation_rejects_reversed_time(self):
        errs = validate_booking_request(dt(12, 0), dt(10, 0), 10, 30)
        self.assertEqual(len(errs), 1)
        self.assertIn("lebih besar", errs[0])

    def test_08_recommend_alternative_rooms_best_fit_excludes_inactive_and_conflicting(self):
        # Meminta R-101 (bentrok 09:00-11:00) untuk 25 peserta.
        # R-103 bentrok, R-105 nonaktif -> tersisa R-104 (kap 40, waste 15) lalu R-102 (kap 80, waste 55)
        recs = recommend_alternative_rooms(1, 25, dt(9, 0), dt(11, 0), self.rooms, self.bookings)
        self.assertEqual([r.code for r in recs], ["R-104", "R-102"])

    def test_09_recommend_alternative_slots_nearest_first(self):
        recs = recommend_alternative_slots(
            1, dt(9, 0), dt(11, 0), self.bookings, now=dt(7, 0), limit=3
        )
        self.assertEqual(recs[0], (dt(7, 0), dt(9, 0)))
        self.assertEqual(recs[1], (dt(11, 0), dt(13, 0)))
        for s, e in recs:
            self.assertEqual(find_conflicts(1, s, e, self.bookings), [])

    def test_10_valid_booking_returns_no_errors(self):
        errs = validate_booking_request(dt(11, 0), dt(13, 0), 25, 30, now=dt(8, 0))
        self.assertEqual(errs, [])


if __name__ == "__main__":
    unittest.main()
