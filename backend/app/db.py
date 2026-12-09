import os, hashlib, datetime as dt
from sqlalchemy import create_engine, Column, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import declarative_base, sessionmaker
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///carenav.db"))
SessionLocal = sessionmaker(engine, expire_on_commit=False)
Base = declarative_base()

class Appointment(Base):
    __tablename__ = "appointments"
    id = Column(Integer, primary_key=True)
    booking_id = Column(String, unique=True)
    idem_key = Column(String, unique=True, nullable=False)   # idempotency key: same request, same row
    provider_id = Column(String); date = Column(String); time = Column(String)
    patient = Column(String); status = Column(String, default="confirmed")
    __table_args__ = (UniqueConstraint("provider_id", "date", "time", name="uq_slot"),)  # no double-booking, enforced by the DB

class Reminder(Base):
    __tablename__ = "reminders"
    id = Column(Integer, primary_key=True); booking_id = Column(String)
    remind_at = Column(String); channel = Column(String); status = Column(String)

class Escalation(Base):
    __tablename__ = "escalations"
    id = Column(Integer, primary_key=True); esc_id = Column(String); reason = Column(String)
    context = Column(Text); status = Column(String, default="queued")

class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True); ts = Column(String); actor = Column(String)
    action = Column(String); detail = Column(Text); prev_hash = Column(String); hash = Column(String)

def init(): Base.metadata.create_all(engine)

def _h(prev, ts, actor, action, detail):
    return hashlib.sha256(f"{prev}|{ts}|{actor}|{action}|{detail}".encode()).hexdigest()

def audit(db, actor, action, detail=""):
    last = db.query(AuditLog).order_by(AuditLog.id.desc()).first()
    prev = last.hash if last else "0" * 64
    ts = dt.datetime.utcnow().isoformat()
    db.add(AuditLog(ts=ts, actor=actor, action=action, detail=detail, prev_hash=prev, hash=_h(prev, ts, actor, action, detail)))
    db.commit()

def verify_chain(db):
    prev = "0" * 64
    for r in db.query(AuditLog).order_by(AuditLog.id):
        if r.prev_hash != prev or r.hash != _h(prev, r.ts, r.actor, r.action, r.detail): return False
        prev = r.hash
    return True
