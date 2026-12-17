from django.contrib.auth.models import AbstractUser
from django.core.validators import MinValueValidator
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        MAHASISWA = "MAHASISWA", "Mahasiswa"
        PENGELOLA = "PENGELOLA", "Pengelola Ruang"

    full_name = models.CharField(max_length=100, blank=True)
    role = models.CharField(
        max_length=12,
        choices=Role.choices,
        default=Role.MAHASISWA,
    )
    unit_label = models.CharField(
        max_length=80,
        blank=True,
        help_text="Contoh unit sintetis: Prodi Informatika, Himpunan, Lab.",
    )

    @property
    def is_pengelola(self) -> bool:
        return self.role == self.Role.PENGELOLA or self.is_superuser

    def display_name(self) -> str:
        return self.full_name.strip() or self.username

    def __str__(self) -> str:
        return f"{self.display_name()} ({self.get_role_display()})"


class Room(models.Model):
    code = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)
    building = models.CharField(max_length=80)
    capacity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    facilities = models.TextField(blank=True, help_text="Pisahkan dengan koma.")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["building", "code"]

    def __str__(self) -> str:
        return f"{self.code} - {self.name} (Kap. {self.capacity})"


class Reservation(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Menunggu Persetujuan"
        APPROVED = "APPROVED", "Disetujui"
        REJECTED = "REJECTED", "Ditolak"
        CANCELLED = "CANCELLED", "Dibatalkan"

    requester = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="reservations_requested",
    )
    room = models.ForeignKey(
        Room,
        on_delete=models.PROTECT,
        related_name="reservations",
    )
    reviewer = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reservations_reviewed",
    )
    title = models.CharField(max_length=120)
    purpose = models.TextField(blank=True)
    participant_count = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
    )
    review_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_time"]
        indexes = [
            models.Index(
                fields=["room", "start_time", "end_time", "status"],
                name="idx_room_time_status",
            )
        ]

    def __str__(self) -> str:
        return f"{self.title} @ {self.room.code} [{self.status}]"


class AuditLog(models.Model):
    reservation = models.ForeignKey(
        Reservation,
        on_delete=models.CASCADE,
        related_name="audit_logs",
    )
    actor = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name="audit_actions",
    )
    previous_status = models.CharField(max_length=20, blank=True)
    new_status = models.CharField(max_length=20)
    note = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp", "-id"]

    def __str__(self) -> str:
        return f"#{self.reservation_id}: {self.previous_status or 'NEW'} -> {self.new_status}"
