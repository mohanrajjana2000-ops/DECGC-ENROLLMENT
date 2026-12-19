import io
import os
import json
import base64
import urllib.parse
from datetime import datetime

import requests
import numpy as np
import pandas as pd
import streamlit as st
from PIL import Image

try:
    import cv2
    HAS_CV2 = True
except Exception:
    HAS_CV2 = False

# ---------------- PAGE CONFIG ----------------
st.set_page_config(
    page_title="AssessDesk — Enrollment & OMR Suite",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------- SECRETS ----------------
def get_secret(key, default=""):
    try:
        return str(st.secrets.get(key, default)).strip()
    except Exception:
        return str(os.environ.get(key, default)).strip()

ENROLLMENT_WEBHOOK_URL = get_secret("ENROLLMENT_WEBHOOK_URL")
ENROLLMENT_WEBHOOK_TOKEN = get_secret("ENROLLMENT_WEBHOOK_TOKEN", "AD_SEC_2027")
GDRIVE_WEBHOOK_URL = get_secret("GDRIVE_WEBHOOK_URL")
DRIVE_FOLDER_ID = get_secret("DRIVE_FOLDER_ID")
GEMINI_API_KEY = get_secret("GEMINI_API_KEY")

# ---------------- STYLING ----------------
st.markdown("""
<style>
.hero-box {
    background: linear-gradient(135deg, #0b1933 0%, #142b55 100%);
    padding: 22px 26px;
    border-radius: 14px;
    color: #ffffff;
    margin-bottom: 18px;
}
.hero-title {
    font-size: 32px;
    font-weight: 800;
    margin: 0;
    letter-spacing: 0.4px;
}
.hero-sub {
    font-size: 14px;
    color: #cbd5e1;
    margin: 4px 0 14px 0;
}
.pill-row {
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
}
.pill {
    display: inline-block;
    padding: 5px 12px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 600;
    background: rgba(255,255,255,0.12);
    border: 1px solid rgba(255,255,255,0.22);
    color: #f8fafc;
}
.pill-on {
    background: rgba(16, 185, 129, 0.22);
    border-color: rgba(16, 185, 129, 0.55);
    color: #a7f3d0;
}
.metric-card {
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
    padding: 16px 18px;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
}
.metric-label {
    font-size: 11px;
    font-weight: 700;
    color: #64748b;
    text-transform: uppercase;
    letter-spacing: 0.6px;
}
.metric-val {
    font-size: 24px;
    font-weight: 800;
    color: #0f172a;
    margin-top: 4px;
}
.metric-sub {
    font-size: 12px;
    color: #64748b;
    margin-top: 2px;
}
</style>
""", unsafe_allow_html=True)

# ---------------- SESSION STATE ----------------
if "enrolled_df" not in st.session_state:
    st.session_state.enrolled_df = pd.DataFrame()
if "tests_list" not in st.session_state:
    st.session_state.tests_list = ["Mock Test 1"]
if "active_test" not in st.session_state:
    st.session_state.active_test = "Mock Test 1"
if "answer_keys" not in st.session_state:
    st.session_state.answer_keys = {}  # {test_name: {q_no: ans}}
if "scan_history" not in st.session_state:
    st.session_state.scan_history = {}  # {test_name: [dict, ...]}
if "restored_tests" not in st.session_state:
    st.session_state.restored_tests = set()

# ---------------- HELPER FUNCTIONS ----------------
def safe_test_id(test_name: str) -> str:
    return "".join(c.lower() if c.isalnum() else "_" for c in test_name).strip("_") or "mock_test_1"

def fetch_enrollment_records():
    if not ENROLLMENT_WEBHOOK_URL:
        return None, "Secrets-ல் ENROLLMENT_WEBHOOK_URL அமைக்கப்படவில்லை."
    try:
        params = {"token": ENROLLMENT_WEBHOOK_TOKEN} if ENROLLMENT_WEBHOOK_TOKEN else {}
        resp = requests.get(ENROLLMENT_WEBHOOK_URL, params=params, timeout=20)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict) and "records" in data:
            records = data["records"]
        elif isinstance(data, list):
            records = data
        else:
            return None, f"எதிர்பாராத பதில்: {str(data)[:180]}"
        df = pd.DataFrame(records)
        return df, f"{len(df)} மாணவர் பதிவுகள் Sync செய்யப்பட்டன."
    except Exception as e:
        return None, f"Sync பிழை: {e}"

def sync_test_to_gdrive(test_name: str):
    if not GDRIVE_WEBHOOK_URL or not DRIVE_FOLDER_ID:
        return False, "Secrets-ல் GDRIVE_WEBHOOK_URL அல்லது DRIVE_FOLDER_ID இல்லை."
    tid = safe_test_id(test_name)
    history = st.session_state.scan_history.get(test_name, [])
    history_filename = f"backup_{tid}_history.json"
    csv_filename = f"backup_{tid}_results.csv"

    csv_text = pd.DataFrame(history).to_csv(index=False) if history else ""
    payload = {
        "folder_id": DRIVE_FOLDER_ID,
        "index_json": json.dumps({"tests": st.session_state.tests_list}, ensure_ascii=False),
        "history_filename": history_filename,
        "history_json": json.dumps(history, ensure_ascii=False),
        "csv_filename": csv_filename,
        "csv_text": csv_text,
    }
    try:
        resp = requests.post(GDRIVE_WEBHOOK_URL, json=payload, timeout=25)
        resp.raise_for_status()
        res = resp.json()
        if res.get("ok"):
            return True, f"Google Drive-ல் '{history_filename}' சேமிக்கப்பட்டது."
        return False, f"Drive பிழை: {res.get('error', res)}"
    except Exception as e:
        return False, f"Drive Sync பிழை: {e}"

def restore_test_from_gdrive(test_name: str):
    if not GDRIVE_WEBHOOK_URL or not DRIVE_FOLDER_ID:
        return False, "Drive Secrets அமைக்கப்படவில்லை."
    tid = safe_test_id(test_name)
    filename = f"backup_{tid}_history.json"
    try:
        resp = requests.get(
            GDRIVE_WEBHOOK_URL,
            params={"action": "restore", "folder_id": DRIVE_FOLDER_ID, "filename": filename},
            timeout=20,
        )
        resp.raise_for_status()
        res = resp.json()
        if res.get("ok"):
            records = res.get("records", [])
            st.session_state.scan_history[test_name] = records
            return True, f"Drive-லிருந்து {len(records)} பதிவுகள் Restore செய்யப்பட்டன."
        return False, res.get("error", "Backup கோப்பு இல்லை.")
    except Exception as e:
        return False, f"Restore பிழை: {e}"

def ai_read_student_info(pil_img: Image.Image):
    if not GEMINI_API_KEY:
        return "", ""
    try:
        buf = io.BytesIO()
        pil_img.convert("RGB").save(buf, format="JPEG", quality=85)
        b64 = base64.b64encode(buf.getvalue()).decode("utf-8")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={GEMINI_API_KEY}"
        prompt = (
            "Extract the student's Name and Register Number from this OMR sheet image. "
            "Return ONLY valid JSON: {\"name\": \"...\", \"reg_no\": \"...\"}. "
            "If not found, leave empty string."
        )
        body = {
            "contents": [{
                "parts": [
                    {"text": prompt},
                    {"inline_data": {"mime_type": "image/jpeg", "data": b64}}
                ]
            }]
        }
        r = requests.post(url, json=body, timeout=20)
        if r.status_code == 200:
            txt = r.json()["candidates"][0]["content"]["parts"][0]["text"]
            txt = txt.replace("```json", "").replace("```", "").strip()
            parsed = json.loads(txt)
            return str(parsed.get("name", "")).strip(), str(parsed.get("reg_no", "")).strip()
    except Exception:
        pass
    return "", ""

def parse_answer_key_csv(uploaded_file):
    df = pd.read_csv(uploaded_file)
    cols = [c.strip().lower() for c in df.columns]
    df.columns = cols
    q_col = next((c for c in cols if c in ("qno", "q_no", "question", "question_no", "no", "q")), cols[0])
    a_col = next((c for c in cols if c in ("answer", "ans", "key", "correct", "option")), cols[1] if len(cols) > 1 else cols[0])
    key_map = {}
    for _, row in df.iterrows():
        try:
            q = int(float(row[q_col]))
            ans = str(row[a_col]).strip().upper()
            if ans:
                key_map[q] = ans
        except Exception:
            continue
    return key_map

def build_printable_enrollment_html(heading: str, reg_no: str, row_dict: dict):
    rows_html = ""
    for k, v in row_dict.items():
        rows_html += f"<tr><td style='font-weight:700;width:38%;padding:7px;border:1px solid #cbd5e1;'>{k}</td><td style='padding:7px;border:1px solid #cbd5e1;'>{v}</td></tr>"
    return f"""
    <div style="font-family:Arial,sans-serif;max-width:780px;margin:auto;padding:24px;border:2px solid #0f172a;background:#fff;color:#000;">
      <div style="text-align:center;border-bottom:2px solid #0f172a;padding-bottom:10px;margin-bottom:16px;">
        <h2 style="margin:0;font-size:18px;">{heading}</h2>
        <p style="margin:4px 0 0 0;font-size:13px;">STUDENT ENROLLMENT & STUDY CIRCLE REGISTRATION FORM</p>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <div><strong>Study Circle Reg. No:</strong> <span style="font-size:16px;font-weight:800;">{reg_no}</span></div>
        <div style="width:110px;height:130px;border:1px dashed #334155;display:flex;align-items:center;justify-content:center;font-size:11px;color:#475569;">Passport Photo</div>
      </div>
      <table style="width:100%;border-collapse:collapse;font-size:13px;">{rows_html}</table>
      <div style="display:flex;justify-content:space-between;margin-top:42px;font-size:13px;">
        <div>___________________________<br>Candidate Signature</div>
        <div>___________________________<br>Authorized Officer Signature</div>
      </div>
    </div>
    """

def build_omr_sheet_html(title: str, total_q: int, options_count: int):
    opts = ["A", "B", "C", "D", "E"][:options_count]
    cols = 4 if total_q > 100 else 2
    per_col = (total_q + cols - 1) // cols
    col_htmls = []
    for c in range(cols):
        start_q = c * per_col + 1
        end_q = min((c + 1) * per_col, total_q)
        rows = ""
        for q in range(start_q, end_q + 1):
            bubbles = "".join(
                f"<span style='display:inline-block;width:18px;height:18px;line-height:18px;text-align:center;border:1.4px solid #111;border-radius:50%;font-size:10px;margin:0 3px;'>{o}</span>"
                for o in opts
            )
            rows += f"<div style='display:flex;align-items:center;margin-bottom:4px;font-size:11px;'><span style='width:28px;font-weight:700;'>{q:03d}</span>{bubbles}</div>"
        col_htmls.append(f"<div style='flex:1;padding:0 6px;'>{rows}</div>")
    return f"""
    <html><body style="font-family:Arial,sans-serif;padding:18px;background:#fff;color:#000;">
      <div style="border:2px solid #000;padding:14px;">
        <h2 style="text-align:center;margin:0 0 6px 0;font-size:18px;">{title} — OMR ANSWER SHEET</h2>
        <div style="display:flex;justify-content:space-between;border-bottom:1.5px solid #000;padding-bottom:8px;margin-bottom:12px;font-size:12px;">
          <div><strong>Name:</strong> ___________________________</div>
          <div><strong>Reg. No:</strong> ___________________</div>
          <div><strong>Date:</strong> ____/____/2026</div>
        </div>
        <div style="display:flex;align-items:flex-start;">{''.join(col_htmls)}</div>
      </div>
    </body></html>
    """

# ---------------- HERO BANNER ----------------
enroll_pill = "pill-on" if ENROLLMENT_WEBHOOK_URL else ""
drive_pill = "pill-on" if (GDRIVE_WEBHOOK_URL and DRIVE_FOLDER_ID) else ""
ai_pill = "pill-on" if GEMINI_API_KEY else ""

st.markdown(f"""
<div class="hero-box">
  <div class="hero-title">AssessDesk</div>
  <div class="hero-sub">Student Enrollment &amp; Printable Forms &bull; Custom OMR Generator &bull; Instant Evaluation &bull; WhatsApp Result Desk</div>
  <div class="pill-row">
    <span class="pill {enroll_pill}">📋 Enrollment Auto-Sync: {'ON' if ENROLLMENT_WEBHOOK_URL else 'Offline/CSV'}</span>
    <span class="pill {drive_pill}">☁️ Drive Auto-Backup &amp; Restore: {'ON' if (GDRIVE_WEBHOOK_URL and DRIVE_FOLDER_ID) else 'OFF'}</span>
    <span class="pill {ai_pill}">✨ AI Name Reader: {'Active' if GEMINI_API_KEY else 'OFF'}</span>
  </div>
</div>
""", unsafe_allow_html=True)

# ---------------- MODE SWITCHER ----------------
mode = st.radio(
    "Select Module",
    ["📝 Enrollment (Student Registration & Printable Forms)", "🧪 Test (AssessDesk OMR & Evaluation)"],
    horizontal=True,
    label_visibility="collapsed",
)

# ==============================================================================
# MODULE 1: ENROLLMENT
# ==============================================================================
if mode.startswith("📝"):
    with st.sidebar:
        st.header("Enrollment Settings")
        reg_prefix = st.text_input("Registration Prefix", value="CBD2027")
        start_num = st.number_input("Start Number", min_value=1, value=1, step=1)
        form_heading = st.text_input(
            "Printable Form Heading",
            value="DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, COIMBATORE",
        )
        if st.button("🔄 Sync Now from Google Form", type="primary", use_container_width=True):
            with st.spinner("Google Form-லிருந்து Sync ஆகிறது..."):
                df_sync, msg = fetch_enrollment_records()
                if df_sync is not None:
                    st.session_state.enrolled_df = df_sync
                    st.success(msg)
                else:
                    st.error(msg)

        st.divider()
        csv_file = st.file_uploader("Upload Google Sheet CSV (Backup)", type=["csv"])
        if csv_file is not None:
            st.session_state.enrolled_df = pd.read_csv(csv_file)
            st.success(f"{len(st.session_state.enrolled_df)} பதிவுகள் CSV-லிருந்து ஏற்றப்பட்டன.")

    df_enr = st.session_state.enrolled_df.copy()
    total_students = len(df_enr)
    next_reg = f"{reg_prefix}{int(start_num) + total_students:04d}"

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f"<div class='metric-card'><div class='metric-label'>TOTAL ENROLLED STUDENTS</div><div class='metric-val'>{total_students}</div><div class='metric-sub'>Auto-Synced from Google Form</div></div>", unsafe_allow_html=True)
    with c2:
        st.markdown(f"<div class='metric-card'><div class='metric-label'>NEXT STUDY CIRCLE REG NO</div><div class='metric-val'>{next_reg}</div><div class='metric-sub'>Continuous Sequence ({reg_prefix}{int(start_num):04d}+)</div></div>", unsafe_allow_html=True)
    with c3:
        st.markdown("<div class='metric-card'><div class='metric-label'>PRINT FORMAT</div><div class='metric-val'>A4 Form</div><div class='metric-sub'>Photo + Signature + All Fields</div></div>", unsafe_allow_html=True)

    st.write("")
    if total_students == 0:
        st.info("இடதுபுறத்தில் உள்ள **Sync Now from Google Form** பட்டனை அழுத்தவும் அல்லது CSV கோப்பை Upload செய்யவும்.")
    else:
        reg_list = [f"{reg_prefix}{int(start_num) + i:04d}" for i in range(total_students)]
        df_enr.insert(0, "Study_Circle_Reg_No", reg_list)
        st.dataframe(df_enr, use_container_width=True)

        st.subheader("🖨️ Printable A4 Enrollment Form")
        sel_reg = st.selectbox("Select Student Reg No", reg_list)
        row_data = df_enr[df_enr["Study_Circle_Reg_No"] == sel_reg].iloc[0].to_dict()
        html_form = build_printable_enrollment_html(form_heading, sel_reg, row_data)
        st.download_button(
            "⬇️ Download Printable Form (HTML / Print to PDF)",
            data=html_form.encode("utf-8"),
            file_name=f"{sel_reg}_enrollment_form.html",
            mime="text/html",
        )
        with st.expander("Preview Printable Form"):
            st.components.v1.html(html_form, height=620, scrolling=True)

# ==============================================================================
# MODULE 2: TEST (OMR & EVALUATION)
# ==============================================================================
else:
    with st.sidebar:
        st.header("Test & OMR Settings")
        active_test = st.selectbox(
            "Select Active Test",
            st.session_state.tests_list,
            index=st.session_state.tests_list.index(st.session_state.active_test)
            if st.session_state.active_test in st.session_state.tests_list else 0,
        )
        st.session_state.active_test = active_test

        new_test = st.text_input("Create New Test Name", placeholder="e.g., TNPSC Group 4 Mock 2")
        if st.button("➕ Add New Test", use_container_width=True) and new_test.strip():
            nt = new_test.strip()
            if nt not in st.session_state.tests_list:
                st.session_state.tests_list.append(nt)
            st.session_state.active_test = nt
            st.rerun()

        st.divider()
        st.subheader("📄 Answer Key CSV")
        ak_file = st.file_uploader("Upload Answer Key (CSV: QNo, Answer)", type=["csv"], key=f"ak_{active_test}")
        if ak_file is not None:
            parsed_key = parse_answer_key_csv(ak_file)
            if parsed_key:
                st.session_state.answer_keys[active_test] = parsed_key
                st.success(f"{len(parsed_key)} வினாக்களுக்கான Answer Key ஏற்றப்பட்டது.")
            else:
                st.error("CSV-ல் QNo மற்றும் Answer நெடுவரிசைகள் சரியாக இல்லை.")

        marks_per_q = st.number_input("Marks per Correct Answer", min_value=0.25, value=1.5, step=0.25)
        neg_marks = st.number_input("Negative Marks per Wrong", min_value=0.0, value=0.0, step=0.25)

        st.divider()
        st.subheader("☁️ Google Drive Backup")
        if st.button("⬆️ Sync Now to Google Drive", type="primary", use_container_width=True):
            ok, msg = sync_test_to_gdrive(active_test)
            st.success(msg) if ok else st.error(msg)
        if st.button("⬇️ Restore from Google Drive", use_container_width=True):
            ok, msg = restore_test_from_gdrive(active_test)
            st.success(msg) if ok else st.error(msg)

    # Auto-restore once per test if Drive is configured
    if active_test not in st.session_state.restored_tests and GDRIVE_WEBHOOK_URL and DRIVE_FOLDER_ID:
        restore_test_from_gdrive(active_test)
        st.session_state.restored_tests.add(active_test)

    current_key = st.session_state.answer_keys.get(active_test, {})
    current_history = st.session_state.scan_history.get(active_test, [])

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(f"<div class='metric-card'><div class='metric-label'>ACTIVE EXAMINATION</div><div class='metric-val'>{active_test}</div><div class='metric-sub'>Test Module Ready</div></div>", unsafe_allow_html=True)
    with c2:
        st.markdown(f"<div class='metric-card'><div class='metric-label'>TOTAL SCANNED SHEETS</div><div class='metric-val'>{len(current_history)}</div><div class='metric-sub'>Auto-Restored from Drive</div></div>", unsafe_allow_html=True)
    with c3:
        st.markdown(f"<div class='metric-card'><div class='metric-label'>ANSWER KEY QUESTIONS</div><div class='metric-val'>{len(current_key)}</div><div class='metric-sub'>Upload CSV in Left Sidebar</div></div>", unsafe_allow_html=True)

    st.write("")
    t1, t2, t3 = st.tabs(["📷 OMR Scanner & Evaluation", "📊 Saved Scans & Results", "🖨️ OMR Sheet Generator"])

    # --- SUB-TAB 1: OMR SCANNER ---
    with t1:
        omr_img_file = st.file_uploader("Upload OMR Sheet Image (JPG / PNG)", type=["jpg", "jpeg", "png"])
        col_l, col_r = st.columns([1, 1])
        ai_name, ai_reg = "", ""
        if omr_img_file is not None:
            pil_img = Image.open(omr_img_file)
            with col_l:
                st.image(pil_img, caption="Uploaded OMR Sheet", use_container_width=True)
            if GEMINI_API_KEY and st.button("✨ Auto-Read Name & Reg No (AI)"):
                with st.spinner("AI படித்துக் கொண்டிருக்கிறது..."):
                    ai_name, ai_reg = ai_read_student_info(pil_img)

        with col_r:
            st.subheader("Student & Evaluation Details")
            s_reg = st.text_input("Register Number", value=ai_reg, placeholder="e.g., CBD20270001")
            s_name = st.text_input("Student Name", value=ai_name, placeholder="Candidate Name")
            s_phone = st.text_input("WhatsApp Mobile (10 digits)", placeholder="9876543210")

            total_q_eval = len(current_key) if current_key else 200
            st.caption(f"Total Questions: {total_q_eval} | Marks/Q: {marks_per_q} | Negative: {neg_marks}")

            correct_cnt = st.number_input("Correct Answers", min_value=0, max_value=total_q_eval, value=0)
            wrong_cnt = st.number_input("Wrong Answers", min_value=0, max_value=total_q_eval, value=0)
            unanswered_cnt = max(0, total_q_eval - int(correct_cnt) - int(wrong_cnt))
            total_score = round((correct_cnt * marks_per_q) - (wrong_cnt * neg_marks), 2)

            st.metric("Calculated Score", f"{total_score} / {round(total_q_eval * marks_per_q, 2)}")

            if st.button("💾 Save Result & Auto-Backup to Drive", type="primary", use_container_width=True):
                if not s_reg.strip() or not s_name.strip():
                    st.warning("Register Number மற்றும் Student Name அவசியம்.")
                else:
                    rec = {
                        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "Reg_No": s_reg.strip(),
                        "Name": s_name.strip(),
                        "Phone": s_phone.strip(),
                        "Correct": int(correct_cnt),
                        "Wrong": int(wrong_cnt),
                        "Unanswered": int(unanswered_cnt),
                        "Score": total_score,
                        "Max_Marks": round(total_q_eval * marks_per_q, 2),
                    }
                    st.session_state.scan_history.setdefault(active_test, []).append(rec)
                    ok, msg = sync_test_to_gdrive(active_test)
                    st.success(f"பதிவு சேமிக்கப்பட்டது! ({msg})" if ok else f"உள்ளூரில் சேமிக்கப்பட்டது. ({msg})")
                    st.rerun()

    # --- SUB-TAB 2: SAVED SCANS ---
    with t2:
        if not current_history:
            st.info("இந்தத் தேர்விற்கு இன்னும் OMR பதிவுகள் எதுவும் இல்லை.")
        else:
            res_df = pd.DataFrame(current_history)
            st.dataframe(res_df, use_container_width=True)

            csv_bytes = res_df.to_csv(index=False).encode("utf-8")
            st.download_button(
                "⬇️ Download Results (CSV)",
                data=csv_bytes,
                file_name=f"{safe_test_id(active_test)}_results.csv",
                mime="text/csv",
            )

            st.subheader("📲 WhatsApp Instant Result Share")
            sel_idx = st.selectbox(
                "Select Candidate",
                range(len(current_history)),
                format_func=lambda i: f"{current_history[i]['Reg_No']} - {current_history[i]['Name']} (Score: {current_history[i]['Score']})",
            )
            r_item = current_history[sel_idx]
            wa_msg = (
                f"AssessDesk Result - {active_test}\n"
                f"Reg No: {r_item['Reg_No']}\n"
                f"Name: {r_item['Name']}\n"
                f"Correct: {r_item['Correct']} | Wrong: {r_item['Wrong']}\n"
                f"Total Score: {r_item['Score']} / {r_item['Max_Marks']}"
            )
            phone_clean = "".join(ch for ch in str(r_item.get("Phone", "")) if ch.isdigit())
            wa_prefix = f"91{phone_clean}" if len(phone_clean) == 10 else phone_clean
            wa_url = f"https://wa.me/{wa_prefix}?text={urllib.parse.quote(wa_msg)}"
            st.link_button("📲 Send Result via WhatsApp", wa_url)

    # --- SUB-TAB 3: OMR GENERATOR ---
    with t3:
        st.subheader("🖨️ Custom OMR Answer Sheet Generator")
        g_title = st.text_input("OMR Header Title", value=f"{active_test} - TNPSC Model Exam")
        g_q = st.selectbox("Total Questions", [50, 100, 150, 200, 250], index=3)
        g_opt = st.radio("Options per Question", [4, 5], index=1, horizontal=True)
        omr_html = build_omr_sheet_html(g_title, g_q, g_opt)
        st.download_button(
            "⬇️ Download Printable OMR Sheet (HTML / Print as PDF)",
            data=omr_html.encode("utf-8"),
            file_name=f"{safe_test_id(active_test)}_OMR_{g_q}Q.html",
            mime="text/html",
            type="primary",
        )
        with st.expander("Preview OMR Sheet"):
            st.components.v1.html(omr_html, height=600, scrolling=True)

