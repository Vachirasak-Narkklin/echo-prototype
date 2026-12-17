"""เตรียมเสียงต้นแบบอัตโนมัติจากคลิปที่ผู้ใช้โยนมา

1) หาช่วงที่มีคนพูดต่อเนื่อง ชัด ยาว ~4–12 วินาที (ตัดช่วงเงียบ/เสียงเบาทิ้ง)
2) เล่นให้ผู้ใช้ฟังทีละช่วง แล้วถามคำเดียวว่า "ใช่เสียงนี้ไหม" (คนฟังรู้จักเสียงคนในครอบครัวดีที่สุด)
3) ถอดความช่วงที่เลือกด้วย Whisper (รันในเครื่อง) เพื่อใช้เป็นข้อความคู่กับเสียงต้นแบบ

TODO ขั้นต่อไป: ลดเสียงรบกวน + จัดกลุ่มผู้พูดด้วย speaker embedding (ECAPA-TDNN)
"""
import subprocess
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import soundfile as sf

FRAME = 0.03            # วินาทีต่อเฟรมในการวัดความดัง
TARGET = 8.0            # ความยาวที่อยากได้
MIN_LEN, MAX_LEN = 4.0, 12.0
PAD = 0.15
WHISPER_MODEL = "openai/whisper-large-v3-turbo"


@dataclass
class Segment:
    start: float
    end: float
    score: float

    @property
    def length(self):
        return self.end - self.start


def _runs(mask: np.ndarray):
    """คืนรายการ (start_idx, end_idx) ของช่วงที่ mask เป็น True ต่อเนื่องกัน"""
    out, start = [], None
    for i, v in enumerate(mask):
        if v and start is None:
            start = i
        elif not v and start is not None:
            out.append((start, i))
            start = None
    if start is not None:
        out.append((start, len(mask)))
    return out


def find_segments(wav: Path, top: int = 5) -> list[Segment]:
    y, sr = sf.read(str(wav), dtype="float32", always_2d=True)
    y = y.mean(axis=1)
    hop = int(FRAME * sr)
    n = len(y) // hop
    if n == 0:
        return []
    rms = np.sqrt(np.mean(y[: n * hop].reshape(n, hop) ** 2, axis=1) + 1e-10)
    db = 20 * np.log10(rms)
    loud = np.percentile(db, 95)
    floor = np.percentile(db, 10)            # ระดับเสียงพื้นหลังของคลิป
    voiced = db > max(floor + 12, loud - 30, -55)

    # อุดช่องเงียบสั้นๆ ภายในประโยค (< 0.35 วิ) และทิ้งเสียงกระแทกสั้นๆ (< 0.25 วิ)
    for s, e in _runs(~voiced):
        if (e - s) * FRAME < 0.35 and s > 0 and e < n:
            voiced[s:e] = True
    for s, e in _runs(voiced):
        if (e - s) * FRAME < 0.25:
            voiced[s:e] = False
    phrases = [(s * FRAME, e * FRAME) for s, e in _runs(voiced)]

    # รวมวลีที่อยู่ติดกัน (เว้นไม่เกิน 0.8 วิ) เป็นช่วงยาว ~4–12 วิ เริ่มได้จากทุกวลี
    cands = []
    for i in range(len(phrases)):
        start, end = phrases[i]
        j = i
        while end - start < TARGET and j + 1 < len(phrases) and phrases[j + 1][0] - end < 0.8 \
                and phrases[j + 1][1] - start <= MAX_LEN:
            j += 1
            end = phrases[j][1]
        end = min(end, start + MAX_LEN)
        length = end - start
        if length < MIN_LEN and len(y) / sr > MIN_LEN:
            continue
        a, b = int(start / FRAME), int(end / FRAME)
        speech_ratio = voiced[a:b].mean()
        steadiness = -np.std(db[a:b][voiced[a:b]]) if voiced[a:b].any() else -99
        score = speech_ratio * 2 - abs(length - TARGET) / TARGET + steadiness / 20
        cands.append(Segment(max(0, start - PAD), min(len(y) / sr, end + PAD), score))

    # เลือกช่วงที่คะแนนดีสุดโดยไม่ให้ซ้อนกัน
    chosen = []
    for c in sorted(cands, key=lambda c: -c.score):
        if all(c.end <= o.start or c.start >= o.end for o in chosen):
            chosen.append(c)
        if len(chosen) >= top:
            break
    return chosen


def write_segment(src: Path, seg: Segment, dst: Path):
    y, sr = sf.read(str(src), dtype="float32")
    sf.write(str(dst), y[int(seg.start * sr): int(seg.end * sr)], sr, subtype="PCM_16")


def play(path: Path):
    subprocess.run(["afplay", str(path)], check=False)


def choose_interactively(src: Path, dst: Path, name: str) -> Segment | None:
    segs = find_segments(src)
    if not segs:
        print("  ⚠ ไม่พบช่วงที่มีเสียงพูดชัดพอในคลิปนี้")
        return None
    print(f"\nพบช่วงเสียงพูด {len(segs)} ช่วง จะเล่นให้ฟังทีละช่วงนะ")
    for i, seg in enumerate(segs, 1):
        write_segment(src, seg, dst)
        while True:
            print(f"  ▶ ช่วงที่ {i}/{len(segs)}  (วินาทีที่ {seg.start:.0f}–{seg.end:.0f}, ยาว {seg.length:.1f} วิ)")
            play(dst)
            ans = input(f"  นี่คือเสียงของ{name}คนเดียวชัดๆ ไหม? [y=ใช่ / n=ฟังช่วงถัดไป / r=ฟังซ้ำ] › ").strip().lower()
            if ans in {"y", "yes", "ใช่"}:
                return seg
            if ans not in {"r", "ซ้ำ"}:
                break
    print("  ⚠ ไม่มีช่วงที่ใช่ — ลองใช้คลิปอื่นที่มีเสียงพูดชัดกว่านี้")
    return None


def transcribe(wav: Path) -> str:
    """ถอดความเสียงภาษาไทยด้วย Whisper ในเครื่อง (ครั้งแรกจะดาวน์โหลดโมเดล ~1.6GB)"""
    import librosa
    import torch
    from transformers import pipeline

    dev = "mps" if torch.backends.mps.is_available() else "cpu"
    asr = pipeline("automatic-speech-recognition", model=WHISPER_MODEL, device=dev,
                   dtype=torch.float16 if dev != "cpu" else torch.float32)
    y, sr = sf.read(str(wav), dtype="float32", always_2d=True)
    y16 = librosa.resample(y.mean(axis=1), orig_sr=sr, target_sr=16000)
    out = asr({"raw": y16, "sampling_rate": 16000},
              generate_kwargs={"language": "thai", "task": "transcribe"})
    return out["text"].strip()
