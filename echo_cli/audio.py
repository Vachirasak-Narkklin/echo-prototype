"""แปลงไฟล์เสียง/วิดีโอเป็น WAV mono 24kHz สำหรับใช้เป็นเสียงต้นแบบ

ใช้ afconvert ที่มากับ macOS ก่อน (ไม่ต้องติดตั้งเพิ่ม) ถ้ามี ffmpeg จะใช้ ffmpeg แทน
เพราะรองรับวิดีโอได้กว้างกว่า
"""
import shutil
import subprocess
import wave
from pathlib import Path


class AudioError(Exception):
    pass


def convert_to_reference_wav(src: Path, dst: Path) -> float:
    """แปลง src เป็น dst (WAV 16-bit mono 24kHz) แล้วคืนค่าความยาวเป็นวินาที"""
    if not src.exists():
        raise AudioError(f"ไม่พบไฟล์ {src}")
    dst.parent.mkdir(parents=True, exist_ok=True)

    if shutil.which("ffmpeg"):
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
               "-vn", "-ac", "1", "-ar", "24000", "-sample_fmt", "s16", str(dst)]
    elif shutil.which("afconvert"):
        cmd = ["afconvert", "-f", "WAVE", "-d", "LEI16@24000", "-c", "1", str(src), str(dst)]
    else:
        raise AudioError("ไม่พบทั้ง ffmpeg และ afconvert สำหรับแปลงไฟล์เสียง")

    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0 or not dst.exists():
        hint = ""
        if src.suffix.lower() in {".mp4", ".mov", ".mkv", ".webm"} and not shutil.which("ffmpeg"):
            hint = "\n(ไฟล์วิดีโอบางชนิด afconvert อ่านไม่ได้ ลองติดตั้ง ffmpeg: brew install ffmpeg)"
        raise AudioError(f"แปลงไฟล์ไม่สำเร็จ: {result.stderr.strip()}{hint}")
    return wav_duration(dst)


def trim_wav(path: Path, start: float | None, end: float | None) -> float:
    """ตัดเสียงเฉพาะช่วง start–end วินาที (แก้ไฟล์เดิม) แล้วคืนความยาวใหม่"""
    with wave.open(str(path), "rb") as w:
        params, rate, n = w.getparams(), w.getframerate(), w.getnframes()
        s = int((start or 0) * rate)
        e = min(n, int(end * rate)) if end else n
        if e <= s:
            raise AudioError(f"ช่วงเวลาไม่ถูกต้อง ({start}–{end} วินาที, ไฟล์ยาว {n / rate:.1f} วินาที)")
        w.setpos(s)
        frames = w.readframes(e - s)
    with wave.open(str(path), "wb") as w:
        w.setparams(params)
        w.writeframes(frames)
    return (e - s) / rate


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as w:
        return w.getnframes() / float(w.getframerate())
