CREATE TABLE IF NOT EXISTS patients(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL, UNIQUE(name,phone)
);
CREATE TABLE IF NOT EXISTS doctors(
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, specialty TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS slots(
 id INTEGER PRIMARY KEY, doctor_id INTEGER NOT NULL REFERENCES doctors,
 starts_at TEXT NOT NULL, UNIQUE(doctor_id,starts_at)
);
CREATE TABLE IF NOT EXISTS appointments(
 id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients,
 slot_id INTEGER NOT NULL REFERENCES slots,
 status TEXT NOT NULL CHECK(status IN ('booked','completed','cancelled'))
);
CREATE UNIQUE INDEX IF NOT EXISTS occupied ON appointments(slot_id) WHERE status != 'cancelled';
