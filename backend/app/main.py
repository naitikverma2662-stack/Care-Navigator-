import os, httpx
from fastapi import FastAPI, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from .db import init, SessionLocal, Appointment, AuditLog, verify_chain
from .graph import build
init(); GRAPH = build()
app = FastAPI(title="CareNavigator API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])
SESS, YES, TERMINAL = {}, {"yes", "y", "haan", "han", "ha", "confirm", "ok", "okay", "हाँ", "हां"}, {"confirmed", "escalated", "info"}

class ChatIn(BaseModel):
    session_id: str; text: str; fault: str | None = None   # fault: timeout_created | timeout_lost | slot_taken | unverifiable

def handle_chat(sid, text, fault=None):
    ss = SESS.setdefault(sid, {"n": 0, "slots": {}})
    if fault: ss["fault"] = fault                                # remembered until the booking finishes
    cfg = lambda: {"configurable": {"thread_id": f"{sid}:{ss['n']}"}}
    if GRAPH.get_state(cfg()).next:                              # paused, waiting for the patient's approval
        if text.strip().lower() in YES: GRAPH.invoke(None, cfg())
        else:
            ss["n"] += 1
            return {"reply": "Okay, nothing was booked. Tell me what to change.", "status": "cancelled", "pending_approval": False, "events": []}
    else:
        ss["n"] += 1; GRAPH.invoke({"text": text, "slots": ss["slots"], "fault": ss.get("fault"), "events": []}, cfg())
    st = GRAPH.get_state(cfg()); v = st.values
    ss["slots"] = {} if v.get("status") in TERMINAL else v.get("slots", {})
    if v.get("status") in TERMINAL: ss.pop("fault", None)
    return {"reply": v.get("reply", ""), "status": v.get("status"), "pending_approval": bool(st.next), "events": v.get("events", [])}

@app.get("/health")
def health(): return {"ok": True}

@app.post("/chat")
def chat(m: ChatIn): return handle_chat(m.session_id, m.text, m.fault)

@app.get("/appointments")
def appointments():
    with SessionLocal() as db: return [{"id": a.booking_id, "provider": a.provider_id, "date": a.date, "time": a.time, "patient": a.patient} for a in db.query(Appointment)]

@app.get("/audit")
def audit_log():
    with SessionLocal() as db:
        return {"chain_valid": verify_chain(db), "entries": [{"ts": r.ts, "actor": r.actor, "action": r.action, "detail": r.detail} for r in db.query(AuditLog).order_by(AuditLog.id.desc()).limit(20)]}

# --- WhatsApp Cloud API (text only; voice notes = TODO: download media -> STT -> handle_chat) ---
@app.get("/webhook/whatsapp")
def wa_verify(mode: str = Query(None, alias="hub.mode"), token: str = Query(None, alias="hub.verify_token"), challenge: str = Query(None, alias="hub.challenge")):
    return int(challenge) if mode == "subscribe" and token == os.getenv("WHATSAPP_VERIFY_TOKEN", "carenav-verify") else {"error": "forbidden"}

@app.post("/webhook/whatsapp")
async def wa_incoming(req: Request):
    body = await req.json()
    try: msg = body["entry"][0]["changes"][0]["value"]["messages"][0]; sender, text = msg["from"], msg["text"]["body"]
    except (KeyError, IndexError): return {"ok": True}
    reply = handle_chat("wa-" + sender, text)["reply"]
    if os.getenv("WHATSAPP_TOKEN"):
        httpx.post(f"https://graph.facebook.com/v20.0/{os.getenv('WHATSAPP_PHONE_ID')}/messages", headers={"Authorization": "Bearer " + os.getenv("WHATSAPP_TOKEN")},
                   json={"messaging_product": "whatsapp", "to": sender, "text": {"body": reply}})
    return {"ok": True}
