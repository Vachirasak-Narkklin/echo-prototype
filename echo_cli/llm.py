"""การเรียก Claude API ทั้งหมดอยู่ที่ไฟล์นี้

มีสองแบบ:
- ClaudeLLM: เรียก API จริง
- MockLLM: ตอบแบบจำลอง ใช้ทดสอบระบบโดยไม่ต้องมีสิทธิ์ API (--mock)
"""
import json
from dataclasses import dataclass

from . import config


class LLMError(Exception):
    pass


@dataclass
class Reply:
    text: str
    content: list          # content blocks ทั้งหมด (ต้องส่งกลับไปในประวัติแบบไม่แก้ไข)
    refused: bool = False


def _text_of(content) -> str:
    return "".join(b.text for b in content if getattr(b, "type", None) == "text").strip()


class ClaudeLLM:
    def __init__(self):
        import anthropic
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()

    def _call(self, fn, **kwargs):
        a = self._anthropic
        try:
            return fn(**kwargs)
        except a.AuthenticationError:
            raise LLMError("ยังไม่ได้ตั้งค่าสิทธิ์ใช้ Claude API (ดูวิธีใน README.md หัวข้อ 'ตั้งค่า Claude API')")
        except a.PermissionDeniedError as e:
            raise LLMError(f"สิทธิ์ไม่พอ: {e.message}")
        except a.RateLimitError:
            raise LLMError("เรียก API ถี่เกินไป ลองใหม่อีกสักครู่")
        except a.BadRequestError as e:
            raise LLMError(f"คำขอไม่ถูกต้อง: {e.message}")
        except a.APIStatusError as e:
            raise LLMError(f"API ผิดพลาด ({e.status_code}): {e.message}")
        except a.APIConnectionError:
            raise LLMError("เชื่อมต่ออินเทอร์เน็ตไม่ได้")

    def json_task(self, system: str, user: str, schema: dict, max_tokens: int = 4000) -> dict | None:
        """งานที่ต้องการผลเป็น JSON ตาม schema (ใช้กับตัวคัดกรองและการวิเคราะห์สไตล์)
        คืน None ถ้าโมเดลปฏิเสธ"""
        resp = self._call(
            self.client.messages.create,
            model=config.MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            output_config={
                "effort": config.CHECK_EFFORT,
                "format": {"type": "json_schema", "schema": schema},
            },
        )
        if resp.stop_reason == "refusal":
            return None
        if resp.stop_reason == "max_tokens":
            raise LLMError("คำตอบยาวเกินกำหนด (max_tokens)")
        return json.loads(_text_of(resp.content))

    def chat(self, system: str, messages: list, max_tokens: int = 4000) -> Reply:
        resp = self._call(
            self.client.beta.messages.create,
            model=config.MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            cache_control={"type": "ephemeral"},
            output_config={"effort": config.REPLY_EFFORT},
            # ถ้าโมเดลหลักปฏิเสธ ให้ API ส่งต่อให้โมเดลสำรองในคำขอเดียวกัน
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        content = [b.to_dict() for b in resp.content]
        if resp.stop_reason == "refusal":
            return Reply(text="", content=content, refused=True)
        return Reply(text=_text_of(resp.content), content=content)


class MockLLM:
    """ตอบแบบจำลองโดยไม่เรียก API ใช้ตรวจว่า pipeline ทำงานครบ"""

    _replies = [
        "{call}... {self_ref}ได้ยินนะ ไม่ต้องรีบเข้มแข็งก็ได้ ค่อยๆ หายใจลึกๆ ก่อนนะ",
        "{self_ref}ภูมิใจใน{call}เสมอเลยนะ วันนี้กินข้าวหรือยัง ดูแลตัวเองด้วยนะ",
        "สิ่งที่{call}รู้สึกอยู่ตอนนี้เป็นเรื่องปกติมากเลย ลองเล่าให้คนที่อยู่ข้างๆ ฟังบ้างนะ",
    ]

    def __init__(self):
        self.i = 0

    def json_task(self, system, user, schema, max_tokens=4000):
        props = schema.get("properties", {})
        if "ok" in props:
            return {"ok": True, "violations": []}
        if "intent" in props:
            return {"intent": "vent", "risk": "none", "note": "mock"}
        return None  # วิเคราะห์สไตล์: ใช้เฉพาะสถิติ

    def chat(self, system, messages, max_tokens=4000):
        import re
        call = re.search(r"Calls the user: (.+)", system)
        self_ref = re.search(r"Refers to self as: (.+)", system)
        text = self._replies[self.i % len(self._replies)].format(
            call=call.group(1).strip() if call else "หนู",
            self_ref=self_ref.group(1).strip() if self_ref else "",
        )
        self.i += 1
        return Reply(text=text, content=[{"type": "text", "text": text}])


def make_llm(mock: bool):
    return MockLLM() if mock else ClaudeLLM()
