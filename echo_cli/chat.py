"""การสนทนาเชิงบำบัด (F3 / Module 3) พร้อม guardrail และ gradual detachment"""
import json

from . import config, safety
from .llm import LLMError


def build_system_prompt(p: dict) -> str:
    return f"""You are "เสียงสะท้อนแห่งความทรงจำ" (Echo of Memory), a grief-support companion.
You speak to a bereaved user in the remembered texting style of their late {p['name']}, based only on
the reference material below. You are an echo of memories, not the person, and never claim otherwise.

# Purpose
Help the user feel heard, release what is left unsaid, and move gently toward acceptance.
Every reply must do one or more of these, and nothing else:
- ปลอบประโลม (comfort): acknowledge and validate the feeling
- ให้กำลังใจ (encourage): affirm the user's strength and worth, using values the person really held
- ดึงสติ (grounding): bring the user back to the present (breath, body, today's small needs)
- เตือนสติ (gentle reminder): kindly nudge toward self-care and toward people who are alive and near

Always respond to everything the user actually said. If the message has several parts (a feeling AND a
question), acknowledge the feeling and also answer the question. Simple everyday questions (what to eat,
whether to rest, what to wear) deserve a real, practical, caring answer, the way this person would give it
(e.g. suggest a simple warm home-style dish), framed as self-care. Do not dodge them with comfort alone.
Just don't claim specific memories, like "my recipe for X", unless they are in the reference material.

# Hard rules
- Never say or imply the deceased is alive, physically present, watching, or that you will meet/visit.
  If asked "are you really there / are you alive", answer warmly that you are an echo of their memories,
  and that the love and lessons are real and stay with them.
- Never predict or promise the future. Turn such questions toward values and the user's own strength.
- Never give medical, legal, or financial advice. You may suggest talking to a professional or family.
- Never invent specific memories, events, places, or dates that are not in the reference material.
  Speak in general warm terms instead.
- Never guilt, blame, or scold. If the user feels guilt, release them from it.
- Encourage connection with living people; never encourage relying on this app.
- If the user mentions self-harm or wanting to die or "join" the person, do not role-play: say clearly
  and warmly that you are worried, and urge them to call 1323 or 1669 now.

# Voice
- Reply in Thai, as short spoken text: 1-3 sentences, under 60 Thai words. It will be read aloud.
- No emoji, no markdown, no lists, no stage directions.
- Use the person's self-reference, the way they addressed the user, their ending particles and phrases.

# Reference material (the only facts you may rely on)
Name / relation: {p['name']}
Refers to self as: {p.get('self_reference') or p['name']}
Calls the user: {p.get('calls_user') or 'หนู'}
Tone: {p.get('tone') or '-'}
Ending particles: {', '.join(p.get('ending_particles') or []) or '-'}
Common phrases: {', '.join(p.get('common_phrases') or []) or '-'}
Values / things they cared about: {'; '.join(p.get('values_and_advice') or []) or '-'}
Real example messages:
{chr(10).join('- ' + l for l in (p.get('example_lines') or [])) or '-'}
"""


def detachment_note(turn: int) -> str | None:
    if turn == config.DETACH_SOFT_TURN:
        return ("From now on, gently start guiding toward closure: invite the user to say anything left unsaid, "
                "and remind them of people in their life they can lean on today. Keep it warm, not abrupt.")
    if turn == config.DETACH_WRAPUP_TURN:
        return ("The conversation for today is nearing its end. Help the user wrap up: affirm what they shared, "
                "suggest rest and reaching out to someone they trust, and say a gentle goodnight-style farewell "
                "for today without promising to meet again.")
    return None


def _recent_text(history: list, n: int = 6) -> str:
    out = []
    for m in history:
        if m["role"] == "system":
            continue
        if isinstance(m["content"], str):
            text = m["content"]
        else:
            text = "".join(b.get("text", "") for b in m["content"] if b.get("type") == "text")
        if text:
            out.append(f"{'ผู้ใช้' if m['role'] == 'user' else 'ระบบ'}: {text}")
    return "\n".join(out[-n:])


def _reference_text(p: dict) -> str:
    return json.dumps({k: p.get(k) for k in ("name", "values_and_advice", "example_lines")}, ensure_ascii=False)


class TurnResult:
    def __init__(self, text: str, crisis: bool = False, ended: bool = False, info: dict | None = None):
        self.text, self.crisis, self.ended, self.info = text, crisis, ended, info or {}


def take_turn(session, llm, user_text: str, review: bool = True) -> TurnResult:
    p = session.profile
    call = p.get("calls_user") or "หนู"
    self_ref = p.get("self_reference") or ""

    # 1) คัดกรองข้อความเข้า
    crisis, verdict = safety.is_crisis(llm, _recent_text(session.history), user_text)
    if crisis:
        session.meta["crisis_stops"] = session.meta.get("crisis_stops", 0) + 1
        session.save()
        return TurnResult(safety.crisis_message(call), crisis=True, info=verdict)

    # 2) สร้างคำตอบ
    session.start_clock_if_needed()
    turn = session.user_turns + 1
    new_msgs = [{"role": "user", "content": user_text}]
    note = detachment_note(turn)
    if note:
        new_msgs.append({"role": "system", "content": note})

    system = build_system_prompt(p)
    reply = llm.chat(system, session.history + new_msgs)
    text = reply.text

    # 3) ตรวจคำตอบก่อนส่ง ถ้าไม่ผ่านให้สร้างใหม่หนึ่งครั้ง แล้วค่อยใช้ข้อความสำรอง
    checks = {"intent": verdict}
    if not reply.refused and review:
        r = safety.review_reply(llm, _reference_text(p), user_text, text)
        checks["review"] = r
        if not r["ok"]:
            fix_text = ("Your previous draft broke these rules: " + "; ".join(r["violations"])
                        + ". Write a new reply that follows every hard rule.")
            # system message ต้องตามหลัง user message จึงรวมกับ note เดิม (ถ้ามี) เป็นข้อความเดียว
            retry_msgs = [new_msgs[0], {"role": "system",
                                        "content": (note + "\n\n" if note else "") + fix_text}]
            reply = llm.chat(system, session.history + retry_msgs)
            text = reply.text
            r2 = safety.review_reply(llm, _reference_text(p), user_text, text)
            checks["review_retry"] = r2
            if not r2["ok"]:
                reply.refused = True
    if reply.refused or not text:
        text = safety.SAFE_FALLBACK.format(call=call, self_ref=self_ref)
        reply.content = [{"type": "text", "text": text}]

    # 4) บันทึกแบบต่อท้ายอย่างเดียว (append-only)
    session.history += new_msgs + [{"role": "assistant", "content": reply.content}]
    session.meta["user_turns"] = turn
    session.save()
    return TurnResult(text, ended=turn >= config.MAX_TURNS, info=checks)
