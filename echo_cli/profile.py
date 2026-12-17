"""สร้างโปรไฟล์ภาษา (Language Style Profile) จากประวัติแชท

รองรับ:
- ไฟล์ export จาก LINE (.txt) รูปแบบ  "HH:MM<TAB>ชื่อ<TAB>ข้อความ"
- ไฟล์ข้อความธรรมดา บรรทัดละหนึ่งข้อความ
"""
import re
from collections import Counter
from pathlib import Path

LINE_ROW = re.compile(r"^\d{1,2}:\d{2}\s*\t([^\t]+)\t(.+)$")
SKIP = re.compile(r"^\[(สติกเกอร์|รูป|วิดีโอ|ไฟล์|Sticker|Photo|Video|File)\]$")
ENDINGS = ["ครับ", "ค่ะ", "คะ", "จ้า", "จ้ะ", "นะ", "น้า", "เนอะ", "อ่ะ", "อะ", "จ๊ะ", "ฮะ", "เด้อ", "เนาะ", "ล่ะ", "หรอ", "มั้ย"]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")


def read_messages(path: Path, speaker: str | None) -> list[str]:
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()
    is_line_export = sum(bool(LINE_ROW.match(l)) for l in lines) >= max(3, len(lines) // 5)
    out = []
    for raw in lines:
        raw = raw.strip()
        if not raw:
            continue
        if is_line_export:
            m = LINE_ROW.match(raw)
            if not m:
                continue  # หัวไฟล์, บรรทัดวันที่
            name, msg = m.group(1).strip(), m.group(2).strip()
            if speaker and name != speaker:
                continue
        else:
            msg = raw
        if SKIP.match(msg):
            continue
        out.append(msg.replace('"', "").strip())
    return [m for m in out if m]


def basic_stats(messages: list[str]) -> dict:
    endings = Counter()
    for m in messages:
        for e in ENDINGS:
            if re.search(re.escape(e) + r"[\s!?.~ๆ]*$", m):
                endings[e] += 1
    emojis = Counter(ch for m in messages for ch in EMOJI.findall(m))
    lengths = [len(m) for m in messages] or [0]
    return {
        "message_count": len(messages),
        "avg_length_chars": round(sum(lengths) / len(lengths), 1),
        "top_endings": [e for e, _ in endings.most_common(5)],
        "top_emojis": [e for e, _ in emojis.most_common(5)],
        "uses_repeat_mark": sum("ๆ" in m for m in messages) > len(messages) * 0.1,
    }


STYLE_SCHEMA = {
    "type": "object",
    "properties": {
        "self_reference": {"type": "string", "description": "คำที่บุคคลนี้ใช้เรียกตัวเอง เช่น แม่ เรา พ่อ"},
        "calls_user": {"type": "string", "description": "คำที่ใช้เรียกผู้ใช้ เช่น ลูก หนู ตัวเอง"},
        "tone": {"type": "string", "description": "โทนการพูดโดยสรุป 1-2 ประโยค"},
        "common_phrases": {"type": "array", "items": {"type": "string"}},
        "ending_particles": {"type": "array", "items": {"type": "string"}},
        "values_and_advice": {"type": "array", "items": {"type": "string"},
                               "description": "สิ่งที่บุคคลนี้มักห่วงใยหรือสอน ที่ปรากฏในข้อความจริง"},
        "example_lines": {"type": "array", "items": {"type": "string"},
                          "description": "ข้อความจริงจากต้นฉบับ 5-10 ข้อความที่สะท้อนสไตล์ได้ดีที่สุด คัดลอกตรงตัว"},
    },
    "required": ["self_reference", "calls_user", "tone", "common_phrases",
                 "ending_particles", "values_and_advice", "example_lines"],
    "additionalProperties": False,
}

STYLE_SYSTEM = (
    "You analyze the texting style of one person from their real chat messages (Thai). "
    "Describe only what is evidenced in the messages; do not invent facts, events, or relationships. "
    "Write every field in Thai. example_lines must be copied verbatim from the input."
)


def build_profile(llm, messages: list[str], name: str, user_called: str | None, self_ref: str | None) -> dict:
    stats = basic_stats(messages)
    profile = {
        "name": name, "stats": stats,
        "self_reference": self_ref or name,
        "calls_user": user_called or "",
        "tone": "", "common_phrases": [], "ending_particles": stats["top_endings"],
        "values_and_advice": [], "example_lines": messages[:8],
    }
    if messages:
        sample = "\n".join(messages[-400:])  # ใช้ข้อความล่าสุดไม่เกิน 400 ข้อความ
        result = llm.json_task(STYLE_SYSTEM, f"ข้อความของ {name}:\n{sample}", STYLE_SCHEMA)
        if result:
            profile.update(result)
    # ค่าที่ผู้ใช้ระบุเองมีน้ำหนักกว่าค่าที่วิเคราะห์ได้
    if user_called:
        profile["calls_user"] = user_called
    if self_ref:
        profile["self_reference"] = self_ref
    return profile
