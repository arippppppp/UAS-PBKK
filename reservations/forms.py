from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.conf import settings
from django.utils import timezone
from .models import Reservation, Room, User
from .services.scheduler import validate_booking_request


class RegisterForm(UserCreationForm):
    full_name = forms.CharField(label="Nama Lengkap", max_length=100, required=True)
    unit_label = forms.CharField(
        label="Unit / Prodi (contoh sintetis)",
        max_length=80,
        required=False,
    )

    class Meta:
        model = User
        fields = ("username", "full_name", "email", "unit_label")

    def save(self, commit=True):
        user = super().save(commit=False)
        # Pencegahan privilege escalation: registrasi publik selalu MAHASISWA
        user.role = User.Role.MAHASISWA
        user.full_name = self.cleaned_data["full_name"]
        user.unit_label = self.cleaned_data.get("unit_label", "")
        if commit:
            user.save()
        return user


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ("code", "name", "building", "capacity", "facilities", "is_active")
        labels = {
            "code": "Kode Ruangan",
            "name": "Nama Ruangan",
            "building": "Gedung",
            "capacity": "Kapasitas Maksimum",
            "facilities": "Fasilitas",
            "is_active": "Aktif (dapat dipinjam)",
        }

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class ReservationForm(forms.ModelForm):
    start_time = forms.DateTimeField(
        label="Waktu Mulai",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
    )
    end_time = forms.DateTimeField(
        label="Waktu Selesai",
        widget=forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        input_formats=["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"],
    )

    class Meta:
        model = Reservation
        fields = ("room", "title", "purpose", "participant_count", "start_time", "end_time")
        labels = {
            "room": "Ruangan",
            "title": "Judul Kegiatan",
            "purpose": "Keperluan / Deskripsi Singkat",
            "participant_count": "Jumlah Peserta",
        }
        widgets = {
            "purpose": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = Room.objects.filter(is_active=True)

    def clean(self):
        cleaned = super().clean()
        room = cleaned.get("room")
        start = cleaned.get("start_time")
        end = cleaned.get("end_time")
        participants = cleaned.get("participant_count")

        if room and start and end and participants is not None:
            local_start = timezone.localtime(start) if timezone.is_aware(start) else start
            local_end = timezone.localtime(end) if timezone.is_aware(end) else end
            local_now = timezone.localtime(timezone.now())
            errors = validate_booking_request(
                start_time=local_start,
                end_time=local_end,
                participant_count=participants,
                room_capacity=room.capacity,
                now=local_now,
                open_hour=settings.BOOKING_OPEN_HOUR,
                close_hour=settings.BOOKING_CLOSE_HOUR,
                min_minutes=settings.BOOKING_MIN_MINUTES,
                max_minutes=settings.BOOKING_MAX_MINUTES,
            )
            for err in errors:
                self.add_error(None, err)
        return cleaned


class ReviewForm(forms.Form):
    ACTION_CHOICES = (
        ("APPROVE", "Setujui"),
        ("REJECT", "Tolak"),
    )
    action = forms.ChoiceField(choices=ACTION_CHOICES)
    review_note = forms.CharField(
        label="Catatan Pengelola",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2, "placeholder": "Wajib diisi jika menolak permohonan."}),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("action") == "REJECT" and not cleaned.get("review_note", "").strip():
            self.add_error("review_note", "Catatan alasan penolakan wajib diisi.")
        return cleaned
