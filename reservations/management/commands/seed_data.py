"""
Mengisi data contoh sintetis/anonim (bukan data pribadi nyata).
Kata sandi demo TIDAK disimpan di repository:
gunakan env DEMO_SEED_PASSWORD, argumen --password, atau biarkan sistem
membuat kata sandi acak sementara yang dicetak satu kali di terminal.
"""
import os
import secrets
from datetime import datetime, time, timedelta
from django.core.management.base import BaseCommand
from django.utils import timezone
from reservations.models import AuditLog, Reservation, Room, User


class Command(BaseCommand):
    help = "Isi data contoh sintetis untuk pengujian lokal RuangUNIB."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            type=str,
            default="",
            help="Kata sandi lokal untuk akun demo sintetis (opsional).",
        )

    def handle(self, *args, **options):
        pwd = options["password"] or os.environ.get("DEMO_SEED_PASSWORD", "").strip()
        generated = False
        if not pwd:
            pwd = secrets.token_urlsafe(10)
            generated = True

        pengelola, created_p = User.objects.get_or_create(
            username="pengelola_demo",
            defaults={
                "full_name": "Staf Pengelola Ruang (Sintetis)",
                "email": "pengelola@example.invalid",
                "role": User.Role.PENGELOLA,
                "unit_label": "Subbagian Sarana FT",
            },
        )
        if created_p:
            pengelola.set_password(pwd)
            pengelola.save()

        mhs1, created_m1 = User.objects.get_or_create(
            username="mhs_alpha",
            defaults={
                "full_name": "Mahasiswa Alpha (Sintetis)",
                "email": "alpha@example.invalid",
                "role": User.Role.MAHASISWA,
                "unit_label": "Prodi Informatika",
            },
        )
        if created_m1:
            mhs1.set_password(pwd)
            mhs1.save()

        mhs2, created_m2 = User.objects.get_or_create(
            username="mhs_beta",
            defaults={
                "full_name": "Mahasiswa Beta (Sintetis)",
                "email": "beta@example.invalid",
                "role": User.Role.MAHASISWA,
                "unit_label": "UKM Robotika",
            },
        )
        if created_m2:
            mhs2.set_password(pwd)
            mhs2.save()

        room_specs = [
            ("R-INF-101", "Lab Jaringan", "Gedung T", 30, "Proyektor, AC, 30 PC"),
            ("R-INF-102", "Lab Rekayasa Perangkat Lunak", "Gedung T", 36, "Proyektor, AC, Whiteboard"),
            ("R-FT-201", "Ruang Seminar Fakultas", "Gedung Dekanat", 80, "Sound System, Proyektor, AC"),
            ("R-FT-104", "Ruang Diskusi Kelompok", "Gedung A", 20, "TV Layar, Whiteboard, AC"),
        ]
        rooms = {}
        for code, name, building, cap, fac in room_specs:
            room, _ = Room.objects.get_or_create(
                code=code,
                defaults={"name": name, "building": building, "capacity": cap, "facilities": fac},
            )
            rooms[code] = room

        # Buat jadwal sintetis pada H+2 dari hari ini
        tz = timezone.get_current_timezone()
        target = (timezone.localdate() + timedelta(days=2))
        def aware(h, m=0):
            return timezone.make_aware(datetime.combine(target, time(h, m)), tz)

        if not Reservation.objects.exists():
            r1 = Reservation.objects.create(
                requester=mhs1,
                room=rooms["R-INF-101"],
                reviewer=pengelola,
                title="Workshop Git & Testing (Demo)",
                purpose="Pelatihan internal kelompok praktikum.",
                participant_count=25,
                start_time=aware(9, 0),
                end_time=aware(11, 0),
                status=Reservation.Status.APPROVED,
                review_note="Disetujui, harap jaga kebersihan lab.",
            )
            AuditLog.objects.create(reservation=r1, actor=mhs1, previous_status="", new_status="PENDING", note="Pengajuan demo.")
            AuditLog.objects.create(reservation=r1, actor=pengelola, previous_status="PENDING", new_status="APPROVED", note=r1.review_note)

            r2 = Reservation.objects.create(
                requester=mhs2,
                room=rooms["R-INF-102"],
                title="Rapat Koordinasi Riset (Demo)",
                purpose="Pembahasan timeline prototipe.",
                participant_count=18,
                start_time=aware(13, 0),
                end_time=aware(15, 0),
                status=Reservation.Status.PENDING,
            )
            AuditLog.objects.create(reservation=r2, actor=mhs2, previous_status="", new_status="PENDING", note="Pengajuan demo menunggu persetujuan.")

        self.stdout.write(self.style.SUCCESS("Data sintetis RuangUNIB berhasil dibuat."))
        self.stdout.write(f"Akun demo: pengelola_demo | mhs_alpha | mhs_beta")
        if generated and (created_p or created_m1 or created_m2):
            self.stdout.write(self.style.WARNING(f"Kata sandi acak sementara (simpan lokal saja): {pwd}"))
