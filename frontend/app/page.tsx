"use client";
import { useRef, useState } from "react";
const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
type Ev = { t: string; agent: string; tool: string; result: string; status: string };
type Msg = { r: "u" | "b"; t: string };

export default function Home() {
  const [msgs, setMsgs] = useState<Msg[]>([{ r: "b", t: "Namaste! Tell me which appointment you need, in Hindi, English or Hinglish." }]);
  const [events, setEvents] = useState<Ev[]>([]);
  const [text, setText] = useState(""); const [fault, setFault] = useState(""); const [pending, setPending] = useState(false);
  const sid = useRef("web-" + Math.random().toString(36).slice(2));

  async function send(t: string) {
    if (!t.trim()) return;
    setMsgs(m => [...m, { r: "u", t }]); setText("");
    const res = await fetch(`${API}/chat`, { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ session_id: sid.current, text: t, fault: fault || null }) });
    const d = await res.json();
    setMsgs(m => [...m, { r: "b", t: d.reply }]); setEvents(d.events || []); setPending(d.pending_approval); setFault("");
  }
  function mic() {
    const R = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!R) { setMsgs(m => [...m, { r: "b", t: "Speech recognition isn't supported in this browser. Please type." }]); return; }
    const r = new R(); r.lang = "hi-IN"; r.onresult = (e: any) => send(e.results[0][0].transcript); r.start();
  }
  return (<>
    <header><b>✚ CareNavigator</b> · voice-first healthcare coordination</header>
    <div className="note">Demonstration prototype with synthetic data. Not a real provider or emergency service. In an emergency call 112.</div>
    <main>
      <div className="card">
        <div className="chat">{msgs.map((m, i) => <div key={i} className={`m ${m.r}`}>{m.t}</div>)}</div>
        {pending && <div className="row"><button onClick={() => send("yes")}>Confirm booking</button><button className="g" onClick={() => send("no")}>No, change</button></div>}
        <div className="row">
          <button onClick={mic}>🎤</button>
          <input value={text} onChange={e => setText(e.target.value)} onKeyDown={e => e.key === "Enter" && send(text)} placeholder="Mujhe next week Delhi mein appointment book karni hai." />
          <button onClick={() => send(text)}>Send</button>
        </div>
        <div className="row"><select value={fault} onChange={e => setFault(e.target.value)}>
          <option value="">Demo failure for the next booking: none</option><option value="timeout_created">Timeout, booking was created</option>
          <option value="timeout_lost">Timeout, booking not created</option><option value="slot_taken">Slot taken</option><option value="unverifiable">Status unverifiable</option></select></div>
      </div>
      <div className="card"><b>Agent timeline</b>
        {events.length === 0 && <p>No activity yet.</p>}
        {events.map((e, i) => <div key={i} className={`t ${e.status}`}><small>{e.t}</small> <b>{e.agent}</b> · {e.tool}<br />{e.result}</div>)}
      </div>
    </main></>);
}
