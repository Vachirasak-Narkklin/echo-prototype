"""การจัดการ Session และความเป็นส่วนตัว (F5 / Module 4)

ข้อมูลทุกอย่างของหนึ่งบุคคลจำลองอยู่ในโฟลเดอร์ sessions/<id>/ บนเครื่องนี้เท่านั้น
และถูกลบทั้งโฟลเดอร์เมื่อครบ SESSION_TTL_HOURS นับจากข้อความแรก
"""
import json
import secrets
import shutil
import time
from pathlib import Path

from . import config


class Session:
    def __init__(self, path: Path):
        self.path = path
        self.id = path.name
        self.meta = self._load("meta.json", {})
        self.profile = self._load("profile.json", {})
        self.history = self._load("history.json", [])

    # ---------- ไฟล์ ----------
    def _load(self, name, default):
        f = self.path / name
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else default

    def _save(self, name, data):
        (self.path / name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def save(self):
        self._save("meta.json", self.meta)
        self._save("profile.json", self.profile)
        self._save("history.json", self.history)

    @property
    def reference_wav(self) -> Path | None:
        f = self.path / "reference.wav"
        return f if f.exists() else None

    # ---------- เวลา ----------
    def start_clock_if_needed(self):
        if not self.meta.get("first_message_at"):
            self.meta["first_message_at"] = time.time()

    def seconds_left(self) -> float | None:
        start = self.meta.get("first_message_at")
        if not start:
            return None
        return start + config.SESSION_TTL_HOURS * 3600 - time.time()

    def expired(self) -> bool:
        left = self.seconds_left()
        return left is not None and left <= 0

    @property
    def user_turns(self) -> int:
        return self.meta.get("user_turns", 0)

    def delete(self):
        shutil.rmtree(self.path, ignore_errors=True)


def create(name: str) -> Session:
    config.SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    sid = secrets.token_hex(4)
    path = config.SESSIONS_DIR / sid
    path.mkdir()
    s = Session(path)
    s.meta = {"id": sid, "name": name, "created_at": time.time(), "user_turns": 0}
    s.save()
    return s


def all_sessions() -> list[Session]:
    if not config.SESSIONS_DIR.exists():
        return []
    items = [Session(p) for p in config.SESSIONS_DIR.iterdir() if (p / "meta.json").exists()]
    return sorted(items, key=lambda s: s.meta.get("created_at", 0))


def purge_expired() -> list[str]:
    removed = []
    for s in all_sessions():
        if s.expired():
            s.delete()
            removed.append(s.id)
    return removed


def load(sid: str | None) -> Session | None:
    sessions = all_sessions()
    if not sessions:
        return None
    if sid is None:
        return sessions[-1]
    for s in sessions:
        if s.id == sid:
            return s
    return None
