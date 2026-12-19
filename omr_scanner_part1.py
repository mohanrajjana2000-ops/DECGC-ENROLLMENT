import streamlit as st
import streamlit.components.v1 as components
import cv2
import numpy as np
import pandas as pd
import json
import os
import math
import base64
import shutil
import hashlib
import urllib.request
from datetime import datetime
from itertools import combinations
from urllib.parse import quote

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

APP_LOGO_FILE = "app_logo.png"

st.set_page_config(
    page_title="AssessDesk",
    page_icon=APP_LOGO_FILE if os.path.exists(APP_LOGO_FILE) else "📋",
    layout="wide",
    initial_sidebar_state="expanded"
)

GLOBAL_LAYOUT_FILE = "omr_part1_layout.json"
TESTS_ROOT = "saved_tests"
os.makedirs(TESTS_ROOT, exist_ok=True)
TESTS_INDEX_FILE = os.path.join(TESTS_ROOT, "tests_index.json")
ENROLLMENT_CACHE_FILE = os.path.join(TESTS_ROOT, "enrollment_cache.json")


def inject_custom_ui_theme():
    st.markdown(
        '<style>'
        '@import url("https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Noto+Sans+Tamil:wght@400;500;600;700&display=swap");'
        'html, body, [class*="css"] { font-family: "Inter", "Noto Sans Tamil", -apple-system, BlinkMacSystemFont, sans-serif; }'
        '.stApp { background-color: #f1f5f9; }'
        '.block-container { padding-top: 1.15rem !important; padding-bottom: 2.5rem !important; max-width: 1320px; }'
        'section[data-testid="stSidebar"] { background: linear-gradient(180deg, #ffffff 0%, #f8fafc 100%); border-right: 1px solid #e2e8f0; }'
        'section[data-testid="stSidebar"] h2 { font-size: 1.02rem !important; font-weight: 700 !important; color: #1e3a8a !important; margin-bottom: 0.4rem !important; }'
        '.hero-banner { background: linear-gradient(135deg, #0b132b 0%, #1e3a8a 55%, #0284c7 100%); border-radius: 18px; padding: 22px 28px; color: #ffffff; box-shadow: 0 12px 28px -6px rgba(30, 58, 138, 0.28); margin-bottom: 16px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 16px; border: 1px solid rgba(255, 255, 255, 0.14); }'
        '.hero-left { display: flex; align-items: center; gap: 18px; }'
        '.hero-logo { width: 72px; height: 72px; border-radius: 16px; object-fit: cover; box-shadow: 0 6px 18px rgba(0, 0, 0, 0.35); border: 2px solid rgba(255, 255, 255, 0.22); flex-shrink: 0; }'
        '.hero-title { font-size: 1.72rem; font-weight: 800; margin: 0; line-height: 1.2; color: #ffffff; }'
        '.hero-sub { font-size: 0.88rem; color: #bae6fd; margin-top: 6px; font-weight: 500; }'
        '.hero-pills { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }'
        '.status-pill { padding: 6px 12px; border-radius: 999px; font-size: 12px; font-weight: 600; display: inline-flex; align-items: center; gap: 6px; background: rgba(15, 23, 42, 0.45); border: 1px solid rgba(255, 255, 255, 0.18); color: #f8fafc; }'
        '.pill-ok { background: rgba(22, 163, 74, 0.28); border-color: rgba(74, 222, 128, 0.55); color: #dcfce7; }'
        '.pill-warn { background: rgba(217, 119, 6, 0.30); border-color: rgba(251, 191, 36, 0.55); color: #fef3c7; }'
        '.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 12px; margin-bottom: 16px; }'
        '.kpi-card { background: #ffffff; border-radius: 14px; padding: 14px 18px; border: 1px solid #e2e8f0; box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04); border-left: 4px solid #2563eb; }'
        '.kpi-card.green { border-left-color: #16a34a; }'
        '.kpi-card.amber { border-left-color: #f59e0b; }'
        '.kpi-card.purple { border-left-color: #7c3aed; }'
        '.kpi-label { font-size: 11.5px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.04em; margin-bottom: 4px; }'
        '.kpi-value { font-size: 1.25rem; font-weight: 800; color: #0f172a; line-height: 1.2; }'
        '.kpi-foot { font-size: 12px; color: #475569; margin-top: 4px; font-weight: 500; }'
        'div[data-testid="stRadio"] > div[role="radiogroup"] { background: #ffffff; padding: 6px; border-radius: 14px; border: 1px solid #e2e8f0; gap: 6px; }'
        'div[data-testid="stRadio"] > div[role="radiogroup"] > label { border-radius: 10px !important; padding: 8px 16px !important; margin: 0 !important; }'
        'div[data-testid="stRadio"] > div[role="radiogroup"] > label > div:first-child { display: none !important; }'
        '</style>',
        unsafe_allow_html=True
    )


def _get_logo_html_tag():
    if os.path.exists(APP_LOGO_FILE):
        try:
            with open(APP_LOGO_FILE, "rb") as f:
                b64 = base64.b64encode(f.read()).decode("utf-8")
            return f'<img src="data:image/png;base64,{b64}" class="hero-logo" alt="AssessDesk Logo"/>'
        except Exception:
            pass
    return ""


def _esc(val):
    return (
        str(val or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_hero_banner(drive_ok, ai_ok, enroll_ok):
    logo_html = _get_logo_html_tag()
    drive_pill = (
        '<span class="status-pill pill-ok">☁️ Drive Auto-Backup & Restore: ON</span>'
        if drive_ok else '<span class="status-pill pill-warn">☁️ Drive Backup: Setup Needed</span>'
    )
    ai_pill = (
        '<span class="status-pill pill-ok">✍️ AI Name Reader: Active</span>'
        if ai_ok else '<span class="status-pill pill-warn">✍️ AI Name Reader: Off</span>'
    )
    enr_pill = (
        '<span class="status-pill pill-ok">📝 Enrollment Auto-Sync: ON</span>'
        if enroll_ok else '<span class="status-pill pill-warn">📝 Enrollment Sync: Offline/CSV</span>'
    )
    banner_html = (
        f'<div class="hero-banner">'
        f'<div class="hero-left">{logo_html}'
        f'<div><h1 class="hero-title">AssessDesk</h1>'
        f'<div class="hero-sub">Student Enrollment &amp; Printable Forms • Custom OMR Generator • Instant Evaluation • WhatsApp Result Desk</div>'
        f'</div></div>'
        f'<div class="hero-pills">{enr_pill}{drive_pill}{ai_pill}</div>'
        f'</div>'
    )
    st.markdown(banner_html, unsafe_allow_html=True)


def render_kpi_grid(cards):
    parts = ['<div class="kpi-grid">']
    for c in cards:
        cls = f'kpi-card {c.get("cls", "")}'.strip()
        parts.append(
            f'<div class="{cls}">'
            f'<div class="kpi-label">{_esc(c["label"])}</div>'
            f'<div class="kpi-value">{_esc(c["value"])}</div>'
            f'<div class="kpi-foot">{_esc(c["foot"])}</div>'
            f'</div>'
        )
    parts.append('</div>')
    st.markdown("".join(parts), unsafe_allow_html=True)


# ==========================================================
# Secrets Helpers
# ==========================================================
def get_enrollment_webhook_config():
    try:
        url = str(st.secrets.get("ENROLLMENT_WEBHOOK_URL", "")).strip()
        token = str(st.secrets.get("ENROLLMENT_WEBHOOK_TOKEN", "")).strip()
        return url, token
    except Exception:
        return "", ""


def get_gdrive_webhook_config():
    try:
        webhook_url = str(st.secrets.get("GDRIVE_WEBHOOK_URL", "")).strip()
        folder_id = str(st.secrets.get("DRIVE_FOLDER_ID", "")).strip()
        if not webhook_url:
            return "", "", "Secrets-ல் GDRIVE_WEBHOOK_URL காணப்படவில்லை."
        if not folder_id:
            return "", "", "Secrets-ல் DRIVE_FOLDER_ID காணப்படவில்லை."
        return webhook_url, folder_id, ""
    except Exception as e:
        return "", "", f"{type(e).__name__}: {e}"


def get_gemini_api_key():
    try:
        return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        return ""


# ==========================================================
# Enrollment Webhook, Auto-Recovery & Printable Form (CBD20270001)
# ==========================================================
def _pick_field(row, candidates_keys):
    lower_map = {str(k).strip().lower(): v for k, v in row.items()}
    for ck in candidates_keys:
        ck_l = ck.lower()
        for hk, hv in lower_map.items():
            if ck_l in hk and str(hv).strip():
                return str(hv).strip()
    return ""


def normalize_enrollment_records(raw_rows, reg_prefix="CBD2027", start_num=1):
    normalized = []
    cur_num = max(1, int(start_num))

    for row in raw_rows:
        existing_reg = _pick_field(row, ["study_circle_reg_no", "study circle reg", "registration number", "reg no"]).upper()
        if existing_reg.startswith(reg_prefix.upper()):
            reg_no = existing_reg
            tail = existing_reg[len(reg_prefix):]
            if tail.isdigit():
                cur_num = max(cur_num, int(tail) + 1)
        else:
            reg_no = f"{reg_prefix.upper()}{cur_num:04d}"
            cur_num += 1

        normalized.append({
            "reg_no": reg_no,
            "study_circle_reg_no": _pick_field(row, ["study circle registration number"]) or reg_no,
            "timestamp": _pick_field(row, ["timestamp"]),
            "email": _pick_field(row, ["email address", "email id", "email"]),
            "course_name": _pick_field(row, ["course name", "course"]),
            "full_name": _pick_field(row, ["full name", "candidate name", "name"]),
            "gender": _pick_field(row, ["gender"]),
            "dob": _pick_field(row, ["date of birth", "dob"]),
            "age": _pick_field(row, ["age"]),
            "mobile": _pick_field(row, ["mobile number", "mobile", "phone"]),
            "community": _pick_field(row, ["community", "caste"]),
            "address": _pick_field(row, ["address"]),
            "district": _pick_field(row, ["district"]),
            "pincode": _pick_field(row, ["pin code", "pincode", "pin"]),
            "diff_abled": _pick_field(row, ["differently abled", "disability"]),
            "parent_info": _pick_field(row, ["parent", "guardian"]),
            "sslc_yr": _pick_field(row, ["sslc year", "10th year"]),
            "sslc_med": _pick_field(row, ["sslc medium", "10th medium"]),
            "hsc_yr": _pick_field(row, ["hsc year", "12th year"]),
            "hsc_med": _pick_field(row, ["hsc medium", "12th medium"]),
            "ug_qual": _pick_field(row, ["graduate qualification", "ug qualification", "degree"]) or "Graduate",
            "ug_yr": _pick_field(row, ["graduate year", "ug year"]),
            "ug_med": _pick_field(row, ["graduate medium", "ug medium"]),
            "pg_qual": _pick_field(row, ["post graduate qualification", "pg qualification"]) or "Post Graduate",
            "pg_yr": _pick_field(row, ["post graduate year", "pg year"]),
            "pg_med": _pick_field(row, ["post graduate medium", "pg medium"]),
            "prof_qual": _pick_field(row, ["professional qualification", "professional"]) or "Professional",
            "prof_yr": _pick_field(row, ["professional year"]),
            "prof_med": _pick_field(row, ["professional medium"]),
            "exam_reg_no": _pick_field(row, ["prelims", "tier 1", "mains", "registration number"]),
            "medium": _pick_field(row, ["14) medium", "medium of instruction", "medium"]),
            "mode_training": _pick_field(row, ["mode of training", "mode"]),
            "photo_url": _pick_field(row, ["photo_direct_url", "passport size photo", "photo"]),
            "sig_url": _pick_field(row, ["signature_direct_url", "signature"]),
        })

    return normalized


def save_enrollment_cache(records):
    try:
        with open(ENROLLMENT_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(records, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def load_enrollment_cache():
    if os.path.exists(ENROLLMENT_CACHE_FILE):
        try:
            with open(ENROLLMENT_CACHE_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list) and data:
                    return data
        except Exception:
            pass
    return []


def fetch_enrollment_from_webhook(reg_prefix="CBD2027", start_num=1):
    url, token = get_enrollment_webhook_config()
    if not url:
        return False, "Secrets-ல் ENROLLMENT_WEBHOOK_URL அமைக்கப்படவில்லை.", []
    sep = "&" if "?" in url else "?"
    full_url = f"{url}{sep}token={quote(token)}" if token else url
    try:
        req = urllib.request.Request(full_url, method="GET")
        with urllib.request.urlopen(req, timeout=25) as resp:
            raw_txt = resp.read().decode("utf-8", errors="replace")
        parsed = json.loads(raw_txt)
        if isinstance(parsed, dict) and parsed.get("ok") is False:
            return False, str(parsed.get("error") or "Webhook error"), []
        raw_rows = parsed.get("records", []) if isinstance(parsed, dict) else []
        norm_list = normalize_enrollment_records(raw_rows, reg_prefix=reg_prefix, start_num=start_num)
        save_enrollment_cache(norm_list)
        return True, f"{len(norm_list)} பதிவுகள் பெறப்பட்டன.", norm_list
    except Exception as e:
        return False, f"{type(e).__name__}: {e}", []


def auto_recover_enrollment_records(reg_prefix="CBD2027", start_num=1):
    cached = load_enrollment_cache()
    if cached:
        return cached, "local"
    url, _ = get_enrollment_webhook_config()
    if url:
        ok, _, fetched = fetch_enrollment_from_webhook(reg_prefix=reg_prefix, start_num=start_num)
        if ok and fetched:
            return fetched, "webhook"
    return [], "none"


def render_printable_enrollment_html(student_list, centre_heading="DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE"):
    pages = []
    for st_rec in student_list:
        comm_upper = st_rec.get("community", "").upper()
        comm_boxes = " ".join(
            f'<span class="chk-item">{"☑" if comm_upper == c_opt else "☐"} {c_opt}</span>'
            for c_opt in ["OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]
        )
        photo_html = (
            f'<img src="{_esc(st_rec["photo_url"])}" alt="Photo" class="photo-img"/>'
            if st_rec.get("photo_url")
            else '<div class="photo-placeholder">Passport Photo<br/>(Not Uploaded)</div>'
        )
        sig_html = (
            f'<img src="{_esc(st_rec["sig_url"])}" alt="Signature" class="sig-img"/>'
            if st_rec.get("sig_url")
            else '<div class="sig-placeholder">Candidate Signature</div>'
        )
        pages.append(
            f'<div class="a4-page">'
            f'<div class="top-header">'
            f'<div><div class="tn-title">தமிழ்நாடு அரசு</div><div class="tn-sub">DEPARTMENT OF EMPLOYMENT AND TRAINING</div></div>'
            f'<div class="top-center"><div class="centre-name">{_esc(centre_heading)}</div><div class="form-title">STUDENT REGISTRATION FORM</div></div>'
            f'<div class="top-right"><div class="reg-badge">Reg No: <b>{_esc(st_rec["reg_no"])}</b></div><div class="ts-note">{_esc(st_rec.get("timestamp", ""))}</div></div>'
            f'</div>'
            f'<div class="course-row"><b>Course Name:</b> {_esc(st_rec.get("course_name", ""))}</div>'
            f'<div class="bio-photo-grid">'
            f'<div class="bio-col"><table class="info-table">'
            f'<tr><td class="lbl">1) Full Name:</td><td><b>{_esc(st_rec.get("full_name", ""))}</b></td></tr>'
            f'<tr><td class="lbl">2) Gender:</td><td>{_esc(st_rec.get("gender", ""))}</td></tr>'
            f'<tr><td class="lbl">3) Date of Birth:</td><td>{_esc(st_rec.get("dob", ""))} | <b>Age:</b> {_esc(st_rec.get("age", ""))}</td></tr>'
            f'<tr><td class="lbl">4) Mobile Number:</td><td>{_esc(st_rec.get("mobile", ""))}</td></tr>'
            f'<tr><td class="lbl">5) Community:</td><td>{comm_boxes}</td></tr>'
            f'<tr><td class="lbl">6) Email Id:</td><td>{_esc(st_rec.get("email", ""))}</td></tr>'
            f'<tr><td class="lbl">7) Address:</td><td>{_esc(st_rec.get("address", ""))}</td></tr>'
            f'<tr><td class="lbl">8) District:</td><td>{_esc(st_rec.get("district", ""))}</td></tr>'
            f'<tr><td class="lbl">9) Aadhar Number:</td><td>[Aadhaar Redacted] &nbsp; <b>Pin:</b> {_esc(st_rec.get("pincode", ""))}</td></tr>'
            f'<tr><td class="lbl">10) Differently Abled:</td><td>{_esc(st_rec.get("diff_abled", "No"))}</td></tr>'
            f'<tr><td class="lbl">11) Parent / Guardian:</td><td>{_esc(st_rec.get("parent_info", ""))}</td></tr>'
            f'</table></div>'
            f'<div class="photo-col"><div class="photo-box">{photo_html}</div><div class="photo-cap">Recent Passport Photograph</div></div>'
            f'</div>'
            f'<div class="sec-heading">12) Educational Details:</div>'
            f'<table class="edu-table"><thead><tr><th>S.No</th><th>Qualification</th><th>Year of Passing</th><th>Medium</th></tr></thead><tbody>'
            f'<tr><td>1</td><td>SSLC</td><td>{_esc(st_rec.get("sslc_yr", ""))}</td><td>{_esc(st_rec.get("sslc_med", ""))}</td></tr>'
            f'<tr><td>2</td><td>HSC</td><td>{_esc(st_rec.get("hsc_yr", ""))}</td><td>{_esc(st_rec.get("hsc_med", ""))}</td></tr>'
            f'<tr><td>3</td><td>Graduate ({_esc(st_rec.get("ug_qual", ""))})</td><td>{_esc(st_rec.get("ug_yr", ""))}</td><td>{_esc(st_rec.get("ug_med", ""))}</td></tr>'
            f'<tr><td>4</td><td>Post Graduate ({_esc(st_rec.get("pg_qual", ""))})</td><td>{_esc(st_rec.get("pg_yr", ""))}</td><td>{_esc(st_rec.get("pg_med", ""))}</td></tr>'
            f'<tr><td>5</td><td>Professional ({_esc(st_rec.get("prof_qual", ""))})</td><td>{_esc(st_rec.get("prof_yr", ""))}</td><td>{_esc(st_rec.get("prof_med", ""))}</td></tr>'
            f'</tbody></table>'
            f'<table class="extra-table">'
            f'<tr><td class="lbl">13) Prelims / Tier / Mains Reg No:</td><td>{_esc(st_rec.get("exam_reg_no", ""))}</td></tr>'
            f'<tr><td class="lbl">14) Medium:</td><td>{_esc(st_rec.get("medium", ""))}</td></tr>'
            f'<tr><td class="lbl">15) Mode of Training:</td><td>{_esc(st_rec.get("mode_training", ""))}</td></tr>'
            f'</table>'
            f'<div class="footer-grid">'
            f'<div class="footer-box"><div class="f-title">OFFICE USE</div><div class="f-line">Study Circle Reg No: <b>{_esc(st_rec["reg_no"])}</b></div><div class="f-sign-space"></div><div class="f-cap">Signature of D.E.O / A.D / D.D</div></div>'
            f'<div class="footer-box"><div class="f-title">CANDIDATE DECLARATION</div><div class="f-sig-wrap">{sig_html}</div><div class="f-cap">Signature of the Candidate</div></div>'
            f'</div></div>'
        )
    return (
        '<!DOCTYPE html><html lang="ta"><head><meta charset="UTF-8"><title>Student Registration Forms</title>'
        '<style>@page{size:A4 portrait;margin:8mm;}*{box-sizing:border-box;}body{margin:0;font-family:"Inter","Noto Sans Tamil",Arial,sans-serif;color:#0f172a;font-size:11px;}'
        '.a4-page{width:100%;min-height:276mm;border:1.5px solid #1e293b;padding:10px 12px;page-break-after:always;}'
        '.a4-page:last-child{page-break-after:auto;}.top-header{display:flex;justify-content:space-between;align-items:center;border-bottom:1.5px solid #1e293b;padding-bottom:6px;margin-bottom:8px;}'
        '.tn-title{font-weight:800;font-size:12px;color:#1e3a8a;}.tn-sub{font-size:9px;color:#334155;}.top-center{text-align:center;}.centre-name{font-size:11px;font-weight:800;}'
        '.form-title{font-size:12.5px;font-weight:800;color:#1d4ed8;}.top-right{text-align:right;}.reg-badge{background:#eff6ff;border:1px solid #93c5fd;padding:3px 7px;border-radius:5px;}'
        '.course-row{background:#f8fafc;border:1px solid #cbd5e1;padding:5px 8px;margin-bottom:8px;}.bio-photo-grid{display:flex;gap:10px;margin-bottom:8px;}.bio-col{flex:1;}'
        '.photo-col{width:125px;display:flex;flex-direction:column;align-items:center;}.photo-box{width:115px;height:140px;border:1.2px solid #475569;display:flex;align-items:center;justify-content:center;overflow:hidden;}'
        '.photo-img{width:100%;height:100%;object-fit:cover;}.info-table,.edu-table,.extra-table{width:100%;border-collapse:collapse;margin-bottom:8px;}'
        '.info-table td,.extra-table td{border:1px solid #94a3b8;padding:4px 6px;}.info-table td.lbl,.extra-table td.lbl{width:34%;font-weight:600;background:#f8fafc;}'
        '.edu-table th,.edu-table td{border:1px solid #64748b;padding:4px 6px;text-align:center;}.edu-table th{background:#e2e8f0;}'
        '.footer-grid{display:flex;gap:12px;margin-top:8px;}.footer-box{flex:1;border:1px solid #64748b;padding:7px 9px;border-radius:4px;min-height:92px;display:flex;flex-direction:column;justify-content:space-between;}'
        '.f-sig-wrap{height:48px;display:flex;align-items:center;justify-content:center;}.sig-img{max-height:44px;max-width:150px;object-fit:contain;}.f-cap{font-size:10px;font-weight:600;text-align:center;border-top:1px solid #cbd5e1;padding-top:3px;}'
        '</style></head><body>' + "".join(pages) + '</body></html>'
    )


# ==========================================================
# Drive Backup / Restore & Test Helpers
# ==========================================================
def post_payload_to_gdrive_webhook(payload_dict, timeout=25):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"
    body = dict(payload_dict)
    body["folder_id"] = folder_id
    raw_json = json.dumps(body, ensure_ascii=False).encode("utf-8")
    try:
        req = urllib.request.Request(webhook_url, data=raw_json, headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_text = resp.read().decode("utf-8", errors="replace").strip()
        if not resp_text:
            return True, "Synced"
        parsed = json.loads(resp_text)
        if isinstance(parsed, dict) and parsed.get("ok") is False:
            return False, str(parsed.get("error") or "Apps Script returned ok=false")
        return True, "Synced"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def restore_history_from_gdrive(test_id, history_file):
    webhook_url, folder_id, _ = get_gdrive_webhook_config()
    if not webhook_url or not folder_id or not test_id:
        return []
    target_filename = f"backup_{test_id}_history.json"
    sep = "&" if "?" in webhook_url else "?"
    get_url = f"{webhook_url}{sep}action=restore&folder_id={quote(folder_id)}&filename={quote(target_filename)}"
    try:
        req = urllib.request.Request(get_url, method="GET")
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw_txt = resp.read().decode("utf-8", errors="replace").strip()
        if not raw_txt:
            return []
        parsed = json.loads(raw_txt)
        records = parsed.get("records") if isinstance(parsed, dict) else (parsed if isinstance(parsed, list) else [])
        if isinstance(records, list) and records:
            os.makedirs(os.path.dirname(history_file), exist_ok=True)
            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(records, f, indent=2, ensure_ascii=False)
            return records
    except Exception:
        pass
    return []


def sync_test_to_gdrive(test_id, test_name, exam_date, records):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"
    index_str = open(TESTS_INDEX_FILE, "r", encoding="utf-8").read() if os.path.exists(TESTS_INDEX_FILE) else ""
    payload = {
        "index_json": index_str,
        "history_filename": f"backup_{test_id}_history.json",
        "history_json": json.dumps(records, indent=2, ensure_ascii=False),
    }
    return post_payload_to_gdrive_webhook(payload)


def load_tests_index():
    if os.path.exists(TESTS_INDEX_FILE):
        try:
            tests = json.load(open(TESTS_INDEX_FILE, "r", encoding="utf-8"))
            if tests:
                return tests
        except Exception:
            pass
    default_test = [{"id": "exam_test_1", "name": "Mock Test 1", "exam_date": ""}]
    with open(TESTS_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(default_test, f, indent=2, ensure_ascii=False)
    os.makedirs(os.path.join(TESTS_ROOT, "exam_test_1"), exist_ok=True)
    return default_test


def load_history(history_file, test_id="", auto_restore=True):
    if os.path.exists(history_file):
        try:
            data = json.load(open(history_file, "r", encoding="utf-8"))
            if isinstance(data, list) and data:
                return data
        except Exception:
            pass
    if auto_restore and test_id:
        return restore_history_from_gdrive(test_id, history_file)
    return []


# ==========================================================
# Main UI Flow
# ==========================================================
inject_custom_ui_theme()

enr_url, _ = get_enrollment_webhook_config()
wh_url, wh_fid, _ = get_gdrive_webhook_config()
render_hero_banner(bool(wh_url and wh_fid), bool(get_gemini_api_key()), bool(enr_url))

HOME_TABS = ["enrollment", "test"]
if "home_tab" not in st.session_state or st.session_state.home_tab not in HOME_TABS:
    st.session_state.home_tab = "enrollment"

picked_home = st.radio(
    "Home Module",
    options=HOME_TABS,
    index=HOME_TABS.index(st.session_state.home_tab),
    format_func=lambda k: "📝 Enrollment (Student Registration & Printable Forms)" if k == "enrollment" else "🧪 Test (AssessDesk OMR & Evaluation)",
    horizontal=True,
    label_visibility="collapsed",
    key="home_tab_radio"
)
st.session_state.home_tab = picked_home

if st.session_state.home_tab == "enrollment":
    with st.sidebar:
        st.header("Enrollment Settings")
        reg_prefix = st.text_input("Registration Prefix", value="CBD2027", key="enr_prefix_inp")
        reg_start_num = int(st.number_input("Start Number", min_value=1, max_value=999999, value=1, step=1, key="enr_start_inp"))
        form_heading = st.text_input("Printable Form Heading", value="DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE", key="enr_heading_inp")
        if st.button("🔄 Sync Now from Google Form", type="primary", use_container_width=True):
            ok_e, msg_e, recs_e = fetch_enrollment_from_webhook(reg_prefix=reg_prefix, start_num=reg_start_num)
            if ok_e:
                st.session_state.enrollment_records = recs_e
                st.success(msg_e)
                st.rerun()
            else:
                st.error(msg_e)
        enr_csv_up = st.file_uploader("Upload Google Sheet CSV (Backup)", type=["csv"], key="enr_csv_up")
        if enr_csv_up is not None:
            df_e = pd.read_csv(enr_csv_up, dtype=str).fillna("")
            norm_from_csv = normalize_enrollment_records(df_e.to_dict(orient="records"), reg_prefix=reg_prefix, start_num=reg_start_num)
            st.session_state.enrollment_records = norm_from_csv
            save_enrollment_cache(norm_from_csv)
            st.success(f"{len(norm_from_csv)} பதிவுகள் ஏற்றப்பட்டன.")

    if "enrollment_records" not in st.session_state or not st.session_state.enrollment_records:
        recovered_enr, _ = auto_recover_enrollment_records(reg_prefix=reg_prefix, start_num=reg_start_num)
        st.session_state.enrollment_records = recovered_enr

    enr_records = st.session_state.enrollment_records
    next_cbd = f"{reg_prefix.upper()}{(len(enr_records) + reg_start_num):04d}"
    render_kpi_grid([
        {"label": "Total Enrolled Students", "value": str(len(enr_records)), "foot": "Auto-Synced from Google Form", "cls": ""},
        {"label": "Next Study Circle Reg No", "value": next_cbd, "foot": f"Continuous Sequence ({reg_prefix}0001+)", "cls": "green"},
        {"label": "Print Format", "value": "A4 Form", "foot": "Photo + Signature + 15 Fields", "cls": "purple"},
    ])

    if not enr_records:
        st.info("இடதுபுறத்தில் உள்ள **Sync Now from Google Form** பட்டனை அழுத்தவும் அல்லது CSV கோப்பை Upload செய்யவும்.")
    else:
        st.dataframe(
            pd.DataFrame([
                {"Reg No": r["reg_no"], "Full Name": r["full_name"], "Mobile": r["mobile"], "Community": r["community"], "Medium": r["medium"]}
                for r in enr_records
            ]),
            use_container_width=True
        )
        chosen_idx = st.selectbox(
            "Printable Form-க்கு மாணவரைத் தேர்ந்தெடுக்கவும்",
            options=list(range(len(enr_records))),
            format_func=lambda i: f"{enr_records[i]['reg_no']} — {enr_records[i]['full_name'] or 'Unnamed'}"
        )
        html_out = render_printable_enrollment_html([enr_records[chosen_idx]], centre_heading=form_heading)
        st.download_button("📥 Download Printable A4 Form (HTML)", html_out.encode("utf-8"), f"{enr_records[chosen_idx]['reg_no']}_form.html", "text/html", type="primary", use_container_width=True)
        components.html(html_out, height=720, scrolling=True)
else:
    tests_list = load_tests_index()
    active_test = tests_list[0]
    test_dir = os.path.join(TESTS_ROOT, active_test["id"])
    os.makedirs(test_dir, exist_ok=True)
    history_file = os.path.join(test_dir, "history.json")
    records = load_history(history_file, test_id=active_test["id"], auto_restore=True)

    render_kpi_grid([
        {"label": "Active Examination", "value": active_test["name"], "foot": "Test Module Ready", "cls": ""},
        {"label": "Total Scanned Sheets", "value": str(len(records)), "foot": "Auto-Restored from Drive", "cls": "green"},
    ])
    st.info("Test Module தயார். Answer Key CSV மற்றும் OMR Scanner / Generator வசதிகள் இந்த டேபில் இயங்கும்.")
    if records:
        st.dataframe(pd.DataFrame(records), use_container_width=True)
