import sqlite3
from contextlib import asynccontextmanager, contextmanager, closing
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator

ROOT = Path(__file__).parent
DB = ROOT / "clinic.db"


@contextmanager
def database(write=False):
    with closing(sqlite3.connect(DB, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                if write:
                    db.execute("BEGIN IMMEDIATE")
                yield db
        except sqlite3.IntegrityError:
            raise HTTPException(409, "Duplicate, occupied slot or invalid record reference.") from None


def initialize():
    with database() as db:
        db.executescript((ROOT / "schema.sql").read_text())
        db.execute("BEGIN IMMEDIATE")
        if db.execute("PRAGMA user_version").fetchone()[0] == 0:
            for name, specialty in [("Dr. Mira Shah", "General medicine"),
                                    ("Dr. Arjun Rao", "Dermatology"),
                                    ("Dr. Tara Sen", "Paediatrics")]:
                doctor = db.execute("INSERT INTO doctors(name,specialty) VALUES (?,?)",
                                    (name, specialty)).lastrowid
                for i in range(1, 15):
                    day = datetime.now().date() + timedelta(days=i)
                    if day.weekday() != 6:
                        for hour in ("09:00", "09:30", "10:00", "11:30", "14:00", "15:30"):
                            db.execute("INSERT INTO slots(doctor_id,starts_at) VALUES (?,?)",
                                       (doctor, f"{day}T{hour}"))
            db.execute("PRAGMA user_version=1")


@asynccontextmanager
async def lifespan(app):
    initialize()
    yield


app = FastAPI(title="Willow Clinic", lifespan=lifespan,
              description="Local demo. Half-hour appointments in clinic server time. Use fictional data only.")


class Person(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    name: str = Field(min_length=1, max_length=100)


class Doctor(Person):
    specialty: str = Field(min_length=1, max_length=80)


class Patient(Person):
    phone: str = Field(pattern=r"^\+?[0-9]{7,15}$")


class Slot(BaseModel):
    doctor_id: PositiveInt
    starts_at: str = Field(pattern=r"^\d{4}-\d\d-\d\dT\d\d:(00|30)$", examples=["2030-01-01T09:30"])

    @field_validator("starts_at")
    @classmethod
    def valid_date(cls, value):
        datetime.strptime(value, "%Y-%m-%dT%H:%M")
        return value


class Appointment(BaseModel):
    patient_id: PositiveInt
    slot_id: PositiveInt
    status: Literal["booked", "cancelled", "completed"] = "booked"


class RequestBooking(Patient):
    slot_id: PositiveInt


def lookup(db, table, key):
    row = db.execute(f"SELECT * FROM {table} WHERE id=?", (key,)).fetchone()
    if row is None:
        raise HTTPException(404, "Record not found")
    return dict(row)


def save(db, table, body, key=None):
    data = body.model_dump()
    old = lookup(db, table, key) if key is not None else None
    if table == "slots":
        if old and db.execute("SELECT 1 FROM appointments WHERE slot_id=?", (key,)).fetchone():
            raise HTTPException(409, "Slot has appointment history")
        start = data["starts_at"]
    elif table == "appointments":
        start = lookup(db, "slots", body.slot_id)["starts_at"]
        lookup(db, "patients", body.patient_id)
        if body.status != "booked":
            start = None
    else:
        start = None
    if start and datetime.fromisoformat(start) <= datetime.now():
        raise HTTPException(409, "Choose a future time")
    # Table and column identifiers come only from registered routes and model fields.
    if old:
        fields = ", ".join(f"{field}=?" for field in data)
        db.execute(f"UPDATE {table} SET {fields} WHERE id=?", (*data.values(), key))
    else:
        marks = ",".join("?" for _ in data)
        key = db.execute(f"INSERT INTO {table} ({','.join(data)}) VALUES ({marks})",
                         tuple(data.values())).lastrowid
    return lookup(db, table, key)


def register(table, model):
    path = "/api/" + table
    item = path + "/{key}"
    record = type(model.__name__ + "Record", (model,), {"__annotations__": {"id": int}})
    options = dict(tags=[table], responses={404: {"description": "Missing record"},
                                            409: {"description": "Conflict or unavailable time"}})

    @app.get(path, response_model=list[record], summary=f"List {table}", **options)
    def all_records():
        with database() as db:
            return [dict(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY id")]

    @app.get(item, response_model=record, summary=f"Get {model.__name__}", **options)
    def read(key: int):
        with database() as db:
            return lookup(db, table, key)

    @app.post(path, status_code=201, response_model=record, summary=f"Create {model.__name__}", **options)
    def create(body: model):
        with database(True) as db:
            return save(db, table, body)

    @app.put(item, response_model=record, summary=f"Replace {model.__name__}", **options)
    def replace(key: int, body: model):
        with database(True) as db:
            return save(db, table, body, key)

    @app.delete(item, status_code=204, summary=f"Delete {model.__name__}", **options)
    def remove(key: int):
        with database(True) as db:
            lookup(db, table, key)
            db.execute(f"DELETE FROM {table} WHERE id=?", (key,))


for resource, schema in [("patients", Patient), ("doctors", Doctor),
                         ("slots", Slot), ("appointments", Appointment)]:
    register(resource, schema)


@app.get("/api/availability", response_model=list[dict], tags=["booking"])
def availability(doctor_id: int):
    """Return future unoccupied times in chronological order."""
    with database() as db:
        return [dict(row) for row in db.execute("""
            SELECT * FROM slots s WHERE doctor_id=? AND starts_at>?
            AND NOT EXISTS (SELECT 1 FROM appointments a
                            WHERE a.slot_id=s.id AND status!='cancelled')
            ORDER BY starts_at""", (doctor_id, datetime.now().isoformat()))]


@app.post("/api/book", status_code=201, tags=["booking"], responses={409: {"description": "Unavailable slot"}})
def book(body: RequestBooking):
    """Register or reuse a patient and reserve a slot in one transaction."""
    with database(True) as db:
        db.execute("INSERT OR IGNORE INTO patients(name,phone) VALUES (?,?)", (body.name, body.phone))
        patient = db.execute("SELECT id FROM patients WHERE name=? AND phone=?",
                             (body.name, body.phone)).fetchone()[0]
        return save(db, "appointments", Appointment(patient_id=patient, slot_id=body.slot_id))


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "index.html")
