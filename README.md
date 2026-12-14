# Willow Clinic

Extract the ZIP and double-click start.cmd on Windows. It uses the bundled Codex Python when present or the py launcher. First launch needs internet. Open http://127.0.0.1:8000/ and use Ctrl+C to stop.

For manual setup with Python 3.12, run inside the clinic directory in a virtual environment.

    python -m pip install -r requirements.txt
    python -m unittest -v
    python -m uvicorn main:app

Use http://127.0.0.1:8000/docs for interactive Swagger UI. Swagger assets require internet. The form works offline once installed.

## Workflow

- First startup creates clinic.db with three fictional doctors and two weeks of sample slots. Add further slots using POST /api/slots. Times use the server's local clock and start on the hour or half hour.
- Patients, doctors, slots and appointments each support GET and POST at /api/{resource} and GET, PUT and DELETE at /api/{resource}/{id}. PUT replaces the record. Referenced rows cannot be deleted.
- GET /api/availability?doctor_id=1 lists openings. POST /api/book takes name, phone and slot_id. Matching name and phone reuse a patient. Phone numbers accept 7–15 digits with an optional leading plus.
- To cancel, PUT the existing patient_id and slot_id with status cancelled to /api/appointments/{id}. The slot reopens if still in the future. Other statuses are booked and completed. A partial unique index prevents double booking even under concurrent writes.
- Tests use temporary databases.

Local demonstration only. Anyone who can access the API can view and change all records. There is no authentication, encryption at rest or audit log. Use fictional data and keep the server on localhost.
