"""
SmartConflictRecommender - Kontribusi Orisinal RuangUNIB.

Modul murni Python (bebas ketergantungan Django ORM) agar mudah diuji unit
secara cepat dan deterministik. Menyediakan:
1. Validasi aturan operasional & kapasitas ruangan.
2. Deteksi bentrok interval boundary-safe:
   overlap <=> (start_a < end_b) and (start_b < end_a)
   Sehingga reservasi bersebelahan persis (08:00-10:00 & 10:00-12:00) DIIZINKAN.
3. Rekomendasi hingga 3 ruangan alternatif dengan skor best-fit capacity
   (selisih capacity - participant_count terkecil) yang bebas bentrok.
4. Rekomendasi hingga 3 slot waktu alternatif berdurasi sama pada hari yang sama.
"""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class RoomSpec:
    id: int
    code: str
    name: str
    building: str
    capacity: int
    is_active: bool = True


@dataclass(frozen=True)
class BookingSlot:
    id: int
    room_id: int
    start_time: datetime
    end_time: datetime
    status: str  # "APPROVED", "PENDING", "REJECTED", "CANCELLED"
    title: str = ""


def intervals_overlap(
    start_a: datetime,
    end_a: datetime,
    start_b: datetime,
    end_b: datetime,
) -> bool:
    """Return True hanya jika dua interval benar-benar bertumpuk (> 0 detik)."""
    return start_a < end_b and start_b < end_a


def validate_booking_request(
    start_time: datetime,
    end_time: datetime,
    participant_count: int,
    room_capacity: int,
    now: Optional[datetime] = None,
    open_hour: int = 7,
    close_hour: int = 21,
    min_minutes: int = 30,
    max_minutes: int = 360,
) -> List[str]:
    """Mengembalikan daftar pesan kesalahan validasi (kosong jika valid)."""
    errors: List[str] = []

    if start_time >= end_time:
        errors.append("Waktu selesai harus lebih besar dari waktu mulai.")
        return errors

    if start_time.date() != end_time.date():
        errors.append("Reservasi harus dimulai dan berakhir pada tanggal yang sama.")

    if now is not None and start_time < now:
        errors.append("Tidak dapat mengajukan reservasi untuk waktu yang sudah lewat.")

    duration_minutes = (end_time - start_time).total_seconds() / 60.0
    if duration_minutes < min_minutes:
        errors.append(f"Durasi minimum reservasi adalah {min_minutes} menit.")
    if duration_minutes > max_minutes:
        errors.append(f"Durasi maksimum reservasi adalah {max_minutes} menit.")

    op_open = time(open_hour, 0)
    op_close = time(close_hour, 0)
    if start_time.time() < op_open or end_time.time() > op_close:
        errors.append(
            f"Jam operasional reservasi adalah {open_hour:02d}:00 - {close_hour:02d}:00."
        )

    if participant_count <= 0:
        errors.append("Jumlah peserta harus lebih dari 0.")
    elif participant_count > room_capacity:
        errors.append(
            f"Jumlah peserta ({participant_count}) melebihi kapasitas ruangan ({room_capacity})."
        )

    return errors


def find_conflicts(
    room_id: int,
    start_time: datetime,
    end_time: datetime,
    existing_bookings: Sequence[BookingSlot],
    blocking_statuses: Tuple[str, ...] = ("APPROVED",),
    exclude_booking_id: Optional[int] = None,
) -> List[BookingSlot]:
    """Mengembalikan semua reservasi aktif yang bentrok pada ruangan & interval tertentu."""
    conflicts: List[BookingSlot] = []
    for b in existing_bookings:
        if exclude_booking_id is not None and b.id == exclude_booking_id:
            continue
        if b.room_id != room_id or b.status not in blocking_statuses:
            continue
        if intervals_overlap(start_time, end_time, b.start_time, b.end_time):
            conflicts.append(b)
    return sorted(conflicts, key=lambda item: item.start_time)


def recommend_alternative_rooms(
    requested_room_id: int,
    participant_count: int,
    start_time: datetime,
    end_time: datetime,
    rooms: Sequence[RoomSpec],
    existing_bookings: Sequence[BookingSlot],
    limit: int = 3,
) -> List[RoomSpec]:
    """
    Strategi Best-Fit Capacity Matching:
    memilih ruangan aktif lain yang cukup untuk participant_count, bebas bentrok,
    diurutkan berdasarkan sisa kursi terkecil agar ruangan besar tidak terbuang sia-sia.
    """
    candidates: List[Tuple[int, str, RoomSpec]] = []
    for room in rooms:
        if room.id == requested_room_id or not room.is_active:
            continue
        if room.capacity < participant_count:
            continue
        if not find_conflicts(room.id, start_time, end_time, existing_bookings):
            waste = room.capacity - participant_count
            candidates.append((waste, room.code, room))

    candidates.sort(key=lambda item: (item[0], item[1]))
    return [item[2] for item in candidates[:limit]]


def recommend_alternative_slots(
    room_id: int,
    requested_start: datetime,
    requested_end: datetime,
    existing_bookings: Sequence[BookingSlot],
    now: Optional[datetime] = None,
    open_hour: int = 7,
    close_hour: int = 21,
    step_minutes: int = 30,
    limit: int = 3,
) -> List[Tuple[datetime, datetime]]:
    """
    Mencari hingga `limit` slot waktu kosong terdekat di hari yang sama
    dengan durasi sama, diurutkan berdasarkan kedekatan terhadap jam pilihan pengguna.
    """
    duration = requested_end - requested_start
    if duration <= timedelta(0):
        return []

    day_open = datetime.combine(
        requested_start.date(), time(open_hour, 0), tzinfo=requested_start.tzinfo
    )
    day_close = datetime.combine(
        requested_start.date(), time(close_hour, 0), tzinfo=requested_start.tzinfo
    )

    candidates: List[Tuple[float, datetime, datetime]] = []
    cursor = day_open
    step = timedelta(minutes=step_minutes)
    while cursor + duration <= day_close:
        slot_end = cursor + duration
        # Lewati slot masa lalu dan slot identik yang sedang bentrok
        if now is not None and cursor < now:
            cursor += step
            continue
        if cursor == requested_start:
            cursor += step
            continue
        if not find_conflicts(room_id, cursor, slot_end, existing_bookings):
            distance = abs((cursor - requested_start).total_seconds())
            candidates.append((distance, cursor, slot_end))
        cursor += step

    candidates.sort(key=lambda item: (item[0], item[1]))
    return [(s, e) for _, s, e in candidates[:limit]]
