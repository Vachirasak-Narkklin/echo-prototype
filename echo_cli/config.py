"""ค่าตั้งต้นของระบบ ปรับได้ที่ไฟล์นี้ที่เดียว"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SESSIONS_DIR = ROOT / "sessions"

MODEL = "claude-opus-5-5"
REPLY_EFFORT = "medium"     # ความลึกในการคิดตอนสร้างคำตอบ
CHECK_EFFORT = "low"        # ตัวคัดกรองข้อความเข้า/ออก

SESSION_TTL_HOURS = 24      # ลบข้อมูลทั้งหมดเมื่อครบเวลานี้ นับจากข้อความแรก

# Gradual detachment ภายใน session (นับจำนวนข้อความของผู้ใช้)
DETACH_SOFT_TURN = 15       # เริ่มชวนผู้ใช้ไปสู่การบอกลาอย่างนุ่มนวล
DETACH_WRAPUP_TURN = 25     # ชวนปิดบทสนทนาของวันนี้
MAX_TURNS = 30              # ปิด session ของวันนี้

# เสียงต้นแบบสำหรับโคลน (F5-TTS): ช่วงพูดชัดๆ ของคนเดียว 3–12 วินาที
# โมเดลใช้ไม่เกิน 15 วินาทีแรก และข้อความ --voice-text ต้องตรงกับช่วงที่ใช้
MIN_VOICE_SECONDS = 3
MAX_VOICE_SECONDS = 15

HOTLINES = [
    ("สายด่วนสุขภาพจิต กรมสุขภาพจิต", "1323 (ฟรี ตลอด 24 ชม.)"),
    ("เหตุฉุกเฉินทางการแพทย์", "1669"),
]
