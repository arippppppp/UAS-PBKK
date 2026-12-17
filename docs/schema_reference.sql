-- Referensi Skema Relasional RuangUNIB (dibangkitkan otomatis oleh Django migrate di runtime)
CREATE TABLE reservations_user (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username VARCHAR(150) UNIQUE NOT NULL,
    password VARCHAR(128) NOT NULL,
    full_name VARCHAR(100) NOT NULL DEFAULT '',
    role VARCHAR(12) NOT NULL DEFAULT 'MAHASISWA',
    unit_label VARCHAR(80) NOT NULL DEFAULT ''
);
CREATE TABLE reservations_room (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    code VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    building VARCHAR(80) NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity >= 1),
    facilities TEXT NOT NULL DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT 1,
    created_at DATETIME NOT NULL
);
CREATE TABLE reservations_reservation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    requester_id INTEGER NOT NULL REFERENCES reservations_user(id),
    room_id INTEGER NOT NULL REFERENCES reservations_room(id),
    reviewer_id INTEGER NULL REFERENCES reservations_user(id),
    title VARCHAR(120) NOT NULL,
    purpose TEXT NOT NULL DEFAULT '',
    participant_count INTEGER NOT NULL CHECK (participant_count >= 1),
    start_time DATETIME NOT NULL,
    end_time DATETIME NOT NULL,
    status VARCHAR(12) NOT NULL DEFAULT 'PENDING',
    review_note TEXT NOT NULL DEFAULT '',
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL
);
CREATE INDEX idx_room_time_status ON reservations_reservation (room_id, start_time, end_time, status);
CREATE TABLE reservations_auditlog (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reservation_id INTEGER NOT NULL REFERENCES reservations_reservation(id),
    actor_id INTEGER NULL REFERENCES reservations_user(id),
    previous_status VARCHAR(20) NOT NULL DEFAULT '',
    new_status VARCHAR(20) NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    timestamp DATETIME NOT NULL
);
