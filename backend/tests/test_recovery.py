import os, sys, pytest
os.environ["DATABASE_URL"] = "sqlite:///test_carenav.db"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import agents as A, llm
from app.db import Base, engine, SessionLocal, Appointment, Escalation, verify_chain, audit

@pytest.fixture()
def db():
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    with SessionLocal() as s: yield s

def opt(db):
    o, _ = A.search_slots(db, "General Physician", "Delhi", "Morning", "week"); return o[0]

def n(db): return db.query(Appointment).count()

def test_normal(db):
    st, bid, _ = A.book(db, opt(db), "p", None); assert st == "confirmed" and n(db) == 1

def test_timeout_created_no_duplicate(db):          # booking was made, response lost
    st, bid, E = A.book(db, opt(db), "p", "timeout_created")
    assert st == "confirmed" and n(db) == 1 and any("EXISTS" in e["result"] for e in E)

def test_timeout_lost_retries_once(db):             # request never arrived
    st, bid, E = A.book(db, opt(db), "p", "timeout_lost")
    assert st == "confirmed" and n(db) == 1 and any("safe to retry" in e["result"] for e in E)

def test_unverifiable_never_claims_success(db):
    st, bid, _ = A.book(db, opt(db), "p", "unverifiable"); assert st == "uncertain" and bid is None and n(db) == 0

def test_slot_taken_offers_alternatives(db):
    o = opt(db); st, _, _ = A.book(db, o, "p", "slot_taken"); assert st == "unavailable"
    again, _ = A.search_slots(db, "General Physician", "Delhi", "Morning", "week")
    assert all((x["date"], x["time"], x["provider_id"]) != (o["date"], o["time"], o["provider_id"]) for x in again)

def test_same_request_is_idempotent(db):
    o = opt(db); A.book(db, o, "p", None); A.book(db, o, "p", None); assert n(db) == 1

def test_clinical_flag_is_rule_based():
    assert llm.parse("Mujhe batao kaun si dawai leni chahiye")["clinical"] and not llm.parse("book a dentist in Noida")["clinical"]

def test_audit_chain_detects_tampering(db):
    audit(db, "a", "x", "1"); audit(db, "a", "y", "2"); assert verify_chain(db)
    from app.db import AuditLog
    r = db.query(AuditLog).first(); r.detail = "tampered"; db.commit(); assert not verify_chain(db)
