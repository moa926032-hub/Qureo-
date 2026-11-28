import json
import os
import sys
import time
import threading
import requests
from flask import Flask, render_template_string, request, jsonify

# استيراد مكتبة التليجرام
try:
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes
except ImportError:
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "python-telegram-bot"])
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes

# ============================================================
# 1. إعدادات السيرفر والتليجرام
# ============================================================
app = Flask(__name__)
DB_FILE = "users_db.json"

# ======== الإعدادات بتاعتك (غيرها) ========
BOT_TOKEN = "9206916414:AAEr1PFbSOuR2NjbkuvRTMuat_I3UnfR-Tw"  # <--- ضع التوكن هنا
ADMIN_CHAT_ID = "9067196275"     # <--- الـ ID بتاعك
DEFAULT_LIMIT = 3                # <--- الليمت الافتراضي
# ==========================================

def send_admin_alert(text):
    if not BOT_TOKEN or BOT_TOKEN == "ضع_توكن_البوت_هنا": return
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", 
            json={"chat_id": ADMIN_CHAT_ID, "text": text, "parse_mode": "HTML"}, 
            timeout=5
        )
    except:
        pass

def load_db():
    if os.path.exists(DB_FILE):
        with open(DB_FILE, "r") as f: return json.load(f)
    return {}

def save_db(db):
    with open(DB_FILE, "w") as f: json.dump(db, f)

# تعريف المتغيرات بشكل سليم
current_logs = []
is_done = False
is_success = False

# ============================================================
# 2. دوال التحقق من الليمت
# ============================================================
def check_limit_and_update(student_id):
    db = load_db()
    if student_id not in db:
        db[student_id] = {"limit": DEFAULT_LIMIT, "used": 0}
    if db[student_id]["limit"] != -1 and db[student_id]["used"] >= db[student_id]["limit"]:
        return False, 0
    db[student_id]["used"] += 1
    save_db(db)
    remaining = "غير محدود" if db[student_id]["limit"] == -1 else (db[student_id]["limit"] - db[student_id]["used"])
    return True, remaining

# ============================================================
# 3. الأداة الأصلية (بدون rich - طباعة مباشرة)
# ============================================================
TIMEOUT = 20

def add_log(msg):
    global current_logs
    current_logs.append(str(msg))
    print(msg) # عشان يظهر في الكونسول برضه

def safe_json(response):
    try: return response.json()
    except: return None

class QureoClient:
    BASE = "https://me-tp.qureo.education/api/study"
    LOGIN = "https://me-portal.qureo.education/oauth2/password-login"
    USERINFO = "https://me-portal.qureo.education/oauth2/userinfo"
    TP_HOME = "https://me-tp.qureo.education/"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36",
            "Content-Type": "application/json",
            "origin": "https://me-portal.qureo.education",
            "referer": "https://me-portal.qureo.education/login",
        })
        self.userinfo = {}
        self.courses = []

    def login(self, student_id, password):
        r = self.session.post(self.LOGIN, data=json.dumps({"student_id": student_id, "password": password}), allow_redirects=False, timeout=TIMEOUT)
        if r.status_code not in (200, 302): raise RuntimeError(f"Login failed (HTTP {r.status_code})")
        u = self.session.get(self.USERINFO, timeout=TIMEOUT)
        self.userinfo = safe_json(u) or {}
        if not self.userinfo.get("id"): raise RuntimeError("Invalid credentials or missing profile")
        raw = self.userinfo.get("available_courses") or []
        real = [c for c in raw if "trial" not in (c.get("course_code") or "").lower() and "trial" not in (c.get("content_id") or "").lower()]
        self.courses = real or raw
        return self.userinfo

    def is_grade_two(self):
        has_python = any("python" in ((c.get("course_code") or c.get("content_id") or "").lower()) for c in self.courses)
        return len(self.courses) >= 2 or has_python

    def find_course(self, keyword):
        kw = keyword.lower()
        for c in self.courses:
            text = f"{c.get('course_code', '')} {c.get('content_id', '')}".lower()
            if kw == "javascript" and ("javascript" in text or ("java" in text and "python" not in text)): return c
            if kw == "python" and "python" in text: return c
        return None

    def _select_course(self, content_id):
        self.session.headers.update({"referer": self.TP_HOME})
        self.session.cookies.set("student_selected_content_id", content_id, domain="me-tp.qureo.education")
        self.session.get(f"{self.TP_HOME}?content_id={content_id}", allow_redirects=False, timeout=TIMEOUT)
        self.session.get(f"{self.BASE}/students/me", allow_redirects=True, timeout=TIMEOUT)

    def _get_section_id(self, content_id):
        data = safe_json(self.session.get(f"{self.BASE}/courses/{content_id}", timeout=TIMEOUT)) or {}
        basic = data.get("basic_section")
        if isinstance(basic, dict) and basic.get("id") is not None: return basic["id"]
        sections = data.get("sections")
        if isinstance(sections, list) and sections and isinstance(sections[0], dict): return sections[0]["id"]
        return 5 if content_id == "javascript_ar" else None

    def _get_test_result(self, cid, is_review):
        path = "review/result" if is_review else "test/result"
        data = safe_json(self.session.get(f"{self.BASE}/students/chapters/{cid}/{path}", timeout=TIMEOUT))
        if isinstance(data, dict) and "result" in data: return data["result"]
        return data or {}

    def _extract_answers(self, result):
        answers = {}
        for c in result.get("choice_results", []):
            correct = next((ch["choice"]["id"] for ch in c.get("choices", []) if ch.get("correct")), None)
            if correct: answers[c["question_id"]] = ("choice", correct)
        for d in result.get("description_results", []):
            if d.get("model_answer"): answers[d["question_id"]] = ("desc", d["model_answer"])
        return answers

    def _solve_try_talk(self, talk, default_lang):
        talk_type = talk.get("type", "try")
        body = talk.get("body") or {}
        codes = body.get("codes", [])
        if not codes: return
        code = next((c for c in codes if c.get("editable")), codes[0])
        editor_type = body.get("editor_type", "code")
        lang = code.get("lang") or default_lang
        url = f"{self.BASE}/students/lecture-talks/{talk['id']}"
        if editor_type == "demo":
            self.session.put(url, json={"value": {f"{talk_type}_demo": {"lang": lang, "answer": code.get("code") or ""}}}, timeout=TIMEOUT)
            return
        if editor_type in ("part", "line"):
            placeholders = code.get("placeholders") or []
            if not placeholders: return
            partial = [{"name": p.get("name", ""), "code": p.get("model_answer", "")} for p in placeholders]
            r = self.session.put(url, json={"value": {f"{talk_type}_partial": {"lang": lang, "answers": partial}}}, timeout=TIMEOUT)
            if r.status_code != 200:
                values = [p.get("model_answer", "") for p in placeholders]
                self.session.put(url, json={"value": {talk_type: {"lang": lang, "answer": json.dumps({"parts": values})}}}, timeout=TIMEOUT)
            return
        answer = code.get("model_answer") or ""
        if answer: self.session.put(url, json={"value": {talk_type: {"lang": lang, "answer": answer}}}, timeout=TIMEOUT)

    def _solve_talk(self, talk, default_lang):
        ttype = talk.get("type")
        body = talk.get("body") or {}
        url = f"{self.BASE}/students/lecture-talks/{talk['id']}"
        if ttype in ("choice_question", "choice_survey"):
            choices = body.get("choices", [])
            if choices: self.session.put(url, json={"value": {ttype: {"value": choices[0]["value"]}}}, timeout=TIMEOUT)
        elif ttype == "puzzle":
            model = body.get("model_answer") or [c.get("id", "") for c in (body.get("cards") or []) if isinstance(c, dict) and c.get("id")]
            if model: self.session.put(url, json={"value": {"puzzle": {"answer": model}}}, timeout=TIMEOUT)
        elif ttype in ("try", "try_large"): self._solve_try_talk(talk, default_lang)

    def _solve_lectures(self, lectures, default_lang):
        for lec in lectures:
            lid = lec["id"]
            self.session.put(f"{self.BASE}/students/lectures/{lid}", timeout=TIMEOUT)
            lec_data = safe_json(self.session.get(f"{self.BASE}/lectures/{lid}", timeout=TIMEOUT)) or {}
            for talk in lec_data.get("talks", []): self._solve_talk(talk, default_lang)
            self.session.put(f"{self.BASE}/students/lectures/{lid}/complete", timeout=TIMEOUT)
            time.sleep(0.05)

    def _answer_question(self, qid, typ, val, is_review):
        path = "review-questions" if is_review else "test-questions"
        if typ == "choice": self.session.put(f"{self.BASE}/students/{path}/{qid}/answer/choice", json={"choice_id": val}, timeout=TIMEOUT)
        else: self.session.put(f"{self.BASE}/students/{path}/{qid}/answer/description", json={"answer_code": val}, timeout=TIMEOUT)

    def _fill_dummy(self, questions, is_review, default_lang):
        for q in questions:
            if not isinstance(q, dict) or "question" not in q: continue
            qid = q["question"]["id"]
            choices = q.get("choices")
            if choices: self._answer_question(qid, "choice", choices[0]["id"], is_review)
            elif q.get("descriptions") is not None:
                descs = q.get("descriptions") or []
                editable = next((d for d in descs if isinstance(d, dict) and d.get("editable")), descs[0] if descs else {})
                lang = (editable.get("lang") if isinstance(editable, dict) else None) or default_lang
                dummy = "print()" if "python" in lang.lower() else "console.log();"
                self._answer_question(qid, "desc", dummy, is_review)

    def _submit_answers(self, questions, answers, is_review):
        for q in questions:
            if not isinstance(q, dict) or "question" not in q: continue
            qid = q["question"]["id"]
            if qid in answers:
                typ, val = answers[qid]
                self._answer_question(qid, typ, val, is_review)

    def _solve_chapter(self, cid, is_review, default_lang, update_status):
        ch = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}", timeout=TIMEOUT)) or {}
        if not ch: return
        lectures = sorted(ch.get("lectures", []), key=lambda x: x["seq"])
        total = (ch.get("chapter") or {}).get("question_count", 0)
        state = safe_json(self.session.get(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)) or {}
        result = self._get_test_result(cid, is_review)
        correct = result.get("correct_count", 0) or 0
        if not state.get("work_in_process") and state.get("visible_result") and correct >= total: return
        
        update_status(f"Ch {cid} | Lectures")
        self._solve_lectures(lectures, default_lang)
        if total == 0 or correct >= total: return
        
        update_status(f"Ch {cid} | Test")
        self.session.put(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)
        time.sleep(0.3)
        questions = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}/test", timeout=TIMEOUT))
        if not isinstance(questions, list) or not questions: return
        
        answers = self._extract_answers(result)
        if len(answers) < len(questions):
            update_status(f"Ch {cid} | Probing")
            self._fill_dummy(questions, is_review, default_lang)
            time.sleep(1.2)
            result = self._get_test_result(cid, is_review)
            correct = result.get("correct_count", 0) or 0
            answers = self._extract_answers(result)
            if correct >= total: return
            self.session.put(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)
            time.sleep(0.5)
            questions = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}/test", timeout=TIMEOUT))
            if not isinstance(questions, list) or not questions: return
            
        update_status(f"Ch {cid} | Solving")
        self._submit_answers(questions, answers, is_review)
        time.sleep(1.2)
        result = self._get_test_result(cid, is_review)
        correct = result.get("correct_count", 0) or 0
        if 0 < correct < total:
            answers = self._extract_answers(result)
            if len(answers) >= total:
                update_status(f"Ch {cid} | Retry")
                self.session.put(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)
                time.sleep(0.5)
                questions = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}/test", timeout=TIMEOUT))
                if isinstance(questions, list) and questions:
                    self._submit_answers(questions, answers, is_review)
                    time.sleep(1.2)

    def run_course(self, course, label):
        content_id = course["content_id"]
        default_lang = "python" if "python" in content_id.lower() else "javascript"
        self._select_course(content_id)
        section_id = self._get_section_id(content_id)
        if section_id is None: 
            add_log(f"❌ Section not found for {label}")
            return
        chapters = (safe_json(self.session.get(f"{self.BASE}/sections/{section_id}", timeout=TIMEOUT)) or {}).get("chapters", [])
        if not chapters:
            add_log(f"❌ No chapters found for {label}")
            return
        chapters.sort(key=lambda c: c.get("seq", 0))
        
        add_log(f"⏳ بدء حل مادة {label} ({len(chapters)} فصل)")
        for i, ch in enumerate(chapters):
            is_review = ch.get("test_type", "review") == "review"
            try: 
                self._solve_chapter(ch["id"], is_review, default_lang, lambda st: add_log(st))
            except Exception as e: 
                add_log(f"⚠️ خطأ في الفصل {ch['id']}: {e}")
            add_log(f"✅ تم الفصل {i+1}/{len(chapters)}")
            time.sleep(0.1)
        add_log(f"🏁 انتهت مادة {label}")

class SPXClient:
    BASE = "https://egy.app.spx-learning-square.com/api/v1"
    ORIGIN = "https://egy.app.spx-learning-square.com"
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": "Mozilla/5.0", "Content-Type": "application/json", "Origin": self.ORIGIN})
        self.subjects = []
    def login(self, login_id, password):
        r = self.session.post(f"{self.BASE}/auth/login", json={"login_id": login_id, "password": password}, timeout=TIMEOUT)
        body = safe_json(r) or {}
        if r.status_code != 200 or not body.get("success"): raise RuntimeError(f"SPX login failed")
        me = safe_json(self.session.get(f"{self.BASE}/auth/me", timeout=TIMEOUT)) or {}
        userinfo = me.get("data") or body.get("data") or {}
        if not userinfo.get("id"): raise RuntimeError("SPX profile unavailable")
        raw = (safe_json(self.session.get(f"{self.BASE}/subjects", timeout=TIMEOUT)) or {}).get("data") or []
        self.subjects = [s for s in raw if s.get("kind") != "game"]
        return userinfo
    def _get_curriculum(self, subject_id):
        data = (safe_json(self.session.get(f"{self.BASE}/subjects/{subject_id}/curriculum", timeout=TIMEOUT)) or {}).get("data")
        return data if isinstance(data, list) else []
    def _solve_chapter(self, subject_id, chapter_id):
        r = self.session.get(f"{self.BASE}/chapters/{chapter_id}/blocks", timeout=TIMEOUT)
        if r.status_code != 200: return False
        data = (safe_json(r) or {}).get("data") or {}
        chapter_info = data.get("chapter") or {}
        if chapter_info.get("is_completed"): return True
        cleared = set(chapter_info.get("cleared_block_ids") or [])
        q_blocks = [b for b in (data.get("blocks") or []) if b.get("type") == "question" and b.get("id") not in cleared]
        for block in q_blocks:
            for opt in (block.get("options") or []):
                ans_r = self.session.post(f"{self.BASE}/chapters/{chapter_id}/answer", json={"block_id": block["id"], "selected_option_id": opt["id"], "hint_used": 0}, timeout=TIMEOUT)
                if ans_r.status_code == 200 and (safe_json(ans_r) or {}).get("data", {}).get("is_correct"): break
                time.sleep(0.03)
        comp_r = self.session.post(f"{self.BASE}/chapters/{chapter_id}/complete", json={}, timeout=TIMEOUT)
        if comp_r.status_code == 200 and (safe_json(comp_r) or {}).get("success"):
            self.session.post(f"{self.BASE}/subjects/{subject_id}/achievements/unlock", json={}, timeout=TIMEOUT)
            return True
        return False
    def _complete_review(self, review_id):
        self.session.get(f"{self.BASE}/reviews/{review_id}/items", timeout=TIMEOUT)
        r = self.session.post(f"{self.BASE}/reviews/{review_id}/complete", json={}, timeout=TIMEOUT)
        return r.status_code == 200 and bool((safe_json(r) or {}).get("success"))
    def run_all(self):
        for sub in self.subjects:
            sid = sub["id"]
            self.session.headers.update({"Referer": f"{self.ORIGIN}/subjects/{sid}/curriculum"})
            self.session.post(f"{self.BASE}/subjects/{sid}/media-cookie", json={}, timeout=TIMEOUT)
            add_log(f"⏳ بدء الثقافة المالية ({sid})")
            while True:
                curriculum = self._get_curriculum(sid)
                if not curriculum: break
                next_item = None
                for unit in curriculum:
                    for item in unit.get("items") or []:
                        if item.get("is_unlocked") and not item.get("is_completed"): next_item = item; break
                    if next_item: break
                if not next_item: break
                try:
                    if next_item.get("item_type") == "chapter": ok = self._solve_chapter(sid, next_item["id"])
                    elif next_item.get("item_type") == "review": ok = self._complete_review(next_item["id"])
                    else: break
                    add_log(f"✅ تم {next_item.get('item_type')} {next_item['id']}")
                except Exception as e: 
                    add_log(f"⚠️ خطأ: {e}")
                    break
                if not ok: break
                time.sleep(0.1)

def run_spx(student_id, password):
    spx = SPXClient()
    spx.login(student_id, password)
    spx.run_all()

def execute_solver(student_id, password, choice):
    global current_logs, is_done, is_success
    try:
        add_log("🚀 بدء التشغيل...")
        qureo = QureoClient()
        add_log("⏳ جاري تسجيل الدخول لـ Qureo...")
        qureo.login(student_id, password)
        grade_two = qureo.is_grade_two()
        add_log(f"✅ تم تسجيل الدخول | Grade {'2' if grade_two else '1'}")
        
        if not grade_two:
            js_course = qureo.find_course("javascript") or (qureo.courses[0] if qureo.courses else None)
            if js_course: qureo.run_course(js_course, "JavaScript")
        else:
            if choice in ("1", "4"):
                js_course = qureo.find_course("javascript")
                if js_course: qureo.run_course(js_course, "JavaScript")
                else: add_log("⚠️ مادة JavaScript غير موجودة")
            if choice in ("2", "4"):
                py_course = qureo.find_course("python")
                if py_course: qureo.run_course(py_course, "Python")
                else: add_log("⚠️ مادة Python غير موجودة")
            if choice in ("3", "4"): 
                add_log("⏳ جاري الدخول للثقافة المالية...")
                run_spx(student_id, password)
                
        add_log("🎉 SUCCESS | تم يالشيخ!")
        is_success = True
    except Exception as exc:
        add_log(f"❌ FATAL_ERROR: {exc}")
        is_success = False
    finally:
        is_done = True

# ============================================================
# 4. أوامر بوت التليجرام
# ============================================================
async def add_limit_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if str(update.effective_user.id) != str(ADMIN_CHAT_ID): return
    try:
        student_id = context.args[0]
        amount = int(context.args[1])
        db = load_db()
        if student_id not in db:
            db[student_id] = {"limit": DEFAULT_LIMIT, "used": 0}
        db[student_id]["limit"] += amount
        save_db(db)
        await update.message.reply_text(f"✅ تم زيادة الليمت للطالب {student_id} بمقدار {amount}.\nالليمت الحالي: {db[student_id]['limit']}")
    except IndexError:
        await update.message.reply_text("⚠️ الاستخدام الصحيح:\n`/addlimit [ID] [العدد]`", parse_mode="Markdown")
    except Exception as e:
        await update.message.reply_text(f"خطأ: {e}")

def run_telegram_bot():
    if not BOT_TOKEN or BOT_TOKEN == "ضع_توكن_البوت_هنا":
        print("⚠️ لم يتم تشغيل البوت لأن التوكن غير موجود.")
        return
    try:
        app_bot = Application.builder().token(BOT_TOKEN).build()
        app_bot.add_handler(CommandHandler("addlimit", add_limit_cmd))
        print("✅ بوت التليجرام شغال...")
        app_bot.run_polling(stop_signals=None)
    except Exception as e:
        print(f"❌ خطأ في تشغيل بوت التليجرام: {e}")

# ============================================================
# 5. واجهة الموقع
# ============================================================
HTML_PAGE = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
    <meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Solver Pro</title>
    <link href="https://fonts.googleapis.com/css2?family=Cairo:wght@400;700;900&display=swap" rel="stylesheet">
    <style>
        :root { --bg: #0f172a; --card: #1e293b; --primary: #3b82f6; --success: #10b981; --danger: #ef4444; --text: #f8fafc; --muted: #94a3b8; }
        * { box-sizing: border-box; margin: 0; padding: 0; font-family: 'Cairo', sans-serif; }
        body { background: var(--bg); color: var(--text); display: flex; justify-content: center; align-items: center; min-height: 100vh; padding: 20px; background-image: radial-gradient(circle at top right, #1e1b4b, transparent 40%), radial-gradient(circle at bottom left, #172554, transparent 40%); }
        .container { background: var(--card); border-radius: 20px; padding: 40px; width: 100%; max-width: 500px; box-shadow: 0 20px 50px rgba(0,0,0,0.5); border: 1px solid rgba(255,255,255,0.05); position: relative; overflow: hidden; }
        .container::before { content: ''; position: absolute; top: 0; left: 0; width: 100%; height: 4px; background: linear-gradient(90deg, #3b82f6, #8b5cf6, #ec4899); }
        h1 { text-align: center; margin-bottom: 30px; font-size: 28px; font-weight: 900; } h1 span { color: var(--primary); }
        .input-group { margin-bottom: 20px; } .input-group label { display: block; margin-bottom: 8px; font-size: 14px; color: var(--muted); }
        .input-group input, .input-group select { width: 100%; padding: 14px; border-radius: 10px; border: 1px solid rgba(255,255,255,0.1); background: rgba(0,0,0,0.2); color: white; font-size: 16px; transition: 0.3s; }
        .input-group input:focus, .input-group select:focus { outline: none; border-color: var(--primary); box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.2); }
        .btn { width: 100%; padding: 16px; border-radius: 10px; border: none; background: var(--primary); color: white; font-size: 18px; font-weight: 700; cursor: pointer; transition: 0.3s; display: flex; justify-content: center; align-items: center; gap: 10px; }
        .btn:hover { filter: brightness(1.1); transform: translateY(-2px); } .btn:disabled { background: #475569; cursor: not-allowed; transform: none; }
        #result-area { display: none; margin-top: 25px; text-align: center; }
        .timeline { background: rgba(0,0,0,0.3); border-radius: 10px; padding: 15px; text-align: right; max-height: 200px; overflow-y: auto; font-family: monospace; font-size: 14px; border: 1px solid rgba(255,255,255,0.05); margin-top: 15px; }
        .timeline p { margin-bottom: 8px; border-bottom: 1px solid rgba(255,255,255,0.05); padding-bottom: 5px; }
        .status-badge { display: inline-block; padding: 8px 20px; border-radius: 50px; font-weight: 700; margin-bottom: 15px; }
        .status-success { background: rgba(16, 185, 129, 0.2); color: var(--success); border: 1px solid var(--success); }
        .status-error { background: rgba(239, 68, 68, 0.2); color: var(--danger); border: 1px solid var(--danger); }
        .footer-links { display: flex; justify-content: space-between; margin-top: 30px; padding-top: 20px; border-top: 1px solid rgba(255,255,255,0.05); }
        .footer-links a { color: var(--muted); text-decoration: none; font-size: 14px; transition: 0.3s; } .footer-links a:hover { color: var(--primary); }
        .spinner { display: none; width: 20px; height: 20px; border: 3px solid rgba(255,255,255,0.3); border-top-color: white; border-radius: 50%; animation: spin 1s linear infinite; }
        @keyframes spin { to { transform: rotate(360deg); } }
    </style>
</head>
<body>
    <div class="container">
        <h1>منصة <span>Solver Pro</span></h1>
        <div id="form-area">
            <div class="input-group"><label>ID تسجيل الدخول</label><input type="text" id="sid" placeholder="أدخل رقم الـ ID"></div>
            <div class="input-group"><label>الباسورد</label><input type="password" id="pwd" placeholder="أدخل الباسورد"></div>
            <div class="input-group">
                <label>المادة</label>
                <select id="subject">
                    <option value="1">🟦 حل JavaScript</option>
                    <option value="2">🟩 حل Python</option>
                    <option value="3">🟥 حل ثقافة مالية</option>
                </select>
            </div>
            <button class="btn" id="solve-btn" onclick="startSolve()">
                <span id="btn-text">🚀 بدء الحل الآن</span>
                <div class="spinner" id="loader"></div>
            </button>
        </div>
        <div id="result-area">
            <div id="status-badge" class="status-badge"></div>
            <h3 id="main-msg" style="margin-bottom:10px;"></h3>
            <div class="timeline" id="timeline"></div>
            <button class="btn" style="background: #334155; margin-top: 15px;" onclick="resetForm()">🔄 حل مادة أخرى</button>
        </div>
        <div class="footer-links">
            <a href="https://t.me/f_v_o12" target="_blank">👨‍💻 المطور</a>
            <a href="https://t.me/mo_f_u" target="_blank">📢 القناة</a>
        </div>
    </div>
    <script>
        let pollInterval;
        async function startSolve() {
            const sid = document.getElementById('sid').value.trim();
            const pwd = document.getElementById('pwd').value.trim();
            const subject = document.getElementById('subject').value;
            if (!sid || !pwd) { alert('أدخل الـ ID والباسورد!'); return; }
            document.getElementById('solve-btn').disabled = true;
            document.getElementById('btn-text').innerText = '⏳ جاري الاتصال...';
            document.getElementById('loader').style.display = 'block';
            try {
                const res = await fetch('/api/solve', { method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: sid, password: pwd, subject: subject}) });
                const data = await res.json();
                if (data.status === 'error') { showResult('error', data.message); } 
                else {
                    showResult('success', data.message);
                    document.getElementById('timeline').innerHTML = '<p>⏳ بدء العملية...</p>';
                    pollInterval = setInterval(checkStatus, 1500);
                }
            } catch (e) { showResult('error', 'حدث خطأ في الاتصال.'); }
        }
        async function checkStatus() {
            try {
                const res = await fetch('/api/status');
                const data = await res.json();
                if (data.logs && data.logs.length > 0) {
                    document.getElementById('timeline').innerHTML = data.logs.map(log => `<p>${log}</p>`).join('');
                    document.getElementById('timeline').scrollTop = document.getElementById('timeline').scrollHeight;
                }
                if (data.done) {
                    clearInterval(pollInterval);
                    if (data.success) { showResult('success', '✅ تم يالشيخ!'); } 
                    else { showResult('error', '⚠️ واجهت الأداة مشكلة، تأكد من البيانات.'); }
                }
            } catch (e) {}
        }
        function showResult(type, message) {
            document.getElementById('form-area').style.display = 'none';
            document.getElementById('result-area').style.display = 'block';
            document.getElementById('solve-btn').disabled = false;
            document.getElementById('btn-text').innerText = '🚀 بدء الحل الآن';
            document.getElementById('loader').style.display = 'none';
            const badge = document.getElementById('status-badge');
            badge.className = 'status-badge ' + (type === 'success' ? 'status-success' : 'status-error');
            badge.innerText = type === 'success' ? 'نجاح' : 'فشل';
            document.getElementById('main-msg').innerText = message;
        }
        function resetForm() {
            document.getElementById('form-area').style.display = 'block';
            document.getElementById('result-area').style.display = 'none';
            document.getElementById('timeline').innerHTML = '';
        }
    </script>
</body>
</html>
"""

@app.route('/')
def index():
    return render_template_string(HTML_PAGE)

@app.route('/api/solve', methods=['POST'])
def api_solve():
    global current_logs, is_done, is_success
    data = request.json
    sid = data.get("id")
    pwd = data.get("password")
    subj = data.get("subject")

    if not sid or not pwd or not subj:
        return jsonify({"status": "error", "message": "بيانات ناقصة!"})
        
    allowed, remaining = check_limit_and_update(sid)
    if not allowed:
        return jsonify({"status": "error", "message": "❌ انتهى الليمت بتاعك. كلم المطور @f_v_o12"})

    current_logs = ["⏳ جاري تجهيز الأداة..."]
    is_done = False
    is_success = False

    send_admin_alert(f"🔔 محاولة حل جديدة!\nID: <code>{sid}</code>\nالمادة: {subj}\nالمتبقي له: {remaining}")

    threading.Thread(target=execute_solver, args=(sid, pwd, subj)).start()
    
    return jsonify({"status": "success", "message": f"✅ جاري الحل الآن... (المتبقي لك: {remaining})"})

@app.route('/api/status')
def api_status():
    return jsonify({
        "logs": current_logs[-15:],
        "done": is_done,
        "success": is_success
    })

if __name__ == '__main__':
    threading.Thread(target=run_telegram_bot, daemon=True).start()
    app.run(host='0.0.0.0', port=8080, debug=False, use_reloader=False)
