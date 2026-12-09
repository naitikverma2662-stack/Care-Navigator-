"""Agent functions. Plain Python so they are unit-testable without LangGraph. Booking service is SIMULATED."""
import uuid, datetime as dt
from sqlalchemy.exc import IntegrityError
from .db import Appointment, Reminder, Escalation, audit
from .data import PROVIDERS, KB

class SlotTaken(Exception): pass
class Timeout(Exception): pass

def ev(agent, tool, result, status="ok"):
    return {"t": dt.datetime.now().strftime("%H:%M:%S"), "agent": agent, "tool": tool, "result": result, "status": status}
date_of = lambda off: (dt.date.today() + dt.timedelta(days=off)).isoformat()
tod_of = lambda t: "Morning" if t < "12:00" else "Afternoon" if t < "16:00" else "Evening"

def search_slots(db, service, city, tod, when):
    """Appointment Agent: directory search + slot matching. Returns (options, is_alternative)."""
    taken = {(a.provider_id, a.date, a.time) for a in db.query(Appointment)}
    lo, hi = (1, 1) if when == "tomorrow" else (1, 8)
    out = [{"provider_id": p["id"], "provider": p["name"], "clinic": p["clinic"], "phone": p["phone"], "date": date_of(o), "time": t, "off": o}
           for p in PROVIDERS if p["service"] == service and p["city"] == city
           for o, t in p["slots"] if lo <= o <= hi and (p["id"], date_of(o), t) not in taken]
    fit = [o for o in out if tod in (None, "Any") or tod_of(o["time"]) == tod]
    return sorted(fit or out, key=lambda o: (o["off"], o["time"]))[:3], (not fit and bool(out))

def booking_api(db, opt, patient, key, fault):
    """Simulated clinic booking API with injectable faults."""
    new_id = lambda: "CN-" + uuid.uuid4().hex[:6].upper()
    if fault == "slot_taken":   # someone else grabs the slot first
        db.add(Appointment(booking_id=new_id(), idem_key="other-" + key, provider_id=opt["provider_id"], date=opt["date"], time=opt["time"], patient="another patient"))
        db.commit(); raise SlotTaken()
    if fault in ("timeout_lost", "unverifiable"): raise Timeout()          # request never reached the clinic
    ex = db.query(Appointment).filter_by(idem_key=key).first()
    if ex: return ex.booking_id                                           # idempotent: same key returns the same booking
    a = Appointment(booking_id=new_id(), idem_key=key, provider_id=opt["provider_id"], date=opt["date"], time=opt["time"], patient=patient)
    try: db.add(a); db.commit()
    except IntegrityError: db.rollback(); raise SlotTaken()
    if fault == "timeout_created": raise Timeout()                        # booking made, response lost
    return a.booking_id

def verify_booking(db, key, fault):
    """Verification Agent: ask the system of record, never trust the API response alone."""
    if fault == "unverifiable": raise Timeout("status endpoint unavailable")
    return db.query(Appointment).filter_by(idem_key=key).first()

def book(db, opt, patient, fault):
    """Appointment + Verification agents. Returns (status, booking_id, events)."""
    key = f"{patient}|{opt['provider_id']}|{opt['date']}|{opt['time']}"; E = [ev("Appointment", "booking_api.create", f"submit {opt['date']} {opt['time']}")]
    try:
        bid = booking_api(db, opt, patient, key, fault); E.append(ev("Appointment", "booking_api.create", "201 Created " + bid))
    except SlotTaken:
        E += [ev("Appointment", "booking_api.create", "409 slot taken", "error"), ev("Verification", "booking_api.status", "no booking for this request; nothing to undo")]
        return "unavailable", None, E
    except Timeout:
        E.append(ev("Appointment", "booking_api.create", "timeout: outcome uncertain", "warn"))
        try: found = verify_booking(db, key, fault)
        except Timeout:
            E.append(ev("Verification", "booking_api.status", "status endpoint unavailable", "error")); return "uncertain", None, E
        if found: E.append(ev("Verification", "booking_api.status", f"{found.booking_id} EXISTS: no retry, no duplicate"))
        else:
            E.append(ev("Verification", "booking_api.status", "not found: safe to retry once"))
            try: booking_api(db, opt, patient, key, None); E.append(ev("Appointment", "booking_api.create (retry)", "201 Created"))
            except (Timeout, SlotTaken): return "uncertain", None, E
    final = verify_booking(db, key, None)
    if not final: return "uncertain", None, E
    n = db.query(Appointment).filter_by(idem_key=key).count()
    E.append(ev("Verification", "booking_api.status", f"verified {final.booking_id}; {n} record for this request"))
    audit(db, "Verification", "booking_verified", final.booking_id)
    return "confirmed", final.booking_id, E

def remind(db, booking_id, opt, lead=24, channel="SMS"):
    """Reminder Agent (simulated delivery)."""
    when = f"{lead}h before {opt['date']} {opt['time']}"
    db.add(Reminder(booking_id=booking_id, remind_at=when, channel=channel, status="scheduled")); db.commit()
    audit(db, "Reminder", "reminder_created", booking_id)
    return when, ev("Reminder", "reminders.create", f"{booking_id} {when} via {channel}")

def retrieve(q, clinic=None):
    """Info Retrieval Agent: keyword-scored retrieval (pgvector embeddings are a TODO). Returns doc or None."""
    ws = [w for w in q.lower().replace("?", " ").split() if len(w) > 2]
    best = max(((sum(any(w.startswith(k) or k.startswith(w) for w in ws) for k in d["kw"].split()), d) for d in KB if not clinic or d["clinic"] == clinic), default=(0, None), key=lambda x: x[0])
    return best[1] if best[0] > 0 else None

def escalate(db, reason, context):
    """Human Escalation Agent (simulated queue)."""
    eid = "ESC-" + uuid.uuid4().hex[:5].upper()
    db.add(Escalation(esc_id=eid, reason=reason, context=context[:500])); db.commit()
    audit(db, "Escalation", "escalation_created", f"{eid}: {reason}")
    return eid
