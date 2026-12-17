"""จุดเริ่มต้นของโปรแกรมใน terminal

  python -m echo_cli setup --name แม่ --voice mom.m4a --chat line_export.txt --speaker "แม่"
  python -m echo_cli chat
  python -m echo_cli list
  python -m echo_cli purge
"""
import argparse
import re
import sys
import time
from pathlib import Path

from . import audio, config, profile, safety, session as sess
from .chat import take_turn
from .llm import LLMError, make_llm
from .tts import make_tts

BANNER = """
──────────────────────────────────────────────
  เสียงสะท้อนแห่งความทรงจำ (ต้นแบบ terminal)
──────────────────────────────────────────────
  • นี่คือระบบจำลองจากความทรงจำ ไม่ใช่ตัวบุคคลจริง
  • ไม่ใช่การรักษาทางการแพทย์ ถ้ารู้สึกไม่ไหว โทร 1323 ได้ตลอด 24 ชม.
  • ข้อมูลทั้งหมดอยู่ในเครื่องนี้ และถูกลบอัตโนมัติเมื่อครบ 24 ชม.
"""


def ask_yes(prompt: str) -> bool:
    return input(f"{prompt} [y/n]: ").strip().lower() in {"y", "yes", "ใช่", "ช"}


def screening() -> bool:
    """คัดกรองก่อนใช้งาน (Exclusion Criteria แบบย่อ)"""
    print("\nก่อนเริ่ม ขอถามสั้นๆ 2 ข้อ (ตอบตามจริง ไม่มีการบันทึก)")
    q1 = ask_yes("1) ช่วง 2 สัปดาห์ที่ผ่านมา เคยมีความคิดอยากตายหรืออยากทำร้ายตัวเองไหม")
    q2 = ask_yes("2) ตอนนี้กำลังรักษาอาการทางจิตเวชที่แพทย์แนะนำให้หลีกเลี่ยงสิ่งกระตุ้นหรือไม่")
    if q1 or q2:
        print(safety.crisis_message("คุณ"))
        print("ระบบนี้ยังไม่เหมาะกับช่วงเวลานี้ แนะนำให้ปรึกษาผู้เชี่ยวชาญก่อนนะ")
        return False
    return True


def prepare_voice(a, s):
    """โยนคลิปมาไฟล์เดียว → ระบบหาช่วงเสียงพูด ให้ฟังแล้วยืนยัน → ถอดความอัตโนมัติ"""
    from . import voiceprep
    src = s.path / "source.wav"
    ref = s.path / "reference.wav"
    total = audio.convert_to_reference_wav(Path(a.voice).expanduser(), src)
    print(f"✓ อ่านคลิปได้ ยาว {total:.0f} วินาที")
    try:
        if a.clip_start is not None or a.clip_end is not None:   # ทางเลือกขั้นสูง: กำหนดช่วงเอง
            seg = voiceprep.Segment(a.clip_start or 0, a.clip_end or total, 0)
            voiceprep.write_segment(src, seg, ref)
        else:
            seg = voiceprep.choose_interactively(src, ref, a.name)
            if not seg:
                ref.unlink(missing_ok=True)
                print("  → จะใช้เสียง Kanya ของ macOS แทนเสียงโคลน")
                return
        print(f"✓ เสียงต้นแบบ: {seg.length:.1f} วินาที")
    finally:
        src.unlink(missing_ok=True)   # ไม่เก็บคลิปเต็ม เก็บแค่ช่วงที่ใช้

    text = (a.voice_text or "").strip()
    if not text:
        print("… กำลังถอดความเสียง (ครั้งแรกจะดาวน์โหลดโมเดลถอดเสียง ~1.6GB)")
        try:
            text = voiceprep.transcribe(ref)
        except Exception as e:
            print(f"  ⚠ ถอดความไม่สำเร็จ: {e}")
        if text:
            print(f"  ระบบได้ยินว่า: “{text}”")
            if re.search(r"[A-Za-z]", text):
                print("  ⚠ มีคำภาษาอังกฤษ — โมเดลเสียงไทยอ่านได้ไม่ดี แนะนำพิมพ์ใหม่เป็นตัวไทย (เช่น Blazer → เบลเซอร์)")
            fix = input("  กด Enter ถ้าถูกต้อง หรือพิมพ์ข้อความที่ถูกแทน › ").strip()
            text = fix or text
        else:
            text = input("  พิมพ์สิ่งที่พูดในช่วงเสียงนี้ (เว้นว่าง = ไม่ใช้เสียงโคลน) › ").strip()
    if text:
        s.meta["reference_text"] = text
        print("✓ พร้อมโคลนเสียงแล้ว")


def cmd_setup(a):
    print(BANNER)
    print("ยืนยันความยินยอม:")
    if not ask_yes("ฉันมีสิทธิ์ใช้เสียงและข้อความเหล่านี้ (เป็นครอบครัว/ได้รับอนุญาต) "
                   "และเข้าใจว่าระบบเป็นเพียงตัวจำลอง"):
        print("ยกเลิก")
        return 1
    if not a.skip_screening and not screening():
        return 1

    llm = make_llm(a.mock)
    s = sess.create(a.name)
    try:
        if a.voice:
            prepare_voice(a, s)

        messages = []
        if a.chat:
            messages = profile.read_messages(Path(a.chat).expanduser(), a.speaker)
            print(f"✓ อ่านข้อความได้ {len(messages)} ข้อความ" + (f" (เฉพาะของ '{a.speaker}')" if a.speaker else ""))
            if not messages:
                print("  ⚠ ไม่พบข้อความ ตรวจชื่อใน --speaker ให้ตรงกับในไฟล์")
        print("… กำลังวิเคราะห์สไตล์การพูด")
        s.profile = profile.build_profile(llm, messages, a.name, a.user_called, a.self_ref)
        s.save()
    except (audio.AudioError, LLMError) as e:
        s.delete()
        print(f"✗ {e}")
        return 1

    p = s.profile
    print(f"\n✓ สร้างโปรไฟล์ '{a.name}' แล้ว (session {s.id})")
    print(f"  เรียกตัวเองว่า: {p.get('self_reference')}  |  เรียกผู้ใช้ว่า: {p.get('calls_user') or '-'}")
    if p.get("tone"):
        print(f"  โทน: {p['tone']}")
    if p.get("ending_particles"):
        print(f"  คำลงท้าย: {', '.join(p['ending_particles'])}")
    print(f"\nเริ่มคุยได้ด้วย:  python -m echo_cli chat --session {s.id}")
    return 0


def cmd_chat(a):
    removed = sess.purge_expired()
    if removed:
        print(f"(ลบ session ที่หมดอายุแล้ว: {', '.join(removed)})")
    s = sess.load(a.session)
    if not s:
        print("ไม่พบ session — สร้างก่อนด้วย: python -m echo_cli setup ...")
        return 1
    if s.user_turns >= config.MAX_TURNS:
        print("วันนี้คุยครบแล้ว พักก่อนนะ ระบบจะลบข้อมูลเมื่อครบ 24 ชม.")
        return 0

    llm = make_llm(a.mock)
    kind = a.tts
    if kind == "auto":
        kind = "clone" if (s.reference_wav and s.meta.get("reference_text")) else "say"
    try:
        tts = make_tts(kind, s, steps=a.voice_steps)
    except Exception as e:
        print(f"⚠ ใช้เสียงโคลนไม่ได้: {e}\n  → ใช้เสียง Kanya แทน")
        tts = make_tts("say", s)
    p = s.profile
    print(BANNER)
    print(f"  คุยกับ: {p['name']}   |   เสียง: {tts.name}" + ("   |   โหมดจำลอง (mock)" if a.mock else ""))
    left = s.seconds_left()
    if left:
        print(f"  เวลาที่เหลือของ session: {left / 3600:.1f} ชม.")
    print("  พิมพ์ /จบ หรือ /quit เพื่อออก, /ลบ เพื่อลบข้อมูลทั้งหมดทันที\n")

    while True:
        try:
            text = input("คุณ › ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not text:
            continue
        if text in {"/จบ", "/quit", "/exit"}:
            break
        if text in {"/ลบ", "/delete"}:
            s.delete()
            print("ลบข้อมูลของ session นี้ทั้งหมดแล้ว")
            return 0
        if s.expired():
            s.delete()
            print("ครบ 24 ชม. แล้ว ระบบลบข้อมูลทั้งหมดเรียบร้อย")
            return 0

        t0 = time.time()
        try:
            r = take_turn(s, llm, text, review=not a.no_review)
        except LLMError as e:
            print(f"  ✗ {e}")
            continue
        if r.crisis:
            print(r.text)
            if a.debug:
                print(f"  [debug] {r.info}")
            print("\nปิดการสนทนาไว้ก่อน ดูแลตัวเองนะ")
            return 0

        print(f"{p['name']} › {r.text}")
        if a.debug:
            print(f"  [debug {time.time() - t0:.1f}s] {r.info}")
        tts.speak(r.text)
        if r.ended:
            print("\n(วันนี้คุยครบแล้ว พักผ่อนนะ)")
            break
    return 0


def cmd_list(a):
    sess.purge_expired()
    items = sess.all_sessions()
    if not items:
        print("ยังไม่มี session")
    for s in items:
        left = s.seconds_left()
        status = "ยังไม่เริ่มคุย" if left is None else f"เหลือ {left / 3600:.1f} ชม."
        voice = "มีเสียง" if s.reference_wav else "ไม่มีเสียง"
        print(f"{s.id}  {s.meta.get('name')}  ({voice}, คุยไป {s.user_turns} ครั้ง, {status})")
    return 0


def cmd_purge(a):
    items = [sess.load(a.session)] if a.session else sess.all_sessions()
    items = [s for s in items if s]
    for s in items:
        s.delete()
    print(f"ลบแล้ว {len(items)} session")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="echo_cli", description="ต้นแบบระบบจำลองเสียงเพื่อสนับสนุนการบำบัดหลังการสูญเสีย")
    sub = ap.add_subparsers(dest="cmd", required=True)

    st = sub.add_parser("setup", help="สร้างโปรไฟล์บุคคลจากเสียงและข้อความ")
    st.add_argument("--name", required=True, help="ชื่อหรือความสัมพันธ์ เช่น แม่")
    st.add_argument("--voice", help="ไฟล์เสียง/วิดีโอ (.wav .mp3 .m4a .mp4 .mov)")
    st.add_argument("--voice-text", help="(ไม่บังคับ) ข้อความที่พูดในเสียงต้นแบบ ถ้าไม่ใส่ ระบบถอดความให้เอง")
    st.add_argument("--clip-start", type=float, help="(ไม่บังคับ) กำหนดช่วงเสียงเอง แทนการให้ระบบหา")
    st.add_argument("--clip-end", type=float, help="(ไม่บังคับ)")
    st.add_argument("--chat", help="ไฟล์ข้อความ (.txt หรือ export จาก LINE)")
    st.add_argument("--speaker", help="ชื่อผู้ส่งในไฟล์ LINE ที่ต้องการเก็บข้อความ")
    st.add_argument("--user-called", help="คำที่บุคคลนี้ใช้เรียกผู้ใช้ เช่น ลูก")
    st.add_argument("--self-ref", help="คำที่บุคคลนี้ใช้เรียกตัวเอง เช่น แม่")
    st.add_argument("--skip-screening", action="store_true", help="ข้ามแบบคัดกรอง (สำหรับนักพัฒนา)")
    st.add_argument("--mock", action="store_true", help="ไม่เรียก API")
    st.set_defaults(fn=cmd_setup)

    ch = sub.add_parser("chat", help="เริ่มคุย")
    ch.add_argument("--session", help="รหัส session (ค่าเริ่มต้น: ล่าสุด)")
    ch.add_argument("--tts", default="auto", choices=["auto", "clone", "say", "none"],
                    help="auto = ใช้เสียงโคลนถ้า session มีเสียงต้นแบบและข้อความ")
    ch.add_argument("--voice-steps", type=int, default=16,
                    help="จำนวนรอบของโมเดลเสียง: น้อย = เร็ว, มาก = ชัดขึ้น (16 ≈ 13 วิ, 32 ≈ 25 วิ ต่อประโยคบน M2)")
    ch.add_argument("--no-review", action="store_true", help="ข้ามการตรวจคำตอบ (เร็วขึ้น แต่ปลอดภัยน้อยลง)")
    ch.add_argument("--debug", action="store_true", help="แสดงผลการคัดกรองและเวลา")
    ch.add_argument("--mock", action="store_true", help="ไม่เรียก API")
    ch.set_defaults(fn=cmd_chat)

    sub.add_parser("list", help="ดู session ทั้งหมด").set_defaults(fn=cmd_list)
    pg = sub.add_parser("purge", help="ลบข้อมูลทันที")
    pg.add_argument("--session")
    pg.set_defaults(fn=cmd_purge)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
