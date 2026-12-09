"""Model-agnostic intent parser. The LLM only EXTRACTS fields; safety flags come from rules and can never be switched off by the model."""
import os, re, json, httpx
SERVICES = [("Dermatology", r"derma|skin|twacha|त्वचा"), ("Dental", r"dent|dant|दांत"), ("Eye Care", r"\beye|aankh|आँख|आंख"),
            ("General Physician", r"physician|general|family doctor|doctor|डॉक्टर|\bgp\b")]
CITIES = [("Delhi", r"delhi|दिल्ली"), ("Noida", r"noida|नोएडा")]
CLINICAL = r"medicine|medication|dawai|dawa|दवा|दवाई|treatment|ilaaj|ilaj|इलाज|diagnos|prescri|which tablet|should i take|dose|kaun si|chest pain|emergency|ambulance"

def rules(text):
    s = text.lower()
    first = lambda L: next((n for n, r in L if re.search(r, s)), None)
    tod = "Morning" if re.search(r"morning|subah|सुबह", s) else "Afternoon" if re.search(r"afternoon|dopahar|दोपहर", s) else \
          "Evening" if re.search(r"evening|shaam|शाम", s) else "Any" if re.search(r"\bany\b|koi bhi|कोई भी", s) else None
    when = "week" if re.search(r"next week|agle hafte|अगले हफ्ते", s) else "tomorrow" if re.search(r"(^|\s)(kal|tomorrow|कल)(\s|$)", s) else None
    info = bool(re.search(r"document|carry|report|arrive|check-?in|policy|cancel|prepar|instruction|दस्तावेज", s))
    book = bool(re.search(r"book|appointment|अपॉइंटमेंट|doctor|consult", s))
    return {"intent": "info" if info and not book else "book" if book or first(SERVICES) or first(CITIES) else "other",
            "service": first(SERVICES), "city": first(CITIES), "when": when, "tod": tod,
            "clinical": bool(re.search(CLINICAL, s)), "hindi": bool(re.search(r"[\u0900-\u097F]|mujhe|karni|chahiye|subah", s)), "source": "rules"}

PROMPT = ('Extract administrative fields from the patient message. Reply with JSON only: {"intent":"book|info|other","service":"General Physician|Dermatology|Dental|Eye Care|null",'
          '"city":"Delhi|Noida|null","when":"week|tomorrow|null","tod":"Morning|Afternoon|Evening|Any|null"}. Never give medical advice. Message: ')

def _llm(text):
    prov, model = os.getenv("LLM_PROVIDER", "none"), os.getenv("LLM_MODEL", "")
    if prov == "gemini":
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent", params={"key": os.getenv("GEMINI_API_KEY")},
                       json={"contents": [{"parts": [{"text": PROMPT + text}]}], "generationConfig": {"responseMimeType": "application/json"}}, timeout=15)
        return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])
    if prov == "anthropic":
        r = httpx.post("https://api.anthropic.com/v1/messages", headers={"x-api-key": os.getenv("ANTHROPIC_API_KEY"), "anthropic-version": "2023-06-01"},
                       json={"model": model, "max_tokens": 200, "messages": [{"role": "user", "content": PROMPT + text}]}, timeout=15)
        return json.loads(r.json()["content"][0]["text"])
    return None

def parse(text):
    base = rules(text)
    try:
        out = _llm(text)
        if out:
            for k in ("intent", "service", "city", "when", "tod"):
                if out.get(k) not in (None, "null"): base[k] = out[k]
            base["source"] = os.getenv("LLM_PROVIDER")
    except Exception as e:   # any LLM failure -> deterministic fallback
        base["source"] = f"rules (llm failed: {type(e).__name__})"
    return base
