"""การสังเคราะห์เสียง (F4 / Module 1)

backend:
- clone : โคลนเสียงจากเสียงต้นแบบของ session ด้วย F5-TTS ภาษาไทย (รันในเครื่อง ไม่ส่งเสียงออกไปไหน)
- say   : เสียง Kanya ของ macOS (ไม่ใช่เสียงโคลน) ใช้ทดสอบเร็วๆ
- none  : แสดงเฉพาะข้อความ
"""
import re
import shutil
import subprocess
import time
from pathlib import Path


class SayTTS:
    name = "say (เสียง Kanya ของ macOS — ยังไม่ใช่เสียงโคลน)"

    def __init__(self, voice: str = "Kanya", rate: int = 165):
        if not shutil.which("say"):
            raise RuntimeError("ไม่พบคำสั่ง say (ใช้ได้เฉพาะ macOS)")
        self.voice, self.rate = voice, rate

    def speak(self, text: str):
        subprocess.run(["say", "-v", self.voice, "-r", str(self.rate), text], check=False)


class NoTTS:
    name = "none (แสดงเฉพาะข้อความ)"

    def speak(self, text: str):
        pass


def normalize_thai(text: str) -> str:
    """เตรียมข้อความให้โมเดลอ่านได้: ตัวเลขเป็นคำอ่าน, ตัดอีโมจิ/สัญลักษณ์, เว้นวรรคหลังประโยค"""
    try:
        from pythainlp.util import num_to_thaiword
        text = re.sub(r"\d+", lambda m: num_to_thaiword(int(m.group())), text)
    except Exception:
        pass
    text = re.sub(r"[^฀-๿a-zA-Z\s.,!?ๆ]", " ", text)
    text = re.sub(r"\.{2,}|…", " ", text)          # "ลูก..." → เว้นจังหวะ
    text = re.sub(r"([.!?])", r"\1 ", text)
    # ไม้ยมก: "ค่อยๆ" → "ค่อย ค่อย" เว้นวรรคชัดๆ ไม่งั้นโมเดลมักอ่านพยางค์ซ้ำติดกันเหลือครั้งเดียว
    try:
        from ssg import syllable_tokenize
        out = []
        for tok in syllable_tokenize(text.replace(" ๆ", "ๆ")):
            if tok == "ๆ" and out:
                out.append(f" {out[-1].strip()} ")
            else:
                out.append(tok)
        text = "".join(out)
    except Exception:
        text = text.replace("ๆ", "")
    return re.sub(r"\s+", " ", text).strip()


def _patch_torchaudio_load(soundfile):
    """torchaudio รุ่นใหม่ต้องใช้ torchcodec (+ffmpeg) ในการอ่านไฟล์ เปลี่ยนไปอ่านด้วย soundfile แทน"""
    import torch
    import torchaudio

    def load(path, *args, **kwargs):
        data, sr = soundfile.read(str(path), dtype="float32", always_2d=True)
        return torch.from_numpy(data.T.copy()), sr

    torchaudio.load = load


class CloneTTS:
    name = "clone (โคลนเสียงจากเสียงต้นแบบ ด้วย F5-TTS ภาษาไทย)"

    def __init__(self, reference_wav: Path, reference_text: str, out_dir: Path,
                 speed: float = 0.85, steps: int = 16):
        if not reference_wav or not reference_wav.exists():
            raise RuntimeError("session นี้ยังไม่มีเสียงต้นแบบ (ใส่ --voice ตอน setup)")
        if not reference_text:
            raise RuntimeError("ยังไม่มีข้อความของเสียงต้นแบบ (ใส่ --voice-text ตอน setup)")
        print("… กำลังโหลดโมเดลโคลนเสียง (ครั้งแรกอาจนานหลายนาที)")
        t0 = time.time()
        from f5_tts_th.tts import TTS  # import ช้า จึงโหลดเมื่อใช้จริงเท่านั้น
        import soundfile
        _patch_torchaudio_load(soundfile)
        self._sf = soundfile
        self.tts = TTS(model="v1")
        print(f"  โหลดเสร็จใน {time.time() - t0:.0f} วินาที")
        self.ref, self.ref_text = str(reference_wav), reference_text
        self.out = out_dir / "last_reply.wav"
        self.speed, self.steps = speed, steps

    def synthesize(self, text: str) -> Path:
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):   # ซ่อนข้อความ debug ของโมเดล
            wav = self.tts.infer(ref_audio=self.ref, ref_text=self.ref_text,
                                 gen_text=normalize_thai(text), step=self.steps, speed=self.speed)
        self._sf.write(str(self.out), wav, 24000)
        return self.out

    def speak(self, text: str):
        path = self.synthesize(text)
        subprocess.run(["afplay", str(path)], check=False)


def make_tts(kind: str, session=None, steps: int = 16):
    if kind == "clone":
        return CloneTTS(session.reference_wav, session.meta.get("reference_text", ""), session.path, steps=steps)
    if kind == "say":
        return SayTTS()
    if kind == "none":
        return NoTTS()
    raise ValueError(f"ไม่รู้จัก TTS backend: {kind}")
