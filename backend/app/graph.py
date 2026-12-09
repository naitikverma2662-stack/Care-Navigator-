"""LangGraph orchestrator: intake -> route -> search -> [human approval] -> book -> verify -> remind, with re-plan and escalation edges."""
import operator
from typing import Annotated, TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.memory import MemorySaver
from . import agents as A, llm
from .db import SessionLocal, audit
PATIENT = "Rahul Sharma (demo)"
Q = {"city": "which city (Delhi or Noida)", "when": "which day (tomorrow or next week)", "service": "which service (General Physician, Dermatology, Dental, Eye Care)", "tod": "what time of day (Morning, Afternoon, Evening or Any)"}

class S(TypedDict, total=False):
    text: str; parsed: dict; slots: dict; options: list; selected: dict; fault: str; note: str
    status: str; reply: str; booking_id: str; events: Annotated[list, operator.add]

def n_intake(s):
    p = llm.parse(s["text"]); sl = dict(s.get("slots") or {})
    sl.update({k: p[k] for k in ("service", "city", "when", "tod") if p.get(k)})
    return {"parsed": p, "slots": sl, "events": [A.ev("Intake", "nlu.parse", f"{p['source']} intent={p['intent']} clinical={p['clinical']} {sl}")]}

def route_intake(s):
    p, sl = s["parsed"], s["slots"]
    if p["clinical"]: return "escalate"
    if p["intent"] == "info": return "info"
    return "search" if (p["intent"] == "book" or sl) and all(sl.get(k) for k in Q) else "ask"

def n_ask(s):
    miss = [Q[k] for k in Q if not s["slots"].get(k)]
    if s["parsed"]["intent"] == "other" and not s["slots"]:
        return {"status": "needs_info", "reply": "I help with appointments and clinic instructions. Try: 'Book a dentist in Noida tomorrow evening'."}
    return {"status": "needs_info", "reply": "To find the right slot I still need: " + "; ".join(miss) + ".", "events": [A.ev("Intake", "clarify", f"missing {len(miss)} field(s); not assuming")]}

def n_escalate(s):
    reason = "booking outcome could not be verified" if s.get("status") == "uncertain" else "clinical or out-of-scope request" if s["parsed"]["clinical"] else "no availability"
    with SessionLocal() as db: eid = A.escalate(db, reason, s["text"])
    eid_txt = f"I created {eid} so a human can follow up."
    if s["parsed"]["clinical"]:
        msg = "I can't diagnose, prescribe or decide treatment. I only help with appointments. If this is an emergency, call 112. " + eid_txt + " I can also book a clinician appointment."
    elif s.get("status") == "uncertain":
        msg = f"I could not confirm your booking, so I am not claiming success and will not retry blindly. {eid} was created for a human coordinator."
    else:
        msg = "I could not find an open slot for that request. " + eid_txt
    return {"status": "escalated", "reply": msg, "events": [A.ev("Escalation", "escalation.create", f"{eid}: {reason}", "warn")]}

def n_info(s):
    clinic = (s.get("selected") or {}).get("clinic")
    d = A.retrieve(s["text"], clinic)
    if d: return {"status": "info", "reply": f"{d['text']}\n\nSource: {d['source']} ({d['clinic']})", "events": [A.ev("InfoRetrieval", "kb.search", d["source"])]}
    return {"status": "info", "reply": "I don't have a clinic-approved document for that, so I won't guess. I can ask a human coordinator.", "events": [A.ev("InfoRetrieval", "kb.search", "no approved document", "warn")]}

def n_search(s):
    sl = s["slots"]
    with SessionLocal() as db: opts, alt = A.search_slots(db, sl["service"], sl["city"], sl["tod"], sl["when"])
    ev = [A.ev("Appointment", "directory.search+match", f"{len(opts)} option(s){' (alternatives)' if alt else ''}", "ok" if opts else "warn")]
    if not opts: return {"status": "no_slots", "options": [], "events": ev}
    o = opts[0]; more = "".join(f"\n  also: {x['date']} {x['time']} {x['provider']}" for x in opts[1:])
    head = (s.get("note") or "") + (" Your exact preference isn't available; closest option:" if alt else " Best match:")
    return {"status": "awaiting_approval", "options": opts, "selected": o, "events": ev, "fault": s.get("fault"), "note": "",
            "reply": f"{head.strip()}\n{o['date']} {o['time']} with {o['provider']}, {o['clinic']} ({o['phone']}) for {PATIENT}.{more}\nShall I book it? Reply yes or no."}

def route_search(s): return "book" if s.get("options") else "escalate"

def n_book(s):   # graph is compiled with interrupt_before=["book"]: only runs after the patient approves
    with SessionLocal() as db:
        audit(db, "User", "approved_booking", f"{s['selected']['date']} {s['selected']['time']}")
        st, bid, ev = A.book(db, s["selected"], PATIENT, s.get("fault"))
    return {"status": st, "booking_id": bid, "events": ev, "fault": None, "note": "That slot was just taken by someone else; nothing was booked." if st == "unavailable" else ""}

def route_book(s): return {"confirmed": "remind", "unavailable": "search"}.get(s["status"], "escalate")

def n_remind(s):
    with SessionLocal() as db: when, ev = A.remind(db, s["booking_id"], s["selected"])
    o = s["selected"]
    return {"status": "confirmed", "events": [ev], "reply": f"Confirmed and verified. Booking ID {s['booking_id']}: {o['provider']}, {o['clinic']}, {o['date']} {o['time']}. Reminder: {when}."}

def build():
    g = StateGraph(S)
    for n, f in [("intake", n_intake), ("ask", n_ask), ("escalate", n_escalate), ("info", n_info), ("search", n_search), ("book", n_book), ("remind", n_remind)]: g.add_node(n, f)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", route_intake, {"escalate": "escalate", "info": "info", "search": "search", "ask": "ask"})
    g.add_conditional_edges("search", route_search, {"book": "book", "escalate": "escalate"})
    g.add_conditional_edges("book", route_book, {"remind": "remind", "search": "search", "escalate": "escalate"})
    for n in ("ask", "escalate", "info", "remind"): g.add_edge(n, END)
    return g.compile(checkpointer=MemorySaver(), interrupt_before=["book"])
