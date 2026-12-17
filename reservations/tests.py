"""
Pengujian otomatis end-to-end Django untuk RuangUNIB (8 test cases).
Jalankan: python manage.py test reservations -v 2
"""
import secrets
from datetime import datetime, time, timedelta
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from .models import AuditLog, Reservation, Room, User


class RuangUNIBWorkflowTests(TestCase):
    def setUp(self):
        pw = secrets.token_urlsafe(12)
        self.pw = pw
        self.pengelola = User.objects.create_user(
            username="admin_uji", password=pw, role=User.Role.PENGELOLA, full_name="Admin Uji"
        )
        self.mhs1 = User.objects.create_user(
            username="mhs1_uji", password=pw, role=User.Role.MAHASISWA, full_name="Mhs 1"
        )
        self.mhs2 = User.objects.create_user(
            username="mhs2_uji", password=pw, role=User.Role.MAHASISWA, full_name="Mhs 2"
        )
        self.room1 = Room.objects.create(code="R-01", name="Lab Satu", building="G1", capacity=30)
        self.room2 = Room.objects.create(code="R-02", name="Kelas Dua", building="G1", capacity=35)
        self.room3 = Room.objects.create(code="R-03", name="Aula", building="G2", capacity=100)

        self.tz = timezone.get_current_timezone()
        self.day = timezone.localdate() + timedelta(days=3)

    def dt_str(self, h, m=0):
        return f"{self.day.isoformat()}T{h:02d}:{m:02d}"

    def dt_aware(self, h, m=0):
        return timezone.make_aware(datetime.combine(self.day, time(h, m)), self.tz)

    def test_01_normal_reservation_creates_pending_and_audit(self):
        self.client.force_login(self.mhs1)
        resp = self.client.post(reverse("reservation_create"), {
            "room": self.room1.id,
            "title": "Rapat Proyek",
            "purpose": "Diskusi sprint",
            "participant_count": 20,
            "start_time": self.dt_str(9, 0),
            "end_time": self.dt_str(11, 0),
        })
        self.assertEqual(resp.status_code, 302)
        res = Reservation.objects.get(title="Rapat Proyek")
        self.assertEqual(res.status, Reservation.Status.PENDING)
        self.assertEqual(AuditLog.objects.filter(reservation=res).count(), 1)

    def test_02_conflict_triggers_recommendations_not_saved(self):
        Reservation.objects.create(
            requester=self.mhs1, room=self.room1, title="Existing",
            participant_count=20, start_time=self.dt_aware(9, 0), end_time=self.dt_aware(11, 0),
            status=Reservation.Status.APPROVED,
        )
        self.client.force_login(self.mhs2)
        resp = self.client.post(reverse("reservation_create"), {
            "room": self.room1.id,
            "title": "Bentrok",
            "purpose": "Tes bentrok",
            "participant_count": 25,
            "start_time": self.dt_str(10, 0),
            "end_time": self.dt_str(12, 0),
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Reservation.objects.filter(title="Bentrok").exists())
        self.assertEqual(resp.context["alt_rooms"][0].code, "R-02")
        self.assertTrue(len(resp.context["alt_slots"]) >= 1)

    def test_03_boundary_adjacent_slot_allowed(self):
        Reservation.objects.create(
            requester=self.mhs1, room=self.room1, title="Sesi Pagi",
            participant_count=10, start_time=self.dt_aware(8, 0), end_time=self.dt_aware(10, 0),
            status=Reservation.Status.APPROVED,
        )
        self.client.force_login(self.mhs2)
        resp = self.client.post(reverse("reservation_create"), {
            "room": self.room1.id,
            "title": "Sesi Siang Bersebelahan",
            "purpose": "Edge case",
            "participant_count": 10,
            "start_time": self.dt_str(10, 0),
            "end_time": self.dt_str(12, 0),
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(Reservation.objects.filter(title="Sesi Siang Bersebelahan").exists())

    def test_04_invalid_over_capacity_rejected(self):
        self.client.force_login(self.mhs1)
        resp = self.client.post(reverse("reservation_create"), {
            "room": self.room1.id,
            "title": "Terlalu Ramai",
            "purpose": "Uji validasi",
            "participant_count": 50,
            "start_time": self.dt_str(13, 0),
            "end_time": self.dt_str(15, 0),
        })
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(Reservation.objects.filter(title="Terlalu Ramai").exists())

    def test_05_unauthorized_mahasiswa_cannot_manage_rooms(self):
        self.client.force_login(self.mhs1)
        resp = self.client.get(reverse("room_create"))
        self.assertEqual(resp.status_code, 403)

    def test_06_unauthorized_mahasiswa_cannot_approve_or_view_others(self):
        res = Reservation.objects.create(
            requester=self.mhs1, room=self.room1, title="Milik Mhs1",
            participant_count=10, start_time=self.dt_aware(14, 0), end_time=self.dt_aware(16, 0),
            status=Reservation.Status.PENDING,
        )
        self.client.force_login(self.mhs2)
        self.assertEqual(self.client.get(reverse("reservation_detail", args=[res.id])).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("reservation_review", args=[res.id]), {"action": "APPROVE"}).status_code,
            403,
        )

    def test_07_pengelola_approval_blocks_second_conflicting_pending(self):
        r_a = Reservation.objects.create(
            requester=self.mhs1, room=self.room1, title="Req A",
            participant_count=10, start_time=self.dt_aware(9, 0), end_time=self.dt_aware(11, 0),
            status=Reservation.Status.PENDING,
        )
        r_b = Reservation.objects.create(
            requester=self.mhs2, room=self.room1, title="Req B",
            participant_count=10, start_time=self.dt_aware(10, 0), end_time=self.dt_aware(12, 0),
            status=Reservation.Status.PENDING,
        )
        self.client.force_login(self.pengelola)
        self.client.post(reverse("reservation_review", args=[r_a.id]), {"action": "APPROVE"})
        self.client.post(reverse("reservation_review", args=[r_b.id]), {"action": "APPROVE"})
        r_a.refresh_from_db()
        r_b.refresh_from_db()
        self.assertEqual(r_a.status, Reservation.Status.APPROVED)
        self.assertEqual(r_b.status, Reservation.Status.PENDING)

    def test_08_reject_requires_note(self):
        res = Reservation.objects.create(
            requester=self.mhs1, room=self.room1, title="Perlu Alasan",
            participant_count=10, start_time=self.dt_aware(15, 0), end_time=self.dt_aware(17, 0),
            status=Reservation.Status.PENDING,
        )
        self.client.force_login(self.pengelola)
        self.client.post(reverse("reservation_review", args=[res.id]), {"action": "REJECT", "review_note": ""})
        res.refresh_from_db()
        self.assertEqual(res.status, Reservation.Status.PENDING)
