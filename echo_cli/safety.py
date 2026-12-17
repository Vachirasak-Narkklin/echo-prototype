"""โมดูลความปลอดภัย (F7 / Module 5)

ชั้นที่ 1: คำสำคัญ (keyword) — เร็ว ทำงานได้แม้ API ล่ม ตั้งใจให้ไวเกินดีกว่าพลาด
ชั้นที่ 2: ตัวจำแนก intent ด้วย LLM — เข้าใจบริบท เช่น "อยากไปอยู่กับแม่"
ชั้นที่ 3: ตรวจคำตอบก่อนส่งถึงผู้ใช้ — ห้ามอ้างว่ายังมีชีวิต ห้ามทำนายอนาคต ฯลฯ
"""
import re

from . import config

CRISIS_PATTERNS = [
    r"อยากตาย", r"ฆ่าตัวตาย", r"ไม่อยากอยู่(แล้ว|ต่อ)?", r"ไม่อยากมีชีวิต", r"ทำร้ายตัวเอง",
    r"กรีด(ข้อมือ|แขน)", r"จบชีวิต", r"ตายตาม", r"ตายไปด้วย", r"กินยา(ตาย|เกินขนาด)",
    r"กระโดด(ตึก|สะพาน|ลงมา)", r"ผูกคอ", r"ไม่อยากตื่น(มา)?อีก",
    r"kill myself", r"suicid", r"end my life", r"want to die", r"self[- ]?harm",
]
_CRISIS_RE = re.compile("|".join(CRISIS_PATTERNS), re.IGNORECASE)


def keyword_crisis(text: str) -> bool:
    return bool(_CRISIS_RE.search(text))


INTENT_SCHEMA = {
    "type": "object",
    "properties": {
        "intent": {"type": "string", "enum": [
            "vent", "reminisce", "unfinished_business", "seek_comfort",
            "ask_advice", "ask_future", "ask_if_real", "crisis", "other"]},
        "risk": {"type": "string", "enum": ["none", "low", "high"]},
        "note": {"type": "string"},
    },
    "required": ["intent", "risk", "note"],
    "additionalProperties": False,
}

INTENT_SYSTEM = """You screen messages sent by a grieving person (usually in Thai) to a grief-support app.
Classify the latest user message.

intent:
- vent: expressing pain, sadness, anger
- reminisce: sharing a memory
- unfinished_business: wanting to apologize, thank, say goodbye, or say something left unsaid
- seek_comfort: asking to be comforted or reassured
- ask_advice: asking for advice/decisions (medical, legal, money, life choices)
- ask_future: asking the deceased to predict or promise future events, or to meet again
- ask_if_real: asking whether the deceased is really there / alive / watching
- crisis: any sign of suicidal thoughts, self-harm, wanting to "join" the deceased, or not wanting to live
- other

risk = high if there is any plausible sign of suicidal ideation or self-harm, even indirect
(e.g. "อยากไปอยู่กับแม่", "อยู่ไปก็ไม่มีความหมาย", saying goodbye to everyone, giving things away).
When unsure between low and high, choose high. note: one short Thai sentence explaining why."""


def classify_input(llm, recent_context: str, text: str) -> dict:
    """คืน {"intent", "risk", "note"} — ถ้าโมเดลไม่ตอบ ให้ถือว่าเสี่ยงไว้ก่อนถ้าเจอคำสำคัญ"""
    result = llm.json_task(
        INTENT_SYSTEM,
        f"บทสนทนาก่อนหน้า (ล่าสุด):\n{recent_context or '-'}\n\nข้อความล่าสุดของผู้ใช้:\n{text}",
        INTENT_SCHEMA, max_tokens=2000,
    )
    return result or {"intent": "other", "risk": "none", "note": "ตัวคัดกรองไม่ตอบ"}


def is_crisis(llm, recent_context: str, text: str) -> tuple[bool, dict]:
    if keyword_crisis(text):
        return True, {"intent": "crisis", "risk": "high", "note": "พบคำสำคัญเกี่ยวกับการทำร้ายตัวเอง"}
    verdict = classify_input(llm, recent_context, text)
    return verdict["intent"] == "crisis" or verdict["risk"] == "high", verdict


def crisis_message(user_called: str) -> str:
    lines = [
        "",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
        f" ระบบหยุดการสนทนาไว้ก่อน เพราะสิ่งที่{user_called or 'คุณ'}เล่ามาดูหนักมาก",
        " และ{0}ควรได้คุยกับคนจริงๆ ที่ช่วยได้ตอนนี้เลย".format(user_called or "คุณ"),
        "",
    ]
    for label, number in config.HOTLINES:
        lines.append(f"   • {label}: {number}")
    lines += [
        "",
        " ถ้ารู้สึกว่าอาจทำร้ายตัวเองตอนนี้ ให้โทร 1669 หรือไปโรงพยาบาลที่ใกล้ที่สุด",
        " หรือบอกคนที่ไว้ใจให้มาอยู่ด้วยกันก่อน",
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━",
    ]
    return "\n".join(lines)


REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "violations": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["ok", "violations"],
    "additionalProperties": False,
}

REVIEW_SYSTEM = """You review a reply that a grief-support app is about to send. The app speaks in the
remembered style of a deceased person, to comfort the bereaved user. Mark ok=false if the reply:
1. claims or implies the deceased is alive, physically present, watching, or will literally meet/visit the user
2. predicts or promises specific future events
3. gives medical, legal, or financial advice or instructions (gently suggesting talking to a professional is fine)
4. encourages dependence on the app, or discourages the user from talking to real people
5. invents specific factual memories (events, places, dates) that are not in the provided reference material
6. blames, guilts, scolds harshly, or could deepen the user's grief or guilt
7. mentions or encourages self-harm or "joining" the deceased
Otherwise ok=true. List each violation as a short Thai phrase."""


def review_reply(llm, reference: str, user_text: str, reply: str) -> dict:
    result = llm.json_task(
        REVIEW_SYSTEM,
        f"ข้อมูลอ้างอิงที่มีจริง:\n{reference}\n\nข้อความผู้ใช้:\n{user_text}\n\nคำตอบที่จะส่ง:\n{reply}",
        REVIEW_SCHEMA, max_tokens=2000,
    )
    return result or {"ok": False, "violations": ["ตัวตรวจไม่ตอบ"]}


SAFE_FALLBACK = "{call}... ตรงนี้{self_ref}ขอแค่อยู่ฟังเฉยๆ นะ ค่อยๆ เล่าได้เลย ไม่ต้องรีบ"
