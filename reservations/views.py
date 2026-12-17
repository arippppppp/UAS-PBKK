from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, ProtectedError, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .decorators import pengelola_required
from .forms import RegisterForm, ReservationForm, ReviewForm, RoomForm
from .models import AuditLog, Reservation, Room
from .services.scheduler import (
    BookingSlot,
    RoomSpec,
    find_conflicts,
    recommend_alternative_rooms,
    recommend_alternative_slots,
)


def _load_scheduler_snapshot(target_date, exclude_id=None):
    """Mengambil snapshot ruangan & booking hari target untuk engine scheduler."""
    rooms = [
        RoomSpec(r.id, r.code, r.name, r.building, r.capacity, r.is_active)
        for r in Room.objects.filter(is_active=True)
    ]
    qs = Reservation.objects.filter(
        status=Reservation.Status.APPROVED,
        start_time__date=target_date,
    )
    if exclude_id is not None:
        qs = qs.exclude(id=exclude_id)
    bookings = [
        BookingSlot(
            b.id,
            b.room_id,
            timezone.localtime(b.start_time),
            timezone.localtime(b.end_time),
            b.status,
            b.title,
        )
        for b in qs
    ]
    return rooms, bookings


def _log_status(reservation, actor, prev_status, new_status, note=""):
    AuditLog.objects.create(
        reservation=reservation,
        actor=actor,
        previous_status=prev_status,
        new_status=new_status,
        note=note,
    )


def register_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Akun berhasil dibuat sebagai Mahasiswa.")
        return redirect("dashboard")
    return render(request, "registration/register.html", {"form": form})


@login_required
def dashboard_view(request):
    user = request.user
    base_qs = Reservation.objects.select_related("room", "requester", "reviewer")
    if user.is_pengelola:
        stats = base_qs.aggregate(
            total=Count("id"),
            pending=Count("id", filter=Q(status=Reservation.Status.PENDING)),
            approved=Count("id", filter=Q(status=Reservation.Status.APPROVED)),
            rejected=Count("id", filter=Q(status=Reservation.Status.REJECTED)),
        )
        pending_queue = base_qs.filter(status=Reservation.Status.PENDING).order_by("start_time")[:8]
        recent_list = base_qs.order_by("-created_at")[:8]
    else:
        mine = base_qs.filter(requester=user)
        stats = mine.aggregate(
            total=Count("id"),
            pending=Count("id", filter=Q(status=Reservation.Status.PENDING)),
            approved=Count("id", filter=Q(status=Reservation.Status.APPROVED)),
            rejected=Count("id", filter=Q(status=Reservation.Status.REJECTED)),
        )
        pending_queue = mine.filter(status=Reservation.Status.PENDING).order_by("start_time")[:8]
        recent_list = mine.order_by("-created_at")[:8]

    return render(
        request,
        "reservations/dashboard.html",
        {
            "stats": stats,
            "pending_queue": pending_queue,
            "recent_list": recent_list,
            "active_rooms": Room.objects.filter(is_active=True).count(),
        },
    )


# ---------- CRUD RUANGAN (Khusus Pengelola untuk mutasi) ----------
@login_required
def room_list_view(request):
    q = request.GET.get("q", "").strip()
    rooms = Room.objects.all()
    if not request.user.is_pengelola:
        rooms = rooms.filter(is_active=True)
    if q:
        rooms = rooms.filter(Q(code__icontains=q) | Q(name__icontains=q) | Q(building__icontains=q))
    return render(request, "reservations/room_list.html", {"rooms": rooms, "q": q})


@pengelola_required
def room_create_view(request):
    form = RoomForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        room = form.save()
        messages.success(request, f"Ruangan {room.code} berhasil ditambahkan.")
        return redirect("room_list")
    return render(request, "reservations/room_form.html", {"form": form, "mode": "Tambah"})


@pengelola_required
def room_edit_view(request, pk):
    room = get_object_or_404(Room, pk=pk)
    form = RoomForm(request.POST or None, instance=room)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, f"Ruangan {room.code} berhasil diperbarui.")
        return redirect("room_list")
    return render(request, "reservations/room_form.html", {"form": form, "mode": "Ubah", "room": room})


@pengelola_required
def room_delete_view(request, pk):
    room = get_object_or_404(Room, pk=pk)
    if request.method == "POST":
        try:
            code = room.code
            room.delete()
            messages.success(request, f"Ruangan {code} telah dihapus.")
        except ProtectedError:
            room.is_active = False
            room.save(update_fields=["is_active"])
            messages.warning(
                request,
                f"Ruangan {room.code} memiliki riwayat reservasi sehingga dinonaktifkan.",
            )
        return redirect("room_list")
    return render(request, "reservations/confirm_delete.html", {"object": room, "type_label": "Ruangan"})


# ---------- CRUD & WORKFLOW RESERVASI ----------
@login_required
def reservation_list_view(request):
    status_filter = request.GET.get("status", "").strip()
    qs = Reservation.objects.select_related("room", "requester", "reviewer")
    if not request.user.is_pengelola:
        qs = qs.filter(requester=request.user)
    if status_filter in dict(Reservation.Status.choices):
        qs = qs.filter(status=status_filter)
    return render(
        request,
        "reservations/reservation_list.html",
        {
            "reservations": qs,
            "status_filter": status_filter,
            "status_choices": Reservation.Status.choices,
        },
    )


@login_required
def reservation_create_view(request):
    form = ReservationForm(request.POST or None)
    conflicts = []
    alt_rooms = []
    alt_slots = []

    if request.method == "POST" and form.is_valid():
        room = form.cleaned_data["room"]
        start = timezone.localtime(form.cleaned_data["start_time"])
        end = timezone.localtime(form.cleaned_data["end_time"])
        participants = form.cleaned_data["participant_count"]

        rooms_snap, bookings_snap = _load_scheduler_snapshot(start.date())
        conflicts = find_conflicts(room.id, start, end, bookings_snap)

        if conflicts:
            alt_rooms = recommend_alternative_rooms(
                room.id, participants, start, end, rooms_snap, bookings_snap, limit=3
            )
            alt_slots = recommend_alternative_slots(
                room.id,
                start,
                end,
                bookings_snap,
                now=timezone.localtime(timezone.now()),
                open_hour=settings.BOOKING_OPEN_HOUR,
                close_hour=settings.BOOKING_CLOSE_HOUR,
                step_minutes=settings.BOOKING_SLOT_STEP_MINUTES,
                limit=3,
            )
            messages.warning(
                request,
                "Jadwal bentrok dengan reservasi yang sudah disetujui. Silakan pilih rekomendasi alternatif di bawah.",
            )
        else:
            with transaction.atomic():
                reservation = form.save(commit=False)
                reservation.requester = request.user
                reservation.status = Reservation.Status.PENDING
                reservation.save()
                _log_status(
                    reservation,
                    request.user,
                    "",
                    Reservation.Status.PENDING,
                    "Pengajuan reservasi dibuat oleh pemohon.",
                )
            messages.success(
                request,
                "Permohonan reservasi berhasil diajukan dan menunggu persetujuan pengelola.",
            )
            return redirect("reservation_detail", pk=reservation.pk)

    return render(
        request,
        "reservations/reservation_form.html",
        {
            "form": form,
            "mode": "Ajukan",
            "conflicts": conflicts,
            "alt_rooms": alt_rooms,
            "alt_slots": alt_slots,
        },
    )


@login_required
def reservation_edit_view(request, pk):
    reservation = get_object_or_404(Reservation, pk=pk)
    if not request.user.is_pengelola and reservation.requester_id != request.user.id:
        raise PermissionDenied("Anda tidak berhak mengubah reservasi milik pengguna lain.")
    if reservation.status != Reservation.Status.PENDING:
        messages.error(request, "Hanya reservasi berstatus PENDING yang dapat diubah.")
        return redirect("reservation_detail", pk=reservation.pk)

    form = ReservationForm(request.POST or None, instance=reservation)
    conflicts, alt_rooms, alt_slots = [], [], []
    if request.method == "POST" and form.is_valid():
        room = form.cleaned_data["room"]
        start = timezone.localtime(form.cleaned_data["start_time"])
        end = timezone.localtime(form.cleaned_data["end_time"])
        participants = form.cleaned_data["participant_count"]

        rooms_snap, bookings_snap = _load_scheduler_snapshot(start.date(), exclude_id=reservation.id)
        conflicts = find_conflicts(room.id, start, end, bookings_snap, exclude_booking_id=reservation.id)
        if conflicts:
            alt_rooms = recommend_alternative_rooms(
                room.id, participants, start, end, rooms_snap, bookings_snap, limit=3
            )
            alt_slots = recommend_alternative_slots(
                room.id, start, end, bookings_snap, now=timezone.localtime(timezone.now()), limit=3
            )
            messages.warning(request, "Perubahan jadwal bentrok dengan reservasi yang sudah disetujui.")
        else:
            with transaction.atomic():
                form.save()
                _log_status(
                    reservation,
                    request.user,
                    Reservation.Status.PENDING,
                    Reservation.Status.PENDING,
                    "Detail permohonan diperbarui sebelum ditinjau.",
                )
            messages.success(request, "Permohonan reservasi berhasil diperbarui.")
            return redirect("reservation_detail", pk=reservation.pk)

    return render(
        request,
        "reservations/reservation_form.html",
        {
            "form": form,
            "mode": "Ubah",
            "reservation": reservation,
            "conflicts": conflicts,
            "alt_rooms": alt_rooms,
            "alt_slots": alt_slots,
        },
    )


@login_required
def reservation_detail_view(request, pk):
    reservation = get_object_or_404(
        Reservation.objects.select_related("room", "requester", "reviewer"), pk=pk
    )
    if not request.user.is_pengelola and reservation.requester_id != request.user.id:
        raise PermissionDenied("Anda tidak memiliki izin melihat reservasi ini.")
    audit_logs = reservation.audit_logs.select_related("actor").all()
    review_form = ReviewForm() if (request.user.is_pengelola and reservation.status == Reservation.Status.PENDING) else None
    return render(
        request,
        "reservations/reservation_detail.html",
        {
            "reservation": reservation,
            "audit_logs": audit_logs,
            "review_form": review_form,
        },
    )


@login_required
def reservation_cancel_view(request, pk):
    reservation = get_object_or_404(Reservation, pk=pk)
    if not request.user.is_pengelola and reservation.requester_id != request.user.id:
        raise PermissionDenied("Anda tidak berhak membatalkan reservasi pengguna lain.")
    if request.method == "POST":
        if reservation.status in (Reservation.Status.PENDING, Reservation.Status.APPROVED):
            with transaction.atomic():
                prev = reservation.status
                reservation.status = Reservation.Status.CANCELLED
                reservation.save(update_fields=["status", "updated_at"])
                _log_status(
                    reservation,
                    request.user,
                    prev,
                    Reservation.Status.CANCELLED,
                    "Dibatalkan oleh pemohon/pengelola.",
                )
            messages.success(request, "Reservasi berhasil dibatalkan.")
        else:
            messages.info(request, "Reservasi sudah dalam status akhir.")
    return redirect("reservation_detail", pk=reservation.pk)


@pengelola_required
def reservation_review_view(request, pk):
    if request.method != "POST":
        return redirect("reservation_detail", pk=pk)

    form = ReviewForm(request.POST)
    if not form.is_valid():
        for errs in form.errors.values():
            for err in errs:
                messages.error(request, err)
        return redirect("reservation_detail", pk=pk)

    action = form.cleaned_data["action"]
    note = form.cleaned_data["review_note"].strip()

    with transaction.atomic():
        reservation = get_object_or_404(
            Reservation.objects.select_for_update(), pk=pk
        )
        if reservation.status != Reservation.Status.PENDING:
            messages.error(request, "Permohonan ini sudah diproses sebelumnya.")
            return redirect("reservation_detail", pk=pk)

        prev = reservation.status
        if action == "APPROVE":
            # Atomic Conflict Guard: cegah double-booking saat persetujuan
            start = timezone.localtime(reservation.start_time)
            _, bookings_snap = _load_scheduler_snapshot(start.date(), exclude_id=reservation.id)
            conflicts = find_conflicts(
                reservation.room_id,
                start,
                timezone.localtime(reservation.end_time),
                bookings_snap,
                exclude_booking_id=reservation.id,
            )
            if conflicts:
                messages.error(
                    request,
                    "Gagal menyetujui: jadwal sudah bentrok dengan reservasi lain yang disetujui lebih dulu.",
                )
                return redirect("reservation_detail", pk=pk)
            reservation.status = Reservation.Status.APPROVED
            default_note = "Permohonan disetujui oleh pengelola."
        else:
            reservation.status = Reservation.Status.REJECTED
            default_note = "Permohonan ditolak."

        reservation.reviewer = request.user
        reservation.review_note = note or default_note
        reservation.save(update_fields=["status", "reviewer", "review_note", "updated_at"])
        _log_status(
            reservation,
            request.user,
            prev,
            reservation.status,
            reservation.review_note,
        )

    messages.success(
        request,
        f"Status reservasi diubah menjadi {reservation.get_status_display()}.",
    )
    return redirect("reservation_detail", pk=pk)


def error_403(request, exception=None):
    return render(request, "reservations/error.html", {"code": 403, "message": "Anda tidak memiliki izin untuk mengakses halaman ini."}, status=403)


def error_404(request, exception=None):
    return render(request, "reservations/error.html", {"code": 404, "message": "Halaman atau data yang Anda cari tidak ditemukan."}, status=404)
