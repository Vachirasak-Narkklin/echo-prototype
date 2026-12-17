# Echo — เสียงสะท้อนแห่งความทรงจำ

ระบบจำลองเอกลักษณ์เสียงและสไตล์การพูดของผู้ที่จากไป เพื่อสนับสนุนการบำบัดหลังการสูญเสีย (grief support)
ผู้ใช้พิมพ์คุยใน terminal แล้วระบบตอบกลับเป็นข้อความในสไตล์ของบุคคลนั้น และพูดออกเสียงด้วยเสียงที่โคลนจากคลิปจริง

> ต้นแบบ (prototype) ของโครงการที่เสนอในการแข่งขัน NSC (National Software Contest)

## จุดเด่น

- **โคลนเสียงภาษาไทยจากคลิปเดียว** — ผู้ใช้แค่ส่งไฟล์วิดีโอ/เสียง ระบบหาช่วงพูดที่ชัดที่สุด ให้ฟังยืนยัน และถอดความเองอัตโนมัติ
- **เลียนแบบสไตล์การพูดจากแชท LINE** — คำเรียกตัวเอง คำเรียกผู้ใช้ คำลงท้าย วลีติดปาก
- **ความปลอดภัยหลายชั้น** — คัดกรองก่อนใช้งาน, ตรวจจับภาวะวิกฤตทุกข้อความ, ตรวจคำตอบซ้ำก่อนแสดง
- **เสียงไม่ออกนอกเครื่อง** — โมเดลเสียงทั้งหมดรันบนเครื่อง (Apple Silicon)
- **ลดการพึ่งพิง** — session มีอายุ 24 ชม. แล้วลบข้อมูลทิ้ง และค่อยๆ ชวนปิดบทสนทนาเมื่อคุยนานขึ้น

## ฟังก์ชัน

| ฟังก์ชัน | รายละเอียด | ไฟล์ |
|---|---|---|
| F1 รับคลิป → เสียงต้นแบบ | แปลงวิดีโอ/เสียง, หาช่วงพูดด้วย energy-based VAD, ให้ผู้ใช้ฟังเลือก | `audio.py`, `voiceprep.py` |
| F2 วิเคราะห์สไตล์การพูด | parse ไฟล์ export ของ LINE + สถิติภาษาไทย + LLM สรุปเป็น JSON schema | `profile.py` |
| F3 สนทนาเชิงบำบัด | ตอบเฉพาะ ปลอบ / ให้กำลังใจ / ดึงสติ / เตือนสติ ภายใต้กฎที่กำหนด | `chat.py` |
| F4 สังเคราะห์เสียง | zero-shot voice cloning ภาษาไทย (F5-TTS) | `tts.py` |
| F5 Session 24 ชม. | ลบเสียง โปรไฟล์ และประวัติการคุยอัตโนมัติ | `session.py` |
| F7 ตรวจจับภาวะวิกฤต | คำสำคัญ + LLM classifier → หยุดคุยและแนะนำสายด่วน 1323 / 1669 | `safety.py` |
| Gradual detachment | ข้อความที่ 15 เริ่มชวนบอกลา, 25 ชวนปิด, 30 ปิด session | `chat.py`, `config.py` |

## สถาปัตยกรรม

```
setup (ครั้งเดียว)
  คลิปวิดีโอ/เสียง → แปลงเป็น WAV → VAD หาช่วงพูด → ผู้ใช้ฟังยืนยัน → Whisper ถอดความ → เสียงต้นแบบ
  แชท LINE        → parse + สถิติ → LLM สรุปสไตล์ (JSON schema)                 → โปรไฟล์

ต่อหนึ่งข้อความ
  ข้อความผู้ใช้
    → [1] คัดกรองวิกฤต: คำสำคัญ → LLM จำแนก intent / ระดับความเสี่ยง
          └ เสี่ยงสูง → หยุดคุย แสดงสายด่วน
    → [2] LLM สร้างคำตอบตามสไตล์ของบุคคล ภายใต้ system prompt ที่จำกัดบทบาท
    → [3] LLM ตรวจคำตอบซ้ำ (อ้างว่ายังมีชีวิต? ทำนายอนาคต? แต่งความทรงจำ? ให้คำแนะนำการแพทย์?)
          └ ไม่ผ่าน → สร้างใหม่ 1 ครั้ง → ยังไม่ผ่าน → ข้อความสำรองที่ปลอดภัย (fail closed)
    → [4] F5-TTS สังเคราะห์เสียงจากเสียงต้นแบบ → เล่นเสียง
```

## เทคโนโลยี

- **Python 3.13**, CLI ด้วย argparse
- **LLM:** Anthropic SDK — structured outputs (JSON schema) สำหรับงานจำแนก/สรุป, prompt caching
- **Voice cloning:** F5-TTS (fine-tune ภาษาไทย) บน PyTorch + Apple MPS
- **Speech-to-text:** Whisper large-v3-turbo (Hugging Face transformers)
- **Audio:** NumPy (VAD), soundfile, librosa, macOS `afconvert`
- **Thai NLP:** PyThaiNLP, แปลงตัวเลขเป็นคำอ่าน, ขยายไม้ยมกก่อนสังเคราะห์เสียง

## ผลการทดสอบ (MacBook Air M2, RAM 16GB)

| รายการ | ผล |
|---|---|
| หาช่วงเสียงจากคลิปที่มีเสียงรบกวนและผู้พูดอื่น | เลือกช่วงของผู้พูดเป้าหมายได้ถูกต้อง |
| ถอดความเสียงไทย ~10 วินาที | ~7 วินาที |
| สังเคราะห์เสียง 1 ประโยค | ~13 วินาที (16 steps) / ~25 วินาที (32 steps) |
| ข้อความวิกฤต | หยุดคุยและแสดงสายด่วน |
| ลบข้อมูลเมื่อครบ 24 ชม. | ผ่าน |

## ติดตั้ง

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export ANTHROPIC_API_KEY=...      # ไม่จำเป็นในโหมดสาธิต
```

ครั้งแรกที่ใช้ระบบเสียงจะดาวน์โหลดโมเดลรวม ~3GB

## วิธีใช้

```bash
# 1) สร้างโปรไฟล์จากคลิปเสียงและแชท
python -m echo_cli setup --name แม่ --voice clip.mp4 \
    --chat line_chat.txt --speaker แม่ --user-called ลูก

# 2) เริ่มคุย
python -m echo_cli chat
python -m echo_cli chat --debug        # แสดงผลการคัดกรองและเวลาที่ใช้
python -m echo_cli chat --tts none     # ข้อความอย่างเดียว

# 3) จัดการข้อมูล
python -m echo_cli list
python -m echo_cli purge
```

**โหมดสาธิต (ไม่ต้องใช้ API key):** เติม `--mock` ทั้งตอน setup และ chat
ระบบเสียง (หาช่วงพูด ถอดความ โคลนเสียง) ทำงานจริง ส่วนคำตอบเป็นข้อความสำเร็จรูป

```bash
python -m echo_cli setup --name แม่ --voice samples/sample_voice.aiff \
    --chat samples/sample_line_chat.txt --speaker แม่ --user-called ลูก --mock
python -m echo_cli chat --mock
```

## ความเป็นส่วนตัว

- เสียง โปรไฟล์ และประวัติการคุย เก็บใน `sessions/` บนเครื่องเท่านั้น และลบอัตโนมัติเมื่อครบ 24 ชม.
- เก็บเฉพาะช่วงเสียงที่ใช้โคลน ไม่เก็บคลิปต้นฉบับ
- เสียงไม่ถูกส่งออกนอกเครื่อง มีเพียงข้อความที่ส่งไปประมวลผลที่ LLM API

## ข้อจำกัดและงานต่อไป

- **แยกผู้พูดด้วยลายเสียง** (ECAPA-TDNN + clustering) และลดเสียงรบกวน สำหรับคลิปที่หลายคนพูดสลับกัน
- **ความเร็วการสังเคราะห์เสียง** ยังช้ากว่าเป้า (< 5 วินาที) — แนวทาง: สังเคราะห์ทีละประโยคแบบ streaming, ลด steps, ใช้ GPU
- **การอ่านคำภาษาไทย** บางคำยังตกหล่น โดยเฉพาะคำซ้ำและคำภาษาอังกฤษในประโยค
- **ป้องกันการใช้ผิดวัตถุประสงค์ (deepfake):** ฝังลายน้ำในเสียงที่สร้าง และยืนยันสิทธิ์ในเสียงให้รัดกุมขึ้น
- **Detachment ข้ามวัน** — ปัจจุบันนับได้ภายใน session เดียว
- **ชุดทดสอบความปลอดภัย** เพื่อวัดผล guardrail เป็นตัวเลข
- อินเทอร์เฟซเว็บ / มือถือ

## เครดิต

- [F5-TTS](https://github.com/SWivid/F5-TTS) — Chen et al., *F5-TTS: A Fairytaler that Fakes Fluent and Faithful Speech with Flow Matching* (2024)
- [F5-TTS-THAI](https://huggingface.co/VIZINTZOR/F5-TTS-THAI) โดย VIZINTZOR — โมเดลภาษาไทย (CC-BY-4.0), แพ็กเกจ [f5-tts-th](https://github.com/VYNCX/F5-TTS-THAI)
- [Whisper large-v3-turbo](https://huggingface.co/openai/whisper-large-v3-turbo) โดย OpenAI (MIT)
- [Vocos](https://huggingface.co/charactr/vocos-mel-24khz) โดย Charactr — vocoder
- [PyThaiNLP](https://github.com/PyThaiNLP/pythainlp)

โค้ดของโปรเจกต์นี้ใช้สัญญาอนุญาต MIT (ดู `LICENSE`) — โมเดลที่ดาวน์โหลดมาใช้เป็นไปตามสัญญาอนุญาตของแต่ละโมเดล
