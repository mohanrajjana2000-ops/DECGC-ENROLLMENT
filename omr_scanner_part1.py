import streamlit as st
import streamlit.components.v1 as components
import cv2
import numpy as np
import pandas as pd
import json
import os
import io
import math
import base64
import shutil
import hashlib
import urllib.request
from datetime import datetime
from itertools import combinations
from urllib.parse import quote, urlencode

try:
    import pymupdf as fitz
except ImportError:
    try:
        import fitz
    except ImportError:
        fitz = None

st.set_page_config(
    page_title="AssessDesk — Enrollment & TNPSC Barcode OMR Suite",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="expanded"
)

GLOBAL_LAYOUT_FILE = "omr_part1_layout.json"
TESTS_ROOT = "saved_tests"
os.makedirs(TESTS_ROOT, exist_ok=True)
TESTS_INDEX_FILE = os.path.join(TESTS_ROOT, "tests_index.json")

# ==========================================================
# AssessDesk Hero Styling
# ==========================================================
st.markdown("""
<style>
.ad-hero {
    background: linear-gradient(135deg, #0b1933 0%, #142b55 100%);
    padding: 20px 24px;
    border-radius: 14px;
    color: #ffffff;
    margin-bottom: 14px;
}
.ad-title { font-size: 30px; font-weight: 800; margin: 0; letter-spacing: 0.3px; }
.ad-sub { font-size: 13.5px; color: #cbd5e1; margin: 4px 0 12px 0; }
.ad-pills { display: flex; flex-wrap: wrap; gap: 8px; }
.ad-pill {
    display: inline-block; padding: 4px 12px; border-radius: 999px;
    font-size: 12px; font-weight: 600; background: rgba(255,255,255,0.12);
    border: 1px solid rgba(255,255,255,0.22); color: #f8fafc;
}
.ad-pill-on {
    background: rgba(16, 185, 129, 0.22);
    border-color: rgba(16, 185, 129, 0.55);
    color: #a7f3d0;
}
.ad-card {
    background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px;
    padding: 14px 16px; box-shadow: 0 1px 3px rgba(0,0,0,0.04);
}
.ad-card-lbl { font-size: 11px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.6px; }
.ad-card-val { font-size: 24px; font-weight: 800; color: #0f172a; margin-top: 4px; }
.ad-card-sub { font-size: 12px; color: #64748b; margin-top: 2px; }
</style>
""", unsafe_allow_html=True)

# ==========================================================
# Enrollment Webhook Config & Sync Helpers
# ==========================================================
def get_enrollment_webhook_config():
    try:
        url = str(st.secrets.get("ENROLLMENT_WEBHOOK_URL", "")).strip()
        token = str(st.secrets.get("ENROLLMENT_WEBHOOK_TOKEN", "AD_SEC_2027")).strip()
        return url, token
    except Exception:
        return "", "AD_SEC_2027"


def fetch_enrollment_records_from_webhook(timeout=25):
    url, token = get_enrollment_webhook_config()
    if not url:
        return None, "Secrets-ல் ENROLLMENT_WEBHOOK_URL அமைக்கப்படவில்லை."

    full_url = url
    if token:
        sep = "&" if "?" in url else "?"
        full_url = f"{url}{sep}{urlencode({'token': token})}"

    try:
        req = urllib.request.Request(full_url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw_text = resp.read().decode("utf-8", errors="replace").strip()

        data = json.loads(raw_text)
        if isinstance(data, dict):
            if data.get("ok") is False:
                return None, str(data.get("error") or "Unauthorized / Webhook error")
            records = data.get("records")
            if isinstance(records, list):
                return pd.DataFrame(records), f"{len(records)} மாணவர் பதிவுகள் Google Form-லிருந்து Sync செய்யப்பட்டன."
        elif isinstance(data, list):
            return pd.DataFrame(data), f"{len(data)} மாணவர் பதிவுகள் Sync செய்யப்பட்டன."

        return None, f"எதிர்பாராத Webhook பதில்: {raw_text[:180]}"
    except Exception as e:
        return None, f"Enrollment Sync பிழை: {type(e).__name__}: {e}"


import re

def _extract_gdrive_file_id(url_str):
    s = str(url_str or "").strip()
    if not s:
        return ""
    for pat in (
        r"[?&]id=([a-zA-Z0-9_-]{15,})",
        r"/file/d/([a-zA-Z0-9_-]{15,})",
        r"/d/([a-zA-Z0-9_-]{15,})",
    ):
        m = re.search(pat, s)
        if m:
            return m.group(1)
    return ""


def _resolve_photo_src(raw_val):
    s = str(raw_val or "").strip()
    if not s:
        return ""
    if s.startswith("data:image/"):
        return s
    fid = _extract_gdrive_file_id(s)
    if fid:
        return f"https://drive.google.com/thumbnail?id={fid}&sz=w400"
    if s.startswith("http://") or s.startswith("https://"):
        return s
    return ""


def _pick_field(row_dict, keywords, exclude=()):
    for k, v in row_dict.items():
        kl = str(k).strip().lower()
        if any(ex in kl for ex in exclude):
            continue
        if any(kw in kl for kw in keywords):
            val = str(v or "").strip()
            if val and val.lower() != "nan":
                return val
    return ""


def _calc_age_from_dob(dob_str):
    s = str(dob_str or "").strip()
    if not s:
        return ""
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%m/%d/%Y", "%d.%m.%Y"):
        try:
            dt = datetime.strptime(s[:10], fmt)
            today = datetime.now()
            age = today.year - dt.year - ((today.month, today.day) < (dt.month, dt.day))
            if 10 <= age <= 90:
                return str(age)
        except Exception:
            continue
    return ""


def _esc(val):
    return str(val or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_printable_enrollment_form_html(heading, reg_no, row_dict):
    course_name = _pick_field(row_dict, ["course", "exam", "coaching", "batch"])
    full_name = _pick_field(row_dict, ["full name", "candidate name", "student name", "name"], exclude=["father", "mother", "parent", "guardian", "course", "centre"])
    gender = _pick_field(row_dict, ["gender", "sex"])
    dob = _pick_field(row_dict, ["date of birth", "dob", "birth"])
    age = _pick_field(row_dict, ["age"]) or _calc_age_from_dob(dob)
    mobile = _pick_field(row_dict, ["mobile", "phone", "whatsapp", "contact"], exclude=["parent", "guardian", "father", "mother"])
    community = _pick_field(row_dict, ["community", "caste", "category"]).upper()
    email = _pick_field(row_dict, ["email", "e-mail", "mail"])
    address = _pick_field(row_dict, ["address", "residential"])
    district = _pick_field(row_dict, ["district"])
    pincode = _pick_field(row_dict, ["pin", "pincode", "postal"])
    aadhar = _pick_field(row_dict, ["aadhar", "aadhaar", "uid"])
    diff_abled = _pick_field(row_dict, ["differently abled", "disability", "pwd", "handicapped"])
    diff_type = _pick_field(row_dict, ["if yes", "disability type", "ortho"])
    parent_info = _pick_field(row_dict, ["parent", "guardian", "father", "mother"])
    prelims_reg = _pick_field(row_dict, ["prelims", "tier", "mains", "tnpsc reg", "exam reg"])
    medium = _pick_field(row_dict, ["medium of study", "exam medium", "medium"], exclude=["sslc", "hsc", "ug", "pg", "grad", "prof"])
    training_mode = _pick_field(row_dict, ["mode of training", "training mode", "mode"])

    # Photo & Signature (supports Base64 from Apps Script or Google Drive link)
    photo_raw = row_dict.get("_photo_b64") or _pick_field(row_dict, ["photo", "passport", "picture", "image"], exclude=["sign"])
    sign_raw = row_dict.get("_sign_b64") or _pick_field(row_dict, ["signature", "sign"])
    photo_src = _resolve_photo_src(photo_raw)
    sign_src = _resolve_photo_src(sign_raw)

    # Educational details
    sslc_yr = _pick_field(row_dict, ["sslc year", "10th year", "sslc passing"])
    sslc_med = _pick_field(row_dict, ["sslc medium", "10th medium"])
    hsc_yr = _pick_field(row_dict, ["hsc year", "12th year", "hsc passing"])
    hsc_med = _pick_field(row_dict, ["hsc medium", "12th medium"])
    ug_yr = _pick_field(row_dict, ["graduate year", "ug year", "degree year"])
    ug_med = _pick_field(row_dict, ["graduate medium", "ug medium", "degree medium"])
    pg_yr = _pick_field(row_dict, ["post graduate year", "pg year"])
    pg_med = _pick_field(row_dict, ["post graduate medium", "pg medium"])
    prof_yr = _pick_field(row_dict, ["professional year", "be year", "b.e year"])
    prof_med = _pick_field(row_dict, ["professional medium", "be medium", "b.e medium"])

    # Checkboxes for Community
    comm_html_parts = []
    for c_opt in ["OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]:
        box = "&#9745;" if community == c_opt else "&#9744;"
        comm_html_parts.append(f"<span style='margin-right:10px;'>{box} {c_opt}</span>")
    comm_html = "".join(comm_html_parts)

    # Gender highlight
    g_low = gender.lower()
    g_parts = []
    for g_lbl in ["Male", "Female", "Transgender"]:
        if g_low and (g_low == g_lbl.lower() or g_low.startswith(g_lbl.lower()[0])):
            g_parts.append(f"<b style='border:1px solid #000;padding:1px 5px;border-radius:3px;'>{g_lbl}</b>")
        else:
            g_parts.append(g_lbl)
    gender_html = " / ".join(g_parts)

    # Photo Box HTML
    if photo_src:
        photo_html = f'<img src="{photo_src}" alt="Photo" style="width:100%;height:100%;object-fit:cover;display:block;" referrerpolicy="no-referrer"/>'
    else:
        photo_html = '<div style="font-size:11px;color:#334155;text-align:center;padding:8px;">Paste a recent<br>photograph</div>'

    # Signature HTML
    if sign_src:
        sign_html = f'<img src="{sign_src}" alt="Signature" style="max-height:38px;max-width:150px;object-fit:contain;display:block;margin:0 auto 2px auto;" referrerpolicy="no-referrer"/>'
    else:
        sign_html = '<div style="height:34px;"></div>'

    safe_heading = _esc(heading or "DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, COIMBATORE")

    return f"""<!DOCTYPE html>
<html lang="ta">
<head>
<meta charset="UTF-8">
<title>Student Registration Form - {_esc(reg_no)}</title>
<style>
  @page {{ size: A4 portrait; margin: 10mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: "Nirmala UI", Arial, sans-serif; color: #000; margin: 0; padding: 10px; background: #fff; font-size: 12.5px; line-height: 1.45; }}
  .page {{ max-width: 780px; margin: auto; border: 1.8px solid #000; padding: 18px 22px; background: #fff; }}
  .hdr {{ display: flex; align-items: center; justify-content: center; gap: 14px; border-bottom: 1.5px solid #000; padding-bottom: 8px; margin-bottom: 10px; }}
  .emblem {{ width: 58px; height: 58px; border: 1.5px solid #000; border-radius: 50%; display: flex; flex-direction: column; align-items: center; justify-content: center; font-size: 7.5px; font-weight: 700; text-align: center; flex-shrink: 0; }}
  .hdr-txt {{ text-align: center; }}
  .hdr-txt .t1 {{ font-size: 14px; font-weight: 800; letter-spacing: 0.3px; }}
  .hdr-txt .t2 {{ font-size: 13px; font-weight: 800; margin-top: 2px; }}
  .top-grid {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 14px; }}
  .top-left {{ flex: 1; }}
  .photo-box {{ width: 112px; height: 136px; border: 1.4px solid #000; display: flex; align-items: center; justify-content: center; overflow: hidden; flex-shrink: 0; background: #fafafa; }}
  .row {{ margin-bottom: 6px; }}
  .lbl {{ font-weight: 700; }}
  .val {{ border-bottom: 1px dotted #333; padding: 0 6px; display: inline-block; min-width: 140px; }}
  table.edu {{ width: 100%; border-collapse: collapse; margin: 6px 0 10px 0; font-size: 12px; }}
  table.edu th, table.edu td {{ border: 1px solid #000; padding: 5px 7px; text-align: left; }}
  table.edu th {{ background: #f1f5f9; font-weight: 700; text-align: center; }}
  .office-box {{ border-top: 1.5px solid #000; margin-top: 12px; padding-top: 8px; }}
  .sign-row {{ display: flex; justify-content: space-between; align-items: flex-end; margin-top: 22px; }}
  .sign-col {{ text-align: center; min-width: 190px; }}
</style>
</head>
<body>
  <div class="page">
    <div class="hdr">
      <div class="emblem">தமிழ்நாடு<br>அரசு<br><span style="font-size:6.5px;">வாய்மையே வெல்லும்</span></div>
      <div class="hdr-txt">
        <div class="t1">DEPARTMENT OF EMPLOYMENT AND TRAINING</div>
        <div class="t2">{safe_heading}</div>
      </div>
    </div>

    <div class="row" style="text-align:center;margin-bottom:10px;">
      <span class="lbl">Course Name:</span> <span class="val" style="min-width:260px;">{_esc(course_name)}</span>
    </div>

    <div class="top-grid">
      <div class="top-left">
        <div class="row"><span class="lbl">1) Full Name:</span> <span class="val" style="min-width:300px;">{_esc(full_name)}</span></div>
        <div class="row"><span class="lbl">2) Gender:</span> {gender_html}</div>
        <div class="row">
          <span class="lbl">3) Date of Birth:</span> <span class="val" style="min-width:130px;">{_esc(dob)}</span>
          &nbsp;&nbsp;<span class="lbl">Age:</span> <span class="val" style="min-width:60px;">{_esc(age)}</span>
        </div>
        <div class="row"><span class="lbl">4) Mobile Number:</span> <span class="val" style="min-width:220px;">{_esc(mobile)}</span></div>
        <div class="row"><span class="lbl">5) Community:</span> {comm_html}</div>
        <div class="row"><span class="lbl">6) Email Id:</span> <span class="val" style="min-width:280px;">{_esc(email)}</span></div>
      </div>
      <div class="photo-box">{photo_html}</div>
    </div>

    <div class="row"><span class="lbl">7) Address:</span> <span class="val" style="min-width:560px;">{_esc(address)}</span></div>
    <div class="row">
      <span class="lbl">8) District:</span> <span class="val" style="min-width:220px;">{_esc(district)}</span>
      &nbsp;&nbsp;<span class="lbl">Pin code:</span> <span class="val" style="min-width:120px;">{_esc(pincode)}</span>
    </div>
    <div class="row"><span class="lbl">9) Aadhar Number:</span> <span class="val" style="min-width:240px;">{_esc(aadhar)}</span></div>
    <div class="row">
      <span class="lbl">10) Are you Differently Abled:</span> <span class="val" style="min-width:90px;">{_esc(diff_abled or 'Yes / No')}</span>
      &nbsp;&nbsp;<span class="lbl">If yes (Ortho / VH / HI):</span> <span class="val" style="min-width:150px;">{_esc(diff_type)}</span>
    </div>
    <div class="row"><span class="lbl">11) Parent / Guardian Name &amp; Mobile Number:</span> <span class="val" style="min-width:340px;">{_esc(parent_info)}</span></div>

    <div class="row"><span class="lbl">12) Educational Details:</span></div>
    <table class="edu">
      <thead>
        <tr>
          <th style="width:8%;">S.No</th>
          <th style="width:46%;">Qualification</th>
          <th style="width:23%;">Year of Passing</th>
          <th style="width:23%;">Medium</th>
        </tr>
      </thead>
      <tbody>
        <tr><td style="text-align:center;">1</td><td>SSLC</td><td>{_esc(sslc_yr)}</td><td>{_esc(sslc_med)}</td></tr>
        <tr><td style="text-align:center;">2</td><td>HSC</td><td>{_esc(hsc_yr)}</td><td>{_esc(hsc_med)}</td></tr>
        <tr><td style="text-align:center;">3</td><td>Graduate (B.A / B.Sc / B.Com / Others)</td><td>{_esc(ug_yr)}</td><td>{_esc(ug_med)}</td></tr>
        <tr><td style="text-align:center;">4</td><td>Post Graduate (M.A / M.Sc / M.Com / Others)</td><td>{_esc(pg_yr)}</td><td>{_esc(pg_med)}</td></tr>
        <tr><td style="text-align:center;">5</td><td>Professional (B.E / B.Tech / MBBS / MD / Ph.D / Others)</td><td>{_esc(prof_yr)}</td><td>{_esc(prof_med)}</td></tr>
      </tbody>
    </table>

    <div class="row"><span class="lbl">13) Prelims / Tier 1 / Tier 2 / Mains Registration Number:</span> <span class="val" style="min-width:240px;">{_esc(prelims_reg)}</span></div>
    <div class="row">
      <span class="lbl">14) Medium:</span> <span class="val" style="min-width:150px;">{_esc(medium or 'Tamil / English')}</span>
      &nbsp;&nbsp;<span class="lbl">15) Mode of Training:</span> <span class="val" style="min-width:150px;">{_esc(training_mode or 'Offline / Online')}</span>
    </div>

    <div class="office-box">
      <div class="row"><span class="lbl">OFFICE USE:</span></div>
      <div class="row"><span class="lbl">Study Circle Registration Number:</span> <strong style="font-size:15px;letter-spacing:0.5px;">{_esc(reg_no)}</strong></div>
      <div class="sign-row">
        <div class="sign-col">
          <div style="height:34px;"></div>
          <strong>Signature of D.E.O / A.D / D.D</strong>
        </div>
        <div class="sign-col">
          {sign_html}
          <strong>Signature of the Candidate</strong>
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""


# ==========================================================
# Google Drive Permanent Backup & Restore via Apps Script Webhook
# ==========================================================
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


def post_payload_to_gdrive_webhook(payload_dict, timeout=25):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"

    body = dict(payload_dict)
    body["folder_id"] = folder_id
    raw_json = json.dumps(body, ensure_ascii=False).encode("utf-8")

    try:
        req = urllib.request.Request(
            webhook_url,
            data=raw_json,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_text = resp.read().decode("utf-8", errors="replace").strip()

        if not resp_text:
            return True, "Synced"

        try:
            parsed = json.loads(resp_text)
            if isinstance(parsed, dict) and parsed.get("ok") is False:
                return False, str(parsed.get("error") or "Apps Script returned ok=false")
            return True, "Synced"
        except Exception:
            if "error" in resp_text.lower() or "exception" in resp_text.lower():
                return False, resp_text[:300]
            return True, "Synced"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def sync_test_to_gdrive(test_id, test_name, exam_date, records):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"

    index_str = ""
    if os.path.exists(TESTS_INDEX_FILE):
        with open(TESTS_INDEX_FILE, "r", encoding="utf-8") as f:
            index_str = f.read()

    hist_str = json.dumps(records, indent=2, ensure_ascii=False)
    csv_str = ""
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in test_name)

    if records:
        df_exp = pd.DataFrame(records)
        if exam_date:
            df_exp["Exam Date"] = exam_date
        df_exp = df_exp.sort_values(by=["Total Marks", "Correct"], ascending=[False, False]).reset_index(drop=True)
        df_exp.insert(0, "Rank", df_exp.index + 1)
        cols = [
            "Rank", "Reg No", "Candidate Name",
            *(["Exam Date"] if exam_date else []),
            "Mobile No", "Date of Birth", "Gender", "Community", "PSTM",
            "Total Questions", "Correct", "Wrong", "Double Shaded", "Total Incorrect",
            "Option E", "Unanswered", "Total Marks", "Scanned Time"
        ]
        avail_cols = [c for c in cols if c in df_exp.columns]
        csv_str = df_exp[avail_cols].to_csv(index=False)

    payload = {
        "index_json": index_str,
        "history_filename": f"backup_{test_id}_history.json",
        "history_json": hist_str,
        "csv_filename": f"{safe_name}_Results.csv",
        "csv_text": csv_str,
    }
    return post_payload_to_gdrive_webhook(payload)


def restore_test_from_gdrive(test_id, history_file, timeout=25):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"

    filename = f"backup_{test_id}_history.json"
    sep = "&" if "?" in webhook_url else "?"
    restore_url = f"{webhook_url}{sep}{urlencode({'action': 'restore', 'folder_id': folder_id, 'filename': filename})}"

    try:
        req = urllib.request.Request(restore_url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_text = resp.read().decode("utf-8", errors="replace").strip()

        parsed = json.loads(resp_text)
        if isinstance(parsed, dict) and parsed.get("ok"):
            restored_records = parsed.get("records") or []
            if isinstance(restored_records, list):
                with open(history_file, "w", encoding="utf-8") as f:
                    json.dump(restored_records, f, indent=2, ensure_ascii=False)
                return True, f"Google Drive-லிருந்து {len(restored_records)} பதிவுகள் Restore செய்யப்பட்டன."
        return False, str(parsed.get("error") if isinstance(parsed, dict) else "Backup கோப்பு காணப்படவில்லை.")
    except Exception as e:
        return False, f"Restore பிழை: {type(e).__name__}: {e}"


# ==========================================================
# Handwritten Name Reader (Gemini Vision OCR + Mobile Lookup)
# ==========================================================
def get_gemini_api_key():
    try:
        return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        return ""


def _crop_handwriting_area(name_strip_img):
    if name_strip_img is None or name_strip_img.size == 0:
        return None
    h, w = name_strip_img.shape[:2]
    y_start = int(h * 0.30)
    cropped = name_strip_img[y_start:h, 0:w]
    return cropped if cropped.size > 0 else name_strip_img


def recognize_handwritten_name_with_gemini(name_strip_img, timeout=18):
    api_key = get_gemini_api_key()
    if not api_key:
        return ""

    target_img = _crop_handwriting_area(name_strip_img)
    if target_img is None or target_img.size == 0:
        return ""

    ok_enc, enc_buf = cv2.imencode(".jpg", target_img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok_enc:
        return ""

    b64_img = base64.b64encode(enc_buf.tobytes()).decode("utf-8")
    prompt_text = (
        "Read the handwritten candidate name in this OMR box image. "
        "Return ONLY the candidate's name in UPPERCASE (or exact script if written in Tamil), "
        "with no extra words, labels, punctuation, or explanation. "
        "If no name is written or it is completely blank, return an empty string."
    )

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": prompt_text},
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": b64_img
                        }
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": 40
        }
    }

    models_to_try = ["gemini-2.5-flash", "gemini-2.0-flash", "gemini-3.8-flash", "gemini-3.5-flash-lite"]
    raw_bytes = json.dumps(payload).encode("utf-8")

    for model_name in models_to_try:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={quote(api_key)}"
        )
        try:
            req = urllib.request.Request(
                url,
                data=raw_bytes,
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))

            candidates = data.get("candidates") or []
            if candidates:
                parts = (candidates[0].get("content") or {}).get("parts") or []
                txt = "".join(str(p.get("text", "")) for p in parts).strip()
                txt = txt.strip('"').strip("'").strip()
                if txt and txt.upper() not in ("NONE", "N/A", "BLANK", "EMPTY", "NULL"):
                    if txt.isascii():
                        txt = txt.upper()
                    return txt[:60]
        except Exception:
            continue

    return ""


# ==========================================================
# A4 Portrait Geometry Constants (Up to 200 Questions)
# ==========================================================
PAGE_W, PAGE_H = 210.0, 297.0
BLACK = "#000000"
MARKER_SIZE = 6.0
MARKERS = {
    "TL": (12.5, 9.5),
    "TR": (197.5, 9.5),
    "BL": (12.5, 287.5),
    "BR": (197.5, 287.5),
}

WARP_W_MM = MARKERS["TR"][0] - MARKERS["TL"][0]
WARP_H_MM = MARKERS["BL"][1] - MARKERS["TL"][1]
PX_PER_MM = 10  # 1850 x 2780 px
WARP_W = int(round(WARP_W_MM * PX_PER_MM))
WARP_H = int(round(WARP_H_MM * PX_PER_MM))
EXPECTED_ASPECT = WARP_W_MM / WARP_H_MM

CAPSULE_W = 3.60
CAPSULE_H = 2.15
DIGIT_BUBBLE_W = 3.40
DIGIT_BUBBLE_H = 2.30

PSTM_W = 6.20
PSTM_H = 2.75
COMM_OPTIONS = ["OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]
COMM_W = 5.40
COMM_H = 2.45

GENDER_OPTIONS = [("Male", "M"), ("Female", "F"), ("Others", "O")]
GENDER_W = 3.80
GENDER_H = 2.35

TOP_Y = 18.0
TOP_H = 46.5
NAME_PART_H = 32.5

NAME_BOX = {"x": 18.0, "y": TOP_Y, "w": 58.0, "h": TOP_H}
MOB_BOX = {"x": 78.0, "y": TOP_Y, "w": 58.0, "h": TOP_H}
DOB_BOX = {"x": 138.0, "y": TOP_Y, "w": 54.0, "h": TOP_H}

# வலதுபுற நிரல்: 1. COMMUNITY -> 2. GENDER -> 3. ID BARCODE
COMM_BOX_X, COMM_BOX_Y, COMM_BOX_W, COMM_BOX_H = 171.0, 68.5, 21.0, 72.0
GENDER_BOX_X, GENDER_BOX_Y, GENDER_BOX_W, GENDER_BOX_H = 171.0, 143.0, 21.0, 28.0
BARCODE_BOX_X, BARCODE_BOX_Y, BARCODE_BOX_W, BARCODE_BOX_H = 171.0, 174.0, 21.0, 50.0
BARS_X = BARCODE_BOX_X + 2.2
BARS_Y = BARCODE_BOX_Y + 9.0
BARS_W = 13.0
BARS_H = 36.5

OPTIONS = ["A", "B", "C", "D", "E"]
GENDER_LIST = ["", "Male", "Female", "Others"]
COMMUNITY_LIST = ["", "OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]
PSTM_LIST = ["", "Yes", "No"]

# ==========================================================
# Pure-Python Code 128 Encoder & Checksum-Verified Decoder
# ==========================================================
CODE128_PATTERNS = [
    "212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312",
    "132212", "221213", "221312", "231212", "112232", "122132", "122231", "113222",
    "123122", "123221", "223211", "221132", "221231", "213212", "223112", "312131",
    "311222", "321122", "321221", "312212", "322112", "322211", "212123", "212321",
    "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313",
    "231113", "231311", "112133", "112331", "132131", "113123", "113321", "133121",
    "313121", "211331", "231131", "213113", "213311", "213131", "311123", "311321",
    "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
    "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114",
    "122411", "142112", "142211", "241211", "221114", "413111", "241112", "134111",
    "111242", "121142", "121241", "114212", "124112", "124211", "411212", "421112",
    "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113",
    "114311", "411113", "411311", "113141", "114131", "311141", "411131", "211412",
    "211214", "211232", "2331112"
]

CODE128_INT_PATTERNS = [[int(d) for d in p] for p in CODE128_PATTERNS]


def encode_code128b_bars(payload):
    clean = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(payload))
    codes = [104]
    checksum = 104
    for pos, ch in enumerate(clean, start=1):
        val = ord(ch) - 32
        codes.append(val)
        checksum += val * pos
    codes.append(checksum % 103)
    codes.append(106)

    widths = []
    for c in codes:
        widths.extend(CODE128_INT_PATTERNS[c])
    return widths


def _match_code128_symbol(six_runs):
    total = float(sum(six_runs))
    if total <= 0:
        return None, 999.0
    unit = total / 11.0
    norm = [r / unit for r in six_runs]
    best_code = None
    best_err = 999.0
    for code_idx in range(106):
        pat = CODE128_INT_PATTERNS[code_idx]
        max_diff = max(abs(norm[j] - pat[j]) for j in range(6))
        if max_diff > 0.52:
            continue
        err = sum((norm[j] - pat[j]) ** 2 for j in range(6))
        if err < best_err:
            best_err = err
            best_code = code_idx
    return best_code, best_err


def _verify_code128_stop(seven_runs):
    total = float(sum(seven_runs))
    if total <= 0:
        return False
    unit = total / 13.0
    norm = [r / unit for r in seven_runs]
    stop_pat = CODE128_INT_PATTERNS[106]
    return max(abs(norm[j] - stop_pat[j]) for j in range(7)) <= 0.55


def _codes_to_code128_text(codes):
    if not codes or len(codes) < 3:
        return ""
    start_code = codes[0]
    if start_code not in (103, 104, 105):
        return ""

    calc_cs = start_code
    for pos, val in enumerate(codes[1:-1], start=1):
        calc_cs += pos * val
    if (calc_cs % 103) != codes[-1]:
        return ""

    mode = "A" if start_code == 103 else ("B" if start_code == 104 else "C")
    chars = []
    shift_next = False

    for val in codes[1:-1]:
        if mode == "C":
            if val == 100:
                mode = "B"
            elif val == 101:
                mode = "A"
            elif 0 <= val <= 99:
                chars.append(f"{val:02d}")
            continue

        active_mode = ("A" if mode == "B" else "B") if shift_next else mode
        shift_next = False

        if val == 98 and mode in ("A", "B"):
            shift_next = True
        elif val == 99:
            mode = "C"
        elif val == 100:
            mode = "B"
        elif val == 101:
            mode = "A"
        elif 0 <= val <= 95:
            if active_mode == "B":
                chars.append(chr(val + 32))
            else:
                chars.append(chr(val + 32) if val <= 63 else chr(val - 64))

    return "".join(chars).strip()


def _decode_1d_profile_code128(profile_1d):
    if profile_1d is None or len(profile_1d) < 30:
        return ""
    up = cv2.resize(
        profile_1d.reshape(-1, 1).astype(np.float32),
        (1, len(profile_1d) * 4),
        interpolation=cv2.INTER_CUBIC
    ).flatten()

    p_min, p_max = float(np.min(up)), float(np.max(up))
    if p_max - p_min < 25.0:
        return ""

    u8 = np.clip(up, 0, 255).astype(np.uint8).reshape(-1, 1)
    otsu_t, _ = cv2.threshold(u8, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thresholds = [
        float(otsu_t),
        p_min + 0.45 * (p_max - p_min),
        p_min + 0.52 * (p_max - p_min),
        p_min + 0.38 * (p_max - p_min),
    ]

    for direction in (up, up[::-1]):
        for th in thresholds:
            bits = (direction < th).astype(np.uint8)
            changes = np.where(np.diff(bits) != 0)[0] + 1
            starts = np.concatenate(([0], changes))
            ends = np.concatenate((changes, [len(bits)]))
            runs = (ends - starts).tolist()
            vals = bits[starts].tolist()

            if vals and vals[0] == 0:
                runs.pop(0)
                vals.pop(0)
            if vals and vals[-1] == 0:
                runs.pop()
                vals.pop()

            if len(runs) < 25 or (len(runs) - 7) % 6 != 0:
                continue
            if not _verify_code128_stop(runs[-7:]):
                continue

            num_syms = (len(runs) - 7) // 6
            codes = []
            valid = True
            for i in range(num_syms):
                code_val, _ = _match_code128_symbol(runs[6 * i: 6 * i + 6])
                if code_val is None:
                    valid = False
                    break
                codes.append(code_val)

            if valid:
                decoded = _codes_to_code128_text(codes)
                if decoded:
                    return decoded
    return ""


def _svg_rect(buf, x, y, w, h, stroke="#E00070", fill="none", sw=0.32):
    buf.append(
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
        f'stroke="{stroke}" fill="{fill}" stroke-width="{sw}"/>'
    )


def _svg_line(buf, x1, y1, x2, y2, stroke="#E00070", sw=0.32, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    buf.append(
        f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" '
        f'stroke="{stroke}" stroke-width="{sw}"{d}/>'
    )


def _svg_text(buf, x, y, content, size=2.3, color="#E00070", anchor="start", bold=False, rotate=0):
    weight = "bold" if bold else "normal"
    safe = (
        str(content)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    rot = f' transform="rotate({rotate} {x:.2f} {y:.2f})"' if rotate else ""
    buf.append(
        f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size:.2f}" fill="{color}" '
        f'text-anchor="{anchor}" font-weight="{weight}"{rot}>{safe}</text>'
    )


def _svg_capsule(buf, cx, cy, label, w=CAPSULE_W, h=CAPSULE_H, stroke="#E00070", font_scale=1.36):
    x = cx - w / 2.0
    y = cy - h / 2.0
    r = h / 2.0
    buf.append(
        f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" '
        f'rx="{r:.2f}" ry="{r:.2f}" stroke="{stroke}" fill="#FFFFFF" stroke-width="0.26"/>'
    )
    if label:
        buf.append(
            f'<text x="{cx:.2f}" y="{cy + r * 0.44:.2f}" font-size="{r * font_scale:.2f}" '
            f'fill="{stroke}" text-anchor="middle" font-weight="bold">{label}</text>'
        )


def _render_tn_govt_emblem(buf, cx, cy, r=5.6, color="#E00070"):
    buf.append(f'<g transform="translate({cx:.2f},{cy:.2f})">')
    buf.append(f'<circle cx="0" cy="0" r="{r:.2f}" stroke="{color}" fill="#FFFFFF" stroke-width="0.40"/>')
    buf.append(f'<circle cx="0" cy="0" r="{r - 0.92:.2f}" stroke="{color}" fill="none" stroke-width="0.22"/>')
    buf.append(
        f'<text x="0" y="{-r + 1.50:.2f}" font-size="0.85" fill="{color}" '
        f'text-anchor="middle" font-weight="bold">தமிழ்நாடு அரசு</text>'
    )
    for kx in (-1.05, -0.52, 0.0, 0.52, 1.05):
        buf.append(f'<line x1="{kx:.2f}" y1="-3.25" x2="{kx:.2f}" y2="-2.75" stroke="{color}" stroke-width="0.22"/>')
    tiers = [
        (-1.30, -2.75, 2.60, 0.46),
        (-1.55, -2.24, 3.10, 0.50),
        (-1.80, -1.69, 3.60, 0.53),
        (-2.05, -1.11, 4.10, 0.56),
        (-2.30, -0.50, 4.60, 0.60),
        (-2.55,  0.14, 5.10, 0.70),
    ]
    for tx, ty, tw, th in tiers:
        buf.append(f'<rect x="{tx:.2f}" y="{ty:.2f}" width="{tw:.2f}" height="{th:.2f}" stroke="{color}" fill="none" stroke-width="0.24"/>')
    buf.append(f'<rect x="-0.52" y="0.24" width="1.04" height="0.60" fill="{color}"/>')
    buf.append(f'<line x1="-2.65" y1="-1.75" x2="-3.50" y2="1.15" stroke="{color}" stroke-width="0.26"/>')
    buf.append(f'<rect x="-4.20" y="-1.70" width="1.40" height="0.90" stroke="{color}" fill="none" stroke-width="0.22"/>')
    buf.append(f'<line x1="2.65" y1="-1.75" x2="3.50" y2="1.15" stroke="{color}" stroke-width="0.26"/>')
    buf.append(f'<rect x="2.80" y="-1.70" width="1.40" height="0.90" stroke="{color}" fill="none" stroke-width="0.22"/>')
    buf.append(f'<rect x="-1.10" y="1.02" width="2.20" height="0.92" rx="0.2" stroke="{color}" fill="none" stroke-width="0.24"/>')
    buf.append(f'<circle cx="0" cy="2.28" r="0.32" stroke="{color}" fill="none" stroke-width="0.22"/>')
    buf.append(f'<rect x="-1.60" y="1.98" width="3.20" height="0.58" stroke="{color}" fill="none" stroke-width="0.24"/>')
    buf.append(
        f'<text x="0" y="{r - 0.82:.2f}" font-size="0.80" fill="{color}" '
        f'text-anchor="middle" font-weight="bold">வாய்மையே வெல்லும்</text>'
    )
    buf.append('</g>')


def _render_vertical_barcode_svg(buf, payload, accent_color, human_label=""):
    _svg_rect(buf, BARCODE_BOX_X, BARCODE_BOX_Y, BARCODE_BOX_W, BARCODE_BOX_H, stroke=accent_color, fill="#FFFFFF", sw=0.4)
    _svg_line(buf, BARCODE_BOX_X, BARCODE_BOX_Y + 4.5, BARCODE_BOX_X + BARCODE_BOX_W, BARCODE_BOX_Y + 4.5, stroke=accent_color, sw=0.32)
    _svg_text(buf, BARCODE_BOX_X + BARCODE_BOX_W / 2, BARCODE_BOX_Y + 3.2, "ID BARCODE", size=1.80, color=accent_color, anchor="middle", bold=True)

    widths = encode_code128b_bars(payload)
    total_modules = sum(widths)
    module_h = BARS_H / float(total_modules)

    cur_y = BARS_Y
    for idx, mod_w in enumerate(widths):
        seg_h = mod_w * module_h
        if idx % 2 == 0:
            buf.append(
                f'<rect x="{BARS_X:.2f}" y="{cur_y:.3f}" '
                f'width="{BARS_W:.2f}" height="{seg_h + 0.015:.3f}" fill="#000000"/>'
            )
        cur_y += seg_h

    if human_label:
        _svg_text(
            buf,
            BARCODE_BOX_X + 18.6,
            BARCODE_BOX_Y + BARCODE_BOX_H - 4.0,
            human_label[:16],
            size=1.95,
            color=BLACK,
            anchor="start",
            bold=True,
            rotate=-90
        )


def build_omr_base_layout_and_svg(
    total_questions=200,
    centre_title="District Employment and Career Guidance Centre, Coimbatore - 29",
    exam_subtitle="OMR ANSWER SHEET / விடைத்தாள்",
    accent_color="#E00070",
    alt_row_color="#FCE8F0"
):
    total_q = max(1, min(200, int(total_questions)))
    layout_data = {
        "shape": "capsule",
        "mode": "compact_barcode_omr",
        "total_questions": total_q,
        "has_barcode": True,
        "id_strip_rotate": False,
        "page_mm": [PAGE_W, PAGE_H],
        "markers_mm": MARKERS,
        "warp_width_mm": WARP_W_MM,
        "warp_height_mm": WARP_H_MM,
        "bubble_w_mm": CAPSULE_W,
        "bubble_h_mm": CAPSULE_H,
        "digit_w_mm": DIGIT_BUBBLE_W,
        "digit_h_mm": DIGIT_BUBBLE_H,
        "pstm_w_mm": PSTM_W,
        "pstm_h_mm": PSTM_H,
        "gender_w_mm": GENDER_W,
        "gender_h_mm": GENDER_H,
        "community_w_mm": COMM_W,
        "community_h_mm": COMM_H,
        "barcode_box_mm": {
            "x": round(BARCODE_BOX_X - MARKERS["TL"][0], 3),
            "y": round(BARCODE_BOX_Y - MARKERS["TL"][1], 3),
            "w": BARCODE_BOX_W,
            "h": BARCODE_BOX_H,
        },
        "barcode_bars_mm": {
            "x": round(BARS_X - MARKERS["TL"][0], 3),
            "y": round(BARS_Y - MARKERS["TL"][1], 3),
            "w": BARS_W,
            "h": BARS_H,
        },
        "id_strip_mm": {
            "x": round(NAME_BOX["x"] - MARKERS["TL"][0], 3),
            "y": round(NAME_BOX["y"] - MARKERS["TL"][1], 3),
            "w": NAME_BOX["w"],
            "h": NAME_PART_H,
        },
        "pstm": {},
        "mobile_digits": [],
        "dob_digits": [],
        "gender": {},
        "community": {},
        "questions": {},
        "candidates_map": {}
    }

    base_svg = []
    for _, (mx, my) in MARKERS.items():
        _svg_rect(
            base_svg,
            mx - MARKER_SIZE / 2,
            my - MARKER_SIZE / 2,
            MARKER_SIZE,
            MARKER_SIZE,
            stroke="none",
            fill=BLACK,
        )

    if os.path.exists("logo.png"):
        with open("logo.png", "rb") as lf:
            b64_logo = base64.b64encode(lf.read()).decode("utf-8")
        base_svg.append(
            f'<image x="18.7" y="5.6" width="11.2" height="11.2" '
            f'href="data:image/png;base64,{b64_logo}"/>'
        )
    else:
        _render_tn_govt_emblem(base_svg, cx=24.3, cy=11.2, r=5.6, color=accent_color)

    _svg_text(base_svg, 105.0, 8.7, centre_title, size=2.55, color=accent_color, anchor="middle", bold=True)
    _svg_text(
        base_svg, 105.0, 12.3,
        f"{exam_subtitle}  ({total_q} Questions)",
        size=2.25, color=accent_color, anchor="middle", bold=True
    )
    _svg_text(
        base_svg, 105.0, 15.5,
        "Use Black Ballpoint Pen Only (கருப்பு நிற பந்துமுனைப் பேனாவை மட்டுமே பயன்படுத்தவும்)",
        size=1.85, color=accent_color, anchor="middle", bold=True
    )

    _svg_rect(base_svg, 176.5, 6.5, 15.5, 7.4, stroke=accent_color, sw=0.45)
    _svg_text(base_svg, 182.2, 9.8, "Page", size=2.05, color=accent_color, anchor="middle", bold=True)
    _svg_text(base_svg, 188.0, 10.2, "1", size=2.7, color=accent_color, anchor="middle", bold=True)
    _svg_text(base_svg, 184.25, 12.8, "பக்கம்", size=1.85, color=accent_color, anchor="middle")

    _svg_rect(base_svg, NAME_BOX["x"], NAME_BOX["y"], NAME_BOX["w"], NAME_BOX["h"], stroke=accent_color, sw=0.4)
    _svg_line(base_svg, NAME_BOX["x"], TOP_Y + 5.2, NAME_BOX["x"] + NAME_BOX["w"], TOP_Y + 5.2, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, NAME_BOX["x"] + NAME_BOX["w"] / 2, TOP_Y + 3.6, "CANDIDATE NAME", size=2.1, color=accent_color, anchor="middle", bold=True)

    pstm_top_y = TOP_Y + NAME_PART_H
    _svg_line(base_svg, NAME_BOX["x"], pstm_top_y, NAME_BOX["x"] + NAME_BOX["w"], pstm_top_y, stroke=accent_color, sw=0.38)
    _svg_text(base_svg, NAME_BOX["x"] + 2.2, pstm_top_y + 6.4, "PSTM :", size=2.15, color=accent_color, bold=True)
    _svg_text(base_svg, NAME_BOX["x"] + 2.2, pstm_top_y + 10.2, "(Tamil Medium)", size=1.65, color=accent_color)

    pstm_cy = pstm_top_y + 7.0
    for p_lbl, p_cx in [("Yes", 49.0), ("No", 64.0)]:
        _svg_capsule(base_svg, p_cx, pstm_cy, p_lbl, w=PSTM_W, h=PSTM_H, stroke=accent_color, font_scale=1.15)
        layout_data["pstm"][p_lbl] = [
            round(p_cx - MARKERS["TL"][0], 3),
            round(pstm_cy - MARKERS["TL"][1], 3),
        ]

    _svg_rect(base_svg, MOB_BOX["x"], MOB_BOX["y"], MOB_BOX["w"], MOB_BOX["h"], stroke=accent_color, sw=0.4)
    _svg_line(base_svg, MOB_BOX["x"], TOP_Y + 4.8, MOB_BOX["x"] + MOB_BOX["w"], TOP_Y + 4.8, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, MOB_BOX["x"] + MOB_BOX["w"] / 2, TOP_Y + 3.4, "MOBILE NUMBER", size=2.05, color=accent_color, anchor="middle", bold=True)

    mob_col_w = 5.20
    mob_start_x = MOB_BOX["x"] + 3.0
    write_box_y = TOP_Y + 5.4
    write_box_h = 4.8
    grid_start_y = TOP_Y + 11.4
    digit_row_step = 3.42

    _svg_line(base_svg, MOB_BOX["x"], TOP_Y + 10.8, MOB_BOX["x"] + MOB_BOX["w"], TOP_Y + 10.8, stroke=accent_color, sw=0.32)
    for col_idx in range(10):
        bx = mob_start_x + col_idx * mob_col_w
        cx = bx + mob_col_w / 2.0
        _svg_rect(base_svg, bx, write_box_y, mob_col_w, write_box_h, stroke=accent_color, fill="#FFFFFF", sw=0.28)
        col_coords = {}
        for digit in range(10):
            cy = grid_start_y + (digit + 0.5) * digit_row_step
            _svg_capsule(base_svg, cx, cy, str(digit), w=DIGIT_BUBBLE_W, h=DIGIT_BUBBLE_H, stroke=accent_color, font_scale=1.32)
            col_coords[str(digit)] = [
                round(cx - MARKERS["TL"][0], 3),
                round(cy - MARKERS["TL"][1], 3),
            ]
        layout_data["mobile_digits"].append(col_coords)

    _svg_rect(base_svg, DOB_BOX["x"], DOB_BOX["y"], DOB_BOX["w"], DOB_BOX["h"], stroke=accent_color, sw=0.4)
    _svg_line(base_svg, DOB_BOX["x"], TOP_Y + 4.8, DOB_BOX["x"] + DOB_BOX["w"], TOP_Y + 4.8, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, DOB_BOX["x"] + DOB_BOX["w"] / 2, TOP_Y + 3.4, "DATE OF BIRTH (DD/MM/YYYY)", size=1.95, color=accent_color, anchor="middle", bold=True)
    _svg_line(base_svg, DOB_BOX["x"], TOP_Y + 10.8, DOB_BOX["x"] + DOB_BOX["w"], TOP_Y + 10.8, stroke=accent_color, sw=0.32)

    dob_col_w = 5.20
    dob_cur_x = DOB_BOX["x"] + 3.7
    for grp_idx, count in enumerate([2, 2, 4]):
        for _ in range(count):
            cx = dob_cur_x + dob_col_w / 2.0
            _svg_rect(base_svg, dob_cur_x, write_box_y, dob_col_w, write_box_h, stroke=accent_color, fill="#FFFFFF", sw=0.28)
            col_coords = {}
            for digit in range(10):
                cy = grid_start_y + (digit + 0.5) * digit_row_step
                _svg_capsule(base_svg, cx, cy, str(digit), w=DIGIT_BUBBLE_W, h=DIGIT_BUBBLE_H, stroke=accent_color, font_scale=1.32)
                col_coords[str(digit)] = [
                    round(cx - MARKERS["TL"][0], 3),
                    round(cy - MARKERS["TL"][1], 3),
                ]
            layout_data["dob_digits"].append(col_coords)
            dob_cur_x += dob_col_w

        if grp_idx < 2:
            _svg_text(base_svg, dob_cur_x + 1.25, write_box_y + 3.6, "/", size=2.3, color=accent_color, anchor="middle", bold=True)
            _svg_line(base_svg, dob_cur_x + 1.25, TOP_Y + 11.2, dob_cur_x + 1.25, TOP_Y + TOP_H - 1.0, stroke=accent_color, sw=0.25, dash="0.8,0.8")
            dob_cur_x += 2.5

    grid_x, grid_y, col_w = 18.0, 68.5, 50.0
    grid_w = col_w * 3
    row_step = 3.28
    rows_per_col = max(1, math.ceil(total_q / 3.0))
    grid_h = rows_per_col * row_step

    col_specs = [
        (grid_x, 1, min(rows_per_col, total_q)),
        (grid_x + col_w, rows_per_col + 1, min(2 * rows_per_col, total_q)),
        (grid_x + 2 * col_w, 2 * rows_per_col + 1, total_q),
    ]

    for c_x, q_start, q_end in col_specs:
        if q_start > q_end:
            continue
        for idx, q_num in enumerate(range(q_start, q_end + 1)):
            if q_num % 2 == 1:
                _svg_rect(base_svg, c_x, grid_y + idx * row_step, col_w, row_step, stroke="none", fill=alt_row_color)

    _svg_rect(base_svg, grid_x, grid_y, grid_w, grid_h, stroke=accent_color, sw=0.4)
    _svg_line(base_svg, grid_x + col_w, grid_y, grid_x + col_w, grid_y + grid_h, stroke=accent_color, sw=0.35)
    _svg_line(base_svg, grid_x + 2 * col_w, grid_y, grid_x + 2 * col_w, grid_y + grid_h, stroke=accent_color, sw=0.35)

    _svg_rect(base_svg, 10.5, 65.0, 4.0, 1.2, stroke="none", fill=BLACK)
    _svg_rect(base_svg, 195.5, 65.0, 4.0, 1.2, stroke="none", fill=BLACK)
    for r_idx in range(rows_per_col):
        cy_bar = grid_y + (r_idx + 0.5) * row_step
        _svg_rect(base_svg, 10.5, cy_bar - 0.6, 4.0, 1.2, stroke="none", fill=BLACK)
        _svg_rect(base_svg, 195.5, cy_bar - 0.6, 4.0, 1.2, stroke="none", fill=BLACK)

    for c_x, q_start, q_end in col_specs:
        _svg_text(base_svg, c_x + 4.8, 67.4, "Q.No.", size=2.10, color=accent_color, anchor="middle", bold=True)
        _svg_text(base_svg, c_x + 29.0, 67.4, "Answer", size=2.10, color=accent_color, anchor="middle", bold=True)

        if q_start > q_end:
            continue
        for idx, q_num in enumerate(range(q_start, q_end + 1)):
            cy = grid_y + (idx + 0.5) * row_step
            _svg_text(base_svg, c_x + 7.2, cy + 0.72, str(q_num), size=2.10, color=accent_color, anchor="end", bold=True)

            q_bubbles = {}
            for opt_idx, opt_lbl in enumerate(OPTIONS):
                cx = c_x + 12.5 + opt_idx * 8.4
                _svg_capsule(base_svg, cx, cy, opt_lbl, w=CAPSULE_W, h=CAPSULE_H, stroke=accent_color)
                q_bubbles[opt_lbl] = [
                    round(cx - MARKERS["TL"][0], 3),
                    round(cy - MARKERS["TL"][1], 3),
                ]
            layout_data["questions"][str(q_num)] = q_bubbles

    # 1. COMMUNITY Box
    _svg_rect(base_svg, COMM_BOX_X, COMM_BOX_Y, COMM_BOX_W, COMM_BOX_H, stroke=accent_color, sw=0.4)
    _svg_line(base_svg, COMM_BOX_X, COMM_BOX_Y + 5.8, COMM_BOX_X + COMM_BOX_W, COMM_BOX_Y + 5.8, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, COMM_BOX_X + COMM_BOX_W / 2, COMM_BOX_Y + 4.0, "COMMUNITY", size=2.05, color=accent_color, anchor="middle", bold=True)
    _svg_text(base_svg, COMM_BOX_X + COMM_BOX_W / 2, COMM_BOX_Y + 9.2, "(Shade One)", size=1.65, color=accent_color, anchor="middle")

    for idx, comm_lbl in enumerate(COMM_OPTIONS):
        c_cx = COMM_BOX_X + COMM_BOX_W / 2.0
        c_cy = COMM_BOX_Y + 14.8 + idx * 8.2
        _svg_capsule(base_svg, c_cx, c_cy, comm_lbl, w=COMM_W, h=COMM_H, stroke=accent_color, font_scale=1.05)
        layout_data["community"][comm_lbl] = [
            round(c_cx - MARKERS["TL"][0], 3),
            round(c_cy - MARKERS["TL"][1], 3),
        ]

    # 2. GENDER Box (Bubble நடுவில் M / F / O மற்றும் வலதுபுறம் Male / Female / Others)
    _svg_rect(base_svg, GENDER_BOX_X, GENDER_BOX_Y, GENDER_BOX_W, GENDER_BOX_H, stroke=accent_color, sw=0.4)
    _svg_line(base_svg, GENDER_BOX_X, GENDER_BOX_Y + 5.2, GENDER_BOX_X + GENDER_BOX_W, GENDER_BOX_Y + 5.2, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, GENDER_BOX_X + GENDER_BOX_W / 2, GENDER_BOX_Y + 3.6, "GENDER", size=2.05, color=accent_color, anchor="middle", bold=True)

    g_bx = GENDER_BOX_X + 4.0
    g_tx = GENDER_BOX_X + 7.2
    for idx, (g_lbl, g_code) in enumerate(GENDER_OPTIONS):
        g_cy = GENDER_BOX_Y + 9.2 + idx * 7.2
        _svg_capsule(base_svg, g_bx, g_cy, g_code, w=GENDER_W, h=GENDER_H, stroke=accent_color, font_scale=1.25)
        _svg_text(base_svg, g_tx, g_cy + 0.78, g_lbl, size=2.15, color=accent_color, anchor="start", bold=True)
        layout_data["gender"][g_lbl] = [
            round(g_bx - MARKERS["TL"][0], 3),
            round(g_cy - MARKERS["TL"][1], 3),
        ]

    return layout_data, "".join(base_svg)


def _normalize_dob_to_ddmmyyyy(dob_raw):
    s = str(dob_raw).strip()
    if not s:
        return ""
    sep = "-" if "-" in s else ("/" if "/" in s else "")
    if sep:
        parts = [p.strip() for p in s.split(sep)]
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            if len(parts[0]) == 4:
                return f"{parts[2].zfill(2)}{parts[1].zfill(2)}{parts[0]}"
            elif len(parts[2]) == 4:
                return f"{parts[0].zfill(2)}{parts[1].zfill(2)}{parts[2]}"
    digits = "".join(ch for ch in s if ch.isdigit())
    return digits[:8]


def _render_omr_html_document(cand_list, base_svg_str, doc_title, accent_color="#E00070", is_onspot=False):
    mob_col_w = 5.20
    mob_start_x = MOB_BOX["x"] + 3.0
    write_box_y = TOP_Y + 5.4
    dob_col_w = 5.20

    pages_html = []
    for cand in cand_list:
        page_svg = [base_svg_str]
        if is_onspot:
            _svg_text(page_svg, NAME_BOX["x"] + 2.2, TOP_Y + 8.6, f"Spot ID : {cand['reg_no']}", size=2.05, color=BLACK, bold=True)
            _svg_text(page_svg, NAME_BOX["x"] + 2.2, TOP_Y + 13.2, "Name (in CAPITAL letters):", size=1.75, color=accent_color, bold=True)
            for line_y in (TOP_Y + 21.5, TOP_Y + 30.0):
                _svg_line(page_svg, NAME_BOX["x"] + 2.5, line_y, NAME_BOX["x"] + NAME_BOX["w"] - 2.5, line_y, stroke=accent_color, sw=0.28, dash="1.0,0.8")
        else:
            _svg_text(page_svg, NAME_BOX["x"] + 2.2, TOP_Y + 8.6, f"Reg No : {cand['reg_no']}", size=2.05, color=BLACK, bold=True)
            if cand.get("name"):
                _svg_text(page_svg, NAME_BOX["x"] + 2.5, TOP_Y + 16.5, cand["name"][:28].upper(), size=2.35, color=BLACK, bold=True)
                if len(cand["name"]) > 28:
                    _svg_text(page_svg, NAME_BOX["x"] + 2.5, TOP_Y + 23.5, cand["name"][28:56].upper(), size=2.20, color=BLACK, bold=True)
            else:
                for line_y in (TOP_Y + 21.5, TOP_Y + 30.0):
                    _svg_line(page_svg, NAME_BOX["x"] + 2.5, line_y, NAME_BOX["x"] + NAME_BOX["w"] - 2.5, line_y, stroke=accent_color, sw=0.28, dash="1.0,0.8")

        for col_idx, ch in enumerate(cand.get("mobile", "")):
            bx = mob_start_x + col_idx * mob_col_w + mob_col_w / 2.0
            _svg_text(page_svg, bx, write_box_y + 3.6, ch, size=2.45, color=BLACK, anchor="middle", bold=True)

        dob_x_cursor = DOB_BOX["x"] + 3.7
        for idx_d, ch in enumerate(cand.get("dob_digits", "")):
            if idx_d in (2, 4):
                dob_x_cursor += 2.5
            cx = dob_x_cursor + dob_col_w / 2.0
            _svg_text(page_svg, cx, write_box_y + 3.6, ch, size=2.45, color=BLACK, anchor="middle", bold=True)
            dob_x_cursor += dob_col_w

        # 3. ID BARCODE
        _render_vertical_barcode_svg(
            page_svg,
            cand["reg_no"],
            accent_color=accent_color,
            human_label=cand["reg_no"]
        )

        pages_html.append(
            f'<div class="sheet"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {PAGE_W} {PAGE_H}">'
            f'<rect x="0" y="0" width="{PAGE_W}" height="{PAGE_H}" fill="#ffffff"/>'
            f'{"".join(page_svg)}</svg></div>'
        )

    return f"""<!DOCTYPE html>
<html lang="ta">
<head>
<meta charset="UTF-8">
<title>{doc_title}</title>
<style>
  @page {{
    size: A4 portrait;
    margin: 0;
  }}
  body {{
    margin: 0;
    padding: 0;
    background: #ffffff;
    font-family: "Nirmala UI", "Latha", Arial, sans-serif;
  }}
  .sheet {{
    width: 210mm;
    height: 297mm;
    page-break-after: always;
    break-after: page;
  }}
  .sheet:last-child {{
    page-break-after: auto;
    break-after: auto;
  }}
  svg {{
    width: 210mm;
    height: 297mm;
    display: block;
  }}
</style>
</head>
<body>
{"".join(pages_html)}
</body>
</html>
"""


def get_active_layout(test_dir):
    test_layout_path = os.path.join(test_dir, "layout.json")
    if os.path.exists(test_layout_path):
        try:
            with open(test_layout_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    if os.path.exists(GLOBAL_LAYOUT_FILE):
        try:
            with open(GLOBAL_LAYOUT_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    default_layout, _ = build_omr_base_layout_and_svg(total_questions=200)
    try:
        with open(GLOBAL_LAYOUT_FILE, "w", encoding="utf-8") as f:
            json.dump(default_layout, f, indent=2)
    except Exception:
        pass
    return default_layout


# ==========================================================
# Multi-Test & Candidate Directory Helper Functions
# ==========================================================
def load_tests_index():
    if os.path.exists(TESTS_INDEX_FILE):
        try:
            with open(TESTS_INDEX_FILE, "r", encoding="utf-8") as f:
                tests = json.load(f)
                if tests:
                    return tests
        except Exception:
            pass
    default_test = [{"id": "exam_test_1", "name": "Mock Test 1", "exam_date": ""}]
    save_tests_index(default_test)
    os.makedirs(os.path.join(TESTS_ROOT, "exam_test_1"), exist_ok=True)
    return default_test


def save_tests_index(tests):
    with open(TESTS_INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(tests, f, indent=2, ensure_ascii=False)
    try:
        post_payload_to_gdrive_webhook({"index_json": json.dumps(tests, indent=2, ensure_ascii=False)})
    except Exception:
        pass


def create_new_test(test_name, exam_date=""):
    tests = load_tests_index()
    clean_name = test_name.strip()
    if not clean_name:
        return None
    test_id = f"test_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:18]}"
    os.makedirs(os.path.join(TESTS_ROOT, test_id), exist_ok=True)
    tests.append({
        "id": test_id,
        "name": clean_name,
        "exam_date": str(exam_date or "").strip()
    })
    save_tests_index(tests)
    return test_id


def update_test_exam_date(test_id, new_exam_date):
    tests = load_tests_index()
    for t in tests:
        if t["id"] == test_id:
            t["exam_date"] = str(new_exam_date or "").strip()
            break
    save_tests_index(tests)


def delete_test(test_id):
    tests = load_tests_index()
    remaining = [t for t in tests if t["id"] != test_id]
    test_dir = os.path.join(TESTS_ROOT, test_id)
    if os.path.exists(test_dir):
        shutil.rmtree(test_dir, ignore_errors=True)
    if not remaining:
        remaining = [{"id": "exam_test_1", "name": "Mock Test 1", "exam_date": ""}]
        os.makedirs(os.path.join(TESTS_ROOT, "exam_test_1"), exist_ok=True)
    save_tests_index(remaining)
    return remaining[0]["id"]


def get_test_paths(test_id):
    test_dir = os.path.join(TESTS_ROOT, test_id)
    os.makedirs(test_dir, exist_ok=True)
    return (
        test_dir,
        os.path.join(test_dir, "history.json"),
        os.path.join(test_dir, "answer_key.csv"),
        os.path.join(test_dir, "candidates.csv"),
        os.path.join(test_dir, "layout.json"),
    )


def clean_10_digit_mobile(raw_val):
    s = str(raw_val or "").strip()
    if s.endswith(".0"):
        s = s[:-2]
    digits = "".join(ch for ch in s if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else ""


def parse_candidates_csv_file(cand_csv_path, start_reg_no=1001):
    parsed_list = []
    if not os.path.exists(cand_csv_path):
        return parsed_list
    try:
        df_c = pd.read_csv(cand_csv_path, dtype=str).fillna("")
        cols = [c.strip().lower() for c in df_c.columns]
        for idx, row in df_c.iterrows():
            norm = {cols[i]: str(row.iloc[i]).strip() for i in range(len(cols))}
            reg_no = ""
            for k, v in norm.items():
                if any(w in k for w in ("reg", "roll", "application", "id")) and v:
                    reg_no = v
                    break
            if not reg_no:
                reg_no = str(start_reg_no + idx)

            name = next((v for k, v in norm.items() if "name" in k and not any(x in k for x in ("father", "mother", "centre")) and v), "")
            mob_raw = next((v for k, v in norm.items() if any(w in k for w in ("mobile", "phone", "whatsapp", "contact")) and v), "")
            mobile = clean_10_digit_mobile(mob_raw)
            dob_raw = next((v for k, v in norm.items() if any(w in k for w in ("dob", "birth")) and v), "")
            dob_digits = _normalize_dob_to_ddmmyyyy(dob_raw)
            dob_fmt = f"{dob_digits[0:2]}/{dob_digits[2:4]}/{dob_digits[4:8]}" if len(dob_digits) == 8 else dob_raw
            gender_raw = next((v for k, v in norm.items() if any(w in k for w in ("gender", "sex")) and v), "").capitalize()
            gender = gender_raw if gender_raw in ("Male", "Female", "Others") else ""
            comm = next((v for k, v in norm.items() if any(w in k for w in ("community", "caste", "category")) and v), "").upper()
            pstm_raw = next((v for k, v in norm.items() if any(w in k for w in ("pstm", "tamil medium")) and v), "").capitalize()
            pstm = pstm_raw if pstm_raw in ("Yes", "No") else ""

            if name or mobile or reg_no:
                parsed_list.append({
                    "reg_no": reg_no,
                    "name": name.upper(),
                    "mobile": mobile,
                    "dob_digits": dob_digits,
                    "dob": dob_fmt,
                    "gender": gender,
                    "community": comm,
                    "pstm": pstm,
                })
    except Exception:
        pass
    return parsed_list


def build_candidates_lookup(active_layout, cand_csv_path):
    lookup = dict(active_layout.get("candidates_map", {}))
    for item in parse_candidates_csv_file(cand_csv_path):
        lookup[item["reg_no"]] = {
            "name": item["name"],
            "mobile": item["mobile"],
            "dob": item["dob"],
            "gender": item["gender"],
            "community": item["community"],
            "pstm": item["pstm"],
        }
    return lookup


def lookup_name_by_mobile(mobile_str, candidates_lookup):
    m10 = clean_10_digit_mobile(mobile_str)
    if not m10 or not candidates_lookup:
        return ""
    for _, info in candidates_lookup.items():
        if clean_10_digit_mobile(info.get("mobile", "")) == m10:
            n = str(info.get("name", "")).strip()
            if n:
                return n.upper()
    return ""


def load_history(history_file):
    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return []
    return []


def save_history(history_file, records, test_id="", test_name="", exam_date=""):
    with open(history_file, "w", encoding="utf-8") as f:
        json.dump(records, f, indent=2, ensure_ascii=False)
    if test_id:
        try:
            sync_test_to_gdrive(test_id, test_name or test_id, exam_date, records)
        except Exception:
            pass


def upsert_scan_record(
    test_dir, history_file, scan_id, reg_no, cand_name,
    summary, annotated_img, name_strip_img, settings_sig,
    test_id="", test_name="", exam_date=""
):
    """10 இலக்க Mobile Number-ஐ அடிப்படையாகக் கொண்டு Doubling / Duplicate கண்டுபிடிக்கும்."""
    records = load_history(history_file)

    effective_id = scan_id
    matched_idx = None
    prev_rec_snapshot = None
    same_mobile_existing = None

    new_mob_10 = clean_10_digit_mobile(summary.get("Mobile_No", ""))

    for idx, rec in enumerate(records):
        if rec["id"] == scan_id:
            matched_idx = idx
            prev_rec_snapshot = dict(rec)
            break

    if matched_idx is None and new_mob_10:
        for rec in records:
            existing_mob_10 = clean_10_digit_mobile(rec.get("Mobile No", ""))
            if existing_mob_10 and existing_mob_10 == new_mob_10:
                same_mobile_existing = dict(rec)
                break

    img_filename = f"scan_{effective_id}.jpg"
    strip_filename = f"name_{effective_id}.jpg"
    audit_filename = f"audit_{effective_id}.csv"

    img_path = os.path.join(test_dir, img_filename)
    strip_path = os.path.join(test_dir, strip_filename)
    audit_path = os.path.join(test_dir, audit_filename)

    h, w = annotated_img.shape[:2]
    if w > 1000:
        scale = 1000.0 / w
        save_img = cv2.resize(annotated_img, (1000, int(h * scale)))
    else:
        save_img = annotated_img
    cv2.imwrite(img_path, save_img, [int(cv2.IMWRITE_JPEG_QUALITY), 82])

    if name_strip_img is not None and name_strip_img.size > 0:
        cv2.imwrite(strip_path, name_strip_img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    else:
        strip_filename = ""

    pd.DataFrame(summary["Details"]).to_csv(audit_path, index=False)

    new_record = {
        "id": effective_id,
        "Reg No": reg_no,
        "Candidate Name": cand_name,
        "Mobile No": summary["Mobile_No"],
        "Date of Birth": summary["DOB"],
        "Gender": summary.get("Gender", ""),
        "Community": summary["Community"],
        "PSTM": summary["PSTM"],
        "Scanned Time": datetime.now().strftime("%d-%m-%Y %I:%M %p"),
        "Total Questions": summary["Total_Questions"],
        "Correct": summary["Correct"],
        "Wrong": summary["Wrong"],
        "Double Shaded": summary["Double_Shaded"],
        "Total Incorrect": summary["Total_Incorrect"],
        "Option E": summary["Option_E"],
        "Unanswered": summary["Unanswered"],
        "Total Marks": summary["Marks"],
        "img_file": img_filename,
        "strip_file": strip_filename,
        "audit_file": audit_filename,
        "settings_sig": settings_sig,
    }

    dup_info = None
    if matched_idx is not None and prev_rec_snapshot is not None:
        if not reg_no and prev_rec_snapshot.get("Reg No"):
            new_record["Reg No"] = prev_rec_snapshot["Reg No"]
        if not cand_name and prev_rec_snapshot.get("Candidate Name"):
            new_record["Candidate Name"] = prev_rec_snapshot["Candidate Name"]
        if not new_record["Mobile No"] and prev_rec_snapshot.get("Mobile No"):
            new_record["Mobile No"] = prev_rec_snapshot["Mobile No"]
        if not new_record["Date of Birth"] and prev_rec_snapshot.get("Date of Birth"):
            new_record["Date of Birth"] = prev_rec_snapshot["Date of Birth"]
        if not new_record["Gender"] and prev_rec_snapshot.get("Gender"):
            new_record["Gender"] = prev_rec_snapshot["Gender"]
        if not new_record["Community"] and prev_rec_snapshot.get("Community"):
            new_record["Community"] = prev_rec_snapshot["Community"]
        if not new_record["PSTM"] and prev_rec_snapshot.get("PSTM"):
            new_record["PSTM"] = prev_rec_snapshot["PSTM"]

        records[matched_idx] = new_record
        dup_info = {
            "type": "same_image",
            "mobile": new_mob_10 or new_record["Mobile No"] or "-",
            "reg_no": new_record["Reg No"] or "-",
            "name": new_record["Candidate Name"] or "பெயர் உள்ளிடவில்லை",
            "prev_time": prev_rec_snapshot.get("Scanned Time", "-"),
            "prev_marks": prev_rec_snapshot.get("Total Marks", 0),
        }
    else:
        records.insert(0, new_record)
        if same_mobile_existing is not None:
            dup_info = {
                "type": "same_mobile",
                "mobile": new_mob_10,
                "reg_no": same_mobile_existing.get("Reg No") or "-",
                "name": same_mobile_existing.get("Candidate Name") or "பெயர் உள்ளிடவில்லை",
                "prev_time": same_mobile_existing.get("Scanned Time", "-"),
                "prev_marks": same_mobile_existing.get("Total Marks", 0),
            }

    save_history(history_file, records, test_id=test_id, test_name=test_name, exam_date=exam_date)
    return new_record, dup_info


def update_candidate_info(
    history_file, scan_id, new_reg, new_name, new_mobile, new_dob, new_gender, new_comm, new_pstm,
    test_id="", test_name="", exam_date=""
):
    records = load_history(history_file)
    found = False
    for rec in records:
        if str(rec.get("id")) == str(scan_id):
            rec["Reg No"] = str(new_reg or "").strip()
            rec["Candidate Name"] = str(new_name or "").strip()
            rec["Mobile No"] = str(new_mobile or "").strip()
            rec["Date of Birth"] = str(new_dob or "").strip()
            rec["Gender"] = str(new_gender or "").strip()
            rec["Community"] = str(new_comm or "").strip()
            rec["PSTM"] = str(new_pstm or "").strip()
            found = True
            break
    if found:
        save_history(history_file, records, test_id=test_id, test_name=test_name, exam_date=exam_date)
    return found


def delete_scan_record(test_dir, history_file, scan_id, test_id="", test_name="", exam_date=""):
    records = load_history(history_file)
    remaining = []
    for rec in records:
        if rec["id"] == scan_id:
            for key in ("img_file", "strip_file", "audit_file"):
                fpath = os.path.join(test_dir, rec.get(key, ""))
                if os.path.exists(fpath):
                    os.remove(fpath)
        else:
            remaining.append(rec)
    save_history(history_file, remaining, test_id=test_id, test_name=test_name, exam_date=exam_date)


def clear_test_history(test_dir, history_file, test_id="", test_name="", exam_date=""):
    for rec in load_history(history_file):
        for key in ("img_file", "strip_file", "audit_file"):
            fpath = os.path.join(test_dir, rec.get(key, ""))
            if os.path.exists(fpath):
                os.remove(fpath)
    save_history(history_file, [], test_id=test_id, test_name=test_name, exam_date=exam_date)


# ==========================================================
# Silent Uploader Capture Attribute Controller (No Extra Buttons)
# ==========================================================
def sync_uploader_capture_attribute(enable_camera):
    flag_js = "true" if enable_camera else "false"
    script_html = f"""
    <!DOCTYPE html>
    <html>
    <head><meta charset="utf-8"></head>
    <body>
      <script>
        const useRearCam = {flag_js};
        function applyCaptureMode() {{
          try {{
            const inputs = window.parent.document.querySelectorAll('input[type="file"]');
            for (const inp of inputs) {{
              if (useRearCam) {{
                inp.setAttribute("accept", "image/*");
                inp.setAttribute("capture", "environment");
              }} else {{
                inp.setAttribute("accept", "image/jpeg,image/png,image/jpg,application/pdf,.pdf");
                inp.removeAttribute("capture");
              }}
            }}
          }} catch (e) {{}}
        }}
        applyCaptureMode();
        try {{
          const obs = new MutationObserver(() => applyCaptureMode());
          obs.observe(window.parent.document.body, {{ childList: true, subtree: true }});
        }} catch (e) {{}}
      </script>
    </body>
    </html>
    """
    components.html(script_html, height=0, scrolling=False)


# ==========================================================
# WhatsApp Persistent Sent / Resend Helper Functions
# ==========================================================
def normalize_indian_phone(raw_mob):
    ten = clean_10_digit_mobile(raw_mob)
    return f"91{ten}" if ten else ""


def build_whatsapp_result_url(rec, test_name, exam_date="", rank=None, total_q=200, marks_per_q=1.5, extra_note=""):
    phone = normalize_indian_phone(rec.get("Mobile No", ""))
    if not phone:
        return None

    q_cnt = int(rec.get("Total Questions") or total_q)
    max_marks = round(q_cnt * marks_per_q, 2)
    date_line = f"*Exam Date:* {exam_date.strip()}\n" if str(exam_date or "").strip() else ""
    reg_line = f"*Reg No:* {rec['Reg No']}\n" if rec.get("Reg No", "").strip() else ""
    name_val = rec.get("Candidate Name", "").strip() or "Candidate"
    rank_line = f"*Rank:* {rank}\n" if rank is not None else ""
    note_line = f"\n_{extra_note.strip()}_" if extra_note.strip() else ""

    msg = (
        f"*District Employment & Career Guidance Centre, Coimbatore - 29*\n"
        f"*Exam:* {test_name}\n"
        f"{date_line}"
        f"{reg_line}"
        f"*Name:* {name_val}\n"
        f"{rank_line}"
        f"*Marks:* {rec['Total Marks']} / {max_marks}\n"
        f"Correct: {rec['Correct']} | Wrong: {rec['Total Incorrect']} | Unanswered: {rec['Unanswered']}"
        f"{note_line}"
    )
    return f"https://web.whatsapp.com/send?phone={phone}&text={quote(msg)}"


def render_single_persistent_whatsapp_button(test_id, rec, wa_url):
    if not wa_url:
        return
    storage_key = f"decgc_wa_sent_{test_id}_{rec['id']}"
    mobile_str = clean_10_digit_mobile(rec.get("Mobile No", ""))
    key_json = json.dumps(storage_key)
    url_json = json.dumps(wa_url)
    mob_json = json.dumps(mobile_str)

    btn_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
      body {{ margin: 0; padding: 2px 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif; }}
      .wa-btn {{
        display: block;
        width: 100%;
        box-sizing: border-box;
        text-align: center;
        padding: 10px 14px;
        border-radius: 8px;
        font-size: 14px;
        font-weight: 600;
        text-decoration: none;
        color: #ffffff;
        background: #16a34a;
        transition: background 0.15s;
      }}
      .wa-btn.resent {{
        background: #475569;
      }}
    </style>
    </head>
    <body>
      <a id="waSingleLink" class="wa-btn" target="DECGC_WA_SENDER" onclick="markSent()">📲 Send Result on WhatsApp</a>
      <script>
        const sKey = {key_json};
        const targetUrl = {url_json};
        const mob = {mob_json};
        const el = document.getElementById("waSingleLink");
        el.href = targetUrl;

        function refreshLabel() {{
          let isSent = false;
          try {{ isSent = localStorage.getItem(sKey) === "1"; }} catch (e) {{}}
          if (isSent) {{
            el.className = "wa-btn resent";
            el.innerText = "✅ Sent — Resend on WhatsApp (" + mob + ")";
          }} else {{
            el.className = "wa-btn";
            el.innerText = "📲 Send Result on WhatsApp (" + mob + ")";
          }}
        }}

        function markSent() {{
          try {{ localStorage.setItem(sKey, "1"); }} catch (e) {{}}
          setTimeout(refreshLabel, 100);
          return true;
        }}

        refreshLabel();
      </script>
    </body>
    </html>
    """
    components.html(btn_html, height=48, scrolling=False)


def render_bulk_whatsapp_launcher(test_id, records, test_name, exam_date, total_q, marks_per_q, extra_note=""):
    ranked_sorted = sorted(records, key=lambda x: (x["Total Marks"], x["Correct"]), reverse=True)
    rank_lookup = {r["id"]: idx + 1 for idx, r in enumerate(ranked_sorted)}

    queue_items = []
    skipped_count = 0
    for rec in ranked_sorted:
        wa_url = build_whatsapp_result_url(
            rec,
            test_name,
            exam_date=exam_date,
            rank=rank_lookup.get(rec["id"]),
            total_q=total_q,
            marks_per_q=marks_per_q,
            extra_note=extra_note
        )
        if wa_url:
            queue_items.append({
                "id": rec["id"],
                "rank": rank_lookup.get(rec["id"], "-"),
                "reg": rec.get("Reg No", "-") or "-",
                "name": rec.get("Candidate Name", "").strip() or "Candidate",
                "mobile": clean_10_digit_mobile(rec.get("Mobile No", "")),
                "marks": rec.get("Total Marks", 0),
                "url": wa_url,
            })
        else:
            skipped_count += 1

    if not queue_items:
        st.warning("சரியான 10 இலக்க Mobile Number கொண்ட மாணவர்கள் யாரும் இல்லை.")
        return

    if skipped_count > 0:
        st.caption(f"ℹ️ {skipped_count} பதிவுகளில் சரியான 10 இலக்க Mobile Number இல்லாததால் பட்டியலில் சேர்க்கப்படவில்லை.")

    test_id_json = json.dumps(test_id)
    items_json = json.dumps(queue_items, ensure_ascii=False).replace("</", "<\\/")
    panel_height = min(515, 225 + len(queue_items) * 44)

    html_code = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
      body {{
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
        margin: 0;
        padding: 12px;
        background: #f8fafc;
        color: #0f172a;
      }}
      .toolbar {{
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        align-items: center;
        background: #ffffff;
        padding: 12px;
        border-radius: 10px;
        border: 1px solid #e2e8f0;
        margin-bottom: 10px;
      }}
      .btn {{
        border: none;
        border-radius: 8px;
        padding: 9px 14px;
        font-size: 13px;
        font-weight: 600;
        cursor: pointer;
        text-decoration: none;
        display: inline-flex;
        align-items: center;
        gap: 5px;
      }}
      .btn:disabled {{ opacity: 0.45; cursor: not-allowed; }}
      .btn-next {{ background: #16a34a; color: #ffffff; font-size: 13.5px; }}
      .btn-bulk {{ background: #0284c7; color: #ffffff; }}
      .btn-pause {{ background: #f59e0b; color: #ffffff; }}
      .btn-stop {{ background: #ef4444; color: #ffffff; }}
      .btn-reset {{ background: #e2e8f0; color: #334155; }}
      .btn-single {{
        background: #25d366;
        color: #ffffff;
        padding: 5px 11px;
        font-size: 12.5px;
        border-radius: 6px;
        text-decoration: none;
        display: inline-block;
        font-weight: 600;
      }}
      .btn-single.sent {{
        background: #64748b;
      }}
      select {{
        padding: 7px 9px;
        border-radius: 7px;
        border: 1px solid #cbd5e1;
        font-size: 12.5px;
        background: #fff;
      }}
      .status-bar {{
        font-size: 13px;
        font-weight: 700;
        color: #1e293b;
        margin-left: auto;
      }}
      .tip {{
        font-size: 12px;
        color: #334155;
        margin-bottom: 10px;
        background: #eff6ff;
        border: 1px solid #bfdbfe;
        padding: 8px 11px;
        border-radius: 7px;
        line-height: 1.45;
      }}
      .popup-alert {{
        display: none;
        font-size: 12.5px;
        color: #991b1b;
        margin-bottom: 10px;
        background: #fef2f2;
        border: 1px solid #fecaca;
        padding: 8px 11px;
        border-radius: 7px;
        font-weight: 600;
      }}
      .table-wrap {{
        max-height: 290px;
        overflow-y: auto;
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 10px;
      }}
      table {{
        width: 100%;
        border-collapse: collapse;
        font-size: 13px;
      }}
      th, td {{
        padding: 8px 10px;
        text-align: left;
        border-bottom: 1px solid #f1f5f9;
      }}
      th {{
        background: #f1f5f9;
        position: sticky;
        top: 0;
        font-weight: 700;
        color: #334155;
      }}
      tr.row-sent {{ background: #f0fdf4; }}
      tr.row-active {{ background: #fef3c7; }}
      .badge {{
        padding: 3px 8px;
        border-radius: 999px;
        font-size: 11.5px;
        font-weight: 600;
      }}
      .badge-pending {{ background: #e2e8f0; color: #475569; }}
      .badge-sent {{ background: #dcfce7; color: #15803d; }}
    </style>
    </head>
    <body>
      <div class="toolbar">
        <a id="nextStepBtn" class="btn btn-next" href="{queue_items[0]['url']}" target="DECGC_WA_SENDER" onclick="handleNextClick()">
          ⏭️ Send Next
        </a>
        <button id="startBtn" class="btn btn-bulk" onclick="startBulkSend()">🚀 Auto-Open All</button>
        <button id="pauseBtn" class="btn btn-pause" onclick="togglePause()" disabled>⏸ Pause</button>
        <button id="stopBtn" class="btn btn-stop" onclick="stopBulkSend()" disabled>⏹ Stop</button>
        <button class="btn btn-reset" onclick="resetStatuses()">Reset</button>
        <label style="font-size:12px;color:#475569;">Delay:
          <select id="delaySel">
            <option value="4000">4 sec</option>
            <option value="6000" selected>6 sec</option>
            <option value="9000">9 sec</option>
          </select>
        </label>
        <div class="status-bar" id="progressText">Sent: 0 / {len(queue_items)}</div>
      </div>

      <div id="popupWarn" class="popup-alert">
        ⚠️ உங்கள் Browser 2-வது சாளரத்தை Pop-up Blocker மூலம் தடுத்துள்ளது! பச்சை நிற <b>"⏭️ Send Next"</b> பட்டனை ஒவ்வொரு மாணவருக்கும் கிளிக் செய்தால் ஒரே Tab-க்குள் தடையின்றித் திறக்கும்.
      </div>

      <div class="tip">
        💡 <b>ஒரே Tab-ல் திறக்க:</b> ஏற்கனவே தனியாகத் திறந்துள்ள பழைய WhatsApp Web Tab-ஐ Close செய்துவிட்டு முதல் மாணவருக்கு <b>Send</b> அழுத்தவும்; அதன்பிறகு அனைத்து மாணவர்களும் <b>அந்த ஒரே WhatsApp Web Tab-க்குள்ளேயே</b> வரிசையாகத் திறப்பார்கள்.
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Rank</th>
              <th>Reg No</th>
              <th>Candidate Name</th>
              <th>Mobile No</th>
              <th>Marks</th>
              <th>Status</th>
              <th>Individual Send</th>
            </tr>
          </thead>
          <tbody id="candBody"></tbody>
        </table>
      </div>

      <script>
        const testId = {test_id_json};
        const candidates = {items_json};
        let timerId = null;
        let currentIndex = 0;
        let isPaused = false;
        let activeRow = -1;

        function getStorageKey(idx) {{
          return "decgc_wa_sent_" + testId + "_" + candidates[idx].id;
        }}

        function isCandSent(idx) {{
          try {{
            return localStorage.getItem(getStorageKey(idx)) === "1";
          }} catch (e) {{
            return false;
          }}
        }}

        function setCandSent(idx, val) {{
          try {{
            if (val) localStorage.setItem(getStorageKey(idx), "1");
            else localStorage.removeItem(getStorageKey(idx));
          }} catch (e) {{}}
        }}

        function findNextUnsent(startFrom) {{
          for (let i = startFrom; i < candidates.length; i++) {{
            if (!isCandSent(i)) return i;
          }}
          for (let i = 0; i < candidates.length; i++) {{
            if (!isCandSent(i)) return i;
          }}
          return -1;
        }}

        function updateNextButton() {{
          const nextBtn = document.getElementById("nextStepBtn");
          const nextIdx = findNextUnsent(0);
          if (nextIdx === -1) {{
            nextBtn.innerText = "✅ All Sent (" + candidates.length + "/" + candidates.length + ")";
            nextBtn.style.background = "#64748b";
            nextBtn.removeAttribute("href");
          }} else {{
            const c = candidates[nextIdx];
            nextBtn.href = c.url;
            nextBtn.style.background = "#16a34a";
            nextBtn.innerText = `⏭️ Send Next (${{nextIdx + 1}}/${{candidates.length}}: ${{c.name}})`;
          }}
        }}

        function renderTable() {{
          const tbody = document.getElementById("candBody");
          tbody.innerHTML = "";
          let sentCount = 0;
          candidates.forEach((c, idx) => {{
            const sent = isCandSent(idx);
            if (sent) sentCount++;
            const tr = document.createElement("tr");
            if (idx === activeRow) tr.className = "row-active";
            else if (sent) tr.className = "row-sent";

            tr.innerHTML = `
              <td><b>#${{c.rank}}</b></td>
              <td>${{c.reg}}</td>
              <td><b>${{c.name}}</b></td>
              <td>${{c.mobile}}</td>
              <td><b>${{c.marks}}</b></td>
              <td>
                <span class="badge ${{sent ? 'badge-sent' : 'badge-pending'}}">
                  ${{sent ? 'Sent ✅' : 'Pending'}}
                </span>
              </td>
              <td>
                <a class="btn-single ${{sent ? 'sent' : ''}}" href="${{c.url}}" target="DECGC_WA_SENDER" onclick="markSingleSent(${{idx}})">
                  ${{sent ? '📲 Resend' : '📲 Send'}}
                </a>
              </td>
            `;
            tbody.appendChild(tr);
          }});
          document.getElementById("progressText").innerText = `Sent: ${{sentCount}} / ${{candidates.length}}`;
          updateNextButton();
        }}

        function handleNextClick() {{
          const nextIdx = findNextUnsent(0);
          if (nextIdx === -1) return false;
          activeRow = nextIdx;
          setCandSent(nextIdx, true);
          setTimeout(renderTable, 120);
          return true;
        }}

        function markSingleSent(idx) {{
          activeRow = idx;
          setCandSent(idx, true);
          setTimeout(renderTable, 120);
          return true;
        }}

        function openCandidateAuto(idx) {{
          if (idx < 0 || idx >= candidates.length) return false;
          const win = window.open(candidates[idx].url, "DECGC_WA_SENDER");
          if (!win || win.closed || typeof win.closed === "undefined") {{
            document.getElementById("popupWarn").style.display = "block";
            stopBulkSend();
            return false;
          }}
          activeRow = idx;
          setCandSent(idx, true);
          renderTable();
          return true;
        }}

        function startBulkSend() {{
          if (timerId) clearInterval(timerId);
          document.getElementById("popupWarn").style.display = "none";
          isPaused = false;
          document.getElementById("startBtn").disabled = true;
          document.getElementById("pauseBtn").disabled = false;
          document.getElementById("pauseBtn").innerText = "⏸ Pause";
          document.getElementById("stopBtn").disabled = false;

          const firstIdx = findNextUnsent(0);
          if (firstIdx === -1) {{
            alert("அனைத்து மாணவர்களுக்கும் ஏற்கனவே அனுப்பப்பட்டுவிட்டது!");
            stopBulkSend();
            return;
          }}

          currentIndex = firstIdx;
          if (!openCandidateAuto(currentIndex)) return;

          const delayMs = parseInt(document.getElementById("delaySel").value, 10);
          timerId = setInterval(() => {{
            if (isPaused) return;
            const nextIdx = findNextUnsent(currentIndex + 1);
            if (nextIdx === -1) {{
              stopBulkSend();
              document.getElementById("progressText").innerText = `Completed: ${{candidates.length}} / ${{candidates.length}} ✅`;
              return;
            }}
            currentIndex = nextIdx;
            openCandidateAuto(currentIndex);
          }}, delayMs);
        }}

        function togglePause() {{
          isPaused = !isPaused;
          document.getElementById("pauseBtn").innerText = isPaused ? "▶ Resume" : "⏸ Pause";
        }}

        function stopBulkSend() {{
          if (timerId) {{
            clearInterval(timerId);
            timerId = null;
          }}
          isPaused = false;
          activeRow = -1;
          document.getElementById("startBtn").disabled = false;
          document.getElementById("pauseBtn").disabled = true;
          document.getElementById("pauseBtn").innerText = "⏸ Pause";
          document.getElementById("stopBtn").disabled = true;
          renderTable();
        }}

        function resetStatuses() {{
          if (!confirm("அனைத்து Sent பதிவுகளையும் அழித்து மீண்டும் Pending-ஆக மாற்றவா?")) return;
          stopBulkSend();
          document.getElementById("popupWarn").style.display = "none";
          for (let i = 0; i < candidates.length; i++) {{
            setCandSent(i, false);
          }}
          renderTable();
        }}

        renderTable();
      </script>
    </body>
    </html>
    """
    components.html(html_code, height=panel_height, scrolling=False)


def generate_pc_autosender_script(records, test_name, exam_date, total_q, marks_per_q, extra_note=""):
    ranked_sorted = sorted(records, key=lambda x: (x["Total Marks"], x["Correct"]), reverse=True)
    payload_list = []

    for rank_idx, rec in enumerate(ranked_sorted, start=1):
        phone = normalize_indian_phone(rec.get("Mobile No", ""))
        if not phone:
            continue
        q_cnt = int(rec.get("Total Questions") or total_q)
        max_marks = round(q_cnt * marks_per_q, 2)
        date_line = f"*Exam Date:* {exam_date.strip()}\n" if str(exam_date or "").strip() else ""
        reg_line = f"Reg No: {rec['Reg No']}\n" if rec.get("Reg No", "").strip() else ""
        name_val = rec.get("Candidate Name", "").strip() or "Candidate"
        note_line = f"\n_{extra_note.strip()}_" if extra_note.strip() else ""
        msg = (
            f"*District Employment & Career Guidance Centre, Coimbatore - 29*\n"
            f"*Exam:* {test_name}\n"
            f"{date_line}"
            f"{reg_line}"
            f"*Name:* {name_val}\n"
            f"*Rank:* {rank_idx}\n"
            f"*Marks:* {rec['Total Marks']} / {max_marks}\n"
            f"Correct: {rec['Correct']} | Wrong: {rec['Total Incorrect']} | Unanswered: {rec['Unanswered']}"
            f"{note_line}"
        )
        payload_list.append({"phone": phone, "name": name_val, "msg": msg})

    data_literal = json.dumps(payload_list, ensure_ascii=False, indent=2)
    return f'''import time
from urllib.parse import quote

try:
    import pyautogui
    import pyperclip
except ImportError:
    print("முதலில் 'python -m pip install pyautogui pyperclip' Run செய்யவும்.")
    raise SystemExit(1)

CANDIDATES = {data_literal}
WAIT_LOAD_SEC = 12   # WhatsApp Web சாட் திறக்கக் காத்திருக்கும் வினாடிகள்
GAP_SEC = 2          # மெசேஜ் சென்ற பிறகு அடுத்தவருக்குச் செல்லும் இடைவெளி

pyautogui.FAILSAFE = True
sw, sh = pyautogui.size()

print("5 வினாடிகளில் தொடங்கும்... Chrome-ல் திறந்திருக்கும் ஒரே WhatsApp Web Tab-ஐ திரையில் காட்டவும்.")
time.sleep(5)

pyautogui.click(sw // 2, sh // 2)
time.sleep(0.5)

for idx, item in enumerate(CANDIDATES, start=1):
    url = f"https://web.whatsapp.com/send?phone={{item['phone']}}&text={{quote(item['msg'])}}"
    print(f"[{{idx}}/{{len(CANDIDATES)}}] ஒரே Tab-ல் அனுப்பப்படுகிறது: {{item['name']}} ({{item['phone']}})")
    pyperclip.copy(url)
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.25)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.25)
    pyautogui.press("enter")
    time.sleep(WAIT_LOAD_SEC)
    pyautogui.click(int(sw * 0.965), int(sh * 0.905))
    time.sleep(GAP_SEC)

print("முடிந்தது! புதிய Tab எதுவும் திறக்காமல் அனைத்து மாணவர்களுக்கும் அனுப்பப்பட்டது.")
'''


# ==========================================================
# Touch Swipe Gesture Pad (Right-to-Left = Next Candidate)
# ==========================================================
def render_swipe_gesture_pad(current_idx, total_count, current_title):
    if total_count <= 1:
        return
    title_safe = (
        str(current_title)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    swipe_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
    <meta charset="utf-8">
    <style>
      body {{
        margin: 0;
        padding: 0;
        font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Arial, sans-serif;
        user-select: none;
        -webkit-user-select: none;
      }}
      .swipe-zone {{
        background: linear-gradient(135deg, #eff6ff 0%, #dbeafe 100%);
        border: 1.5px dashed #3b82f6;
        border-radius: 10px;
        padding: 10px 14px;
        text-align: center;
        color: #1e3a8a;
        cursor: grab;
        touch-action: pan-y;
        transition: background 0.15s, transform 0.12s;
      }}
      .swipe-zone:active {{
        cursor: grabbing;
        background: #bfdbfe;
      }}
      .swipe-main {{
        font-size: 13.5px;
        font-weight: 700;
      }}
      .swipe-sub {{
        font-size: 11.5px;
        color: #1d4ed8;
        margin-top: 2px;
      }}
    </style>
    </head>
    <body>
      <div id="swipeBox" class="swipe-zone">
        <div id="swipeMain" class="swipe-main">👈 Swipe Right-to-Left for Next Result ({current_idx + 1} / {total_count}) 👉</div>
        <div id="swipeSub" class="swipe-sub">{title_safe}</div>
      </div>

      <script>
        const box = document.getElementById("swipeBox");
        const mainTxt = document.getElementById("swipeMain");
        let startX = null;
        let startY = null;

        function triggerVisibleButton(label) {{
          try {{
            const btns = window.parent.document.querySelectorAll("button");
            for (const b of btns) {{
              if (b.offsetParent !== null && b.innerText && b.innerText.includes(label) && !b.disabled) {{
                b.click();
                return true;
              }}
            }}
          }} catch (e) {{}}
          return false;
        }}

        function handleSwipeEnd(endX, endY) {{
          if (startX === null) return;
          const dx = startX - endX;
          const dy = Math.abs((startY || 0) - (endY || 0));
          startX = null;
          startY = null;

          if (Math.abs(dx) > 42 && Math.abs(dx) > dy) {{
            if (dx > 0) {{
              mainTxt.innerText = "⏭️ அடுத்த மாணவரின் Result திறக்கிறது...";
              box.style.background = "#dcfce7";
              box.style.borderColor = "#16a34a";
              triggerVisibleButton("Next ➡️");
            }} else {{
              mainTxt.innerText = "⏮️ முந்தைய மாணவரின் Result திறக்கிறது...";
              box.style.background = "#fef3c7";
              box.style.borderColor = "#d97706";
              triggerVisibleButton("⬅️ Previous");
            }}
          }}
        }}

        box.addEventListener("touchstart", (e) => {{
          if (e.touches.length === 1) {{
            startX = e.touches[0].clientX;
            startY = e.touches[0].clientY;
          }}
        }}, {{ passive: true }});

        box.addEventListener("touchend", (e) => {{
          if (e.changedTouches.length === 1) {{
            handleSwipeEnd(e.changedTouches[0].clientX, e.changedTouches[0].clientY);
          }}
        }}, {{ passive: true }});

        box.addEventListener("mousedown", (e) => {{
          startX = e.clientX;
          startY = e.clientY;
        }});

        box.addEventListener("mouseup", (e) => {{
          handleSwipeEnd(e.clientX, e.clientY);
        }});
      </script>
    </body>
    </html>
    """
    components.html(swipe_html, height=62, scrolling=False)


# ==========================================================
# Barcode Decoder (Pure-Python Code 128 Checksum-Verified)
# ==========================================================
def decode_candidate_barcode(warped, active_layout, candidates_lookup):
    gray_warped = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    raw_text = ""

    bc_box = active_layout.get("barcode_box_mm")
    if bc_box:
        x_start_mm = bc_box["x"] + 3.4
        x_end_mm = bc_box["x"] + 13.6
        y_start_mm = bc_box["y"] + 5.0
        y_end_mm = bc_box["y"] + bc_box["h"] - 0.8

        x1 = max(0, int(round(x_start_mm * PX_PER_MM)))
        x2 = min(WARP_W, int(round(x_end_mm * PX_PER_MM)))
        y1 = max(0, int(round(y_start_mm * PX_PER_MM)))
        y2 = min(WARP_H, int(round(y_end_mm * PX_PER_MM)))

        roi = gray_warped[y1:y2, x1:x2]
        if roi.size > 0:
            profile_med = np.median(roi, axis=1)
            raw_text = _decode_1d_profile_code128(profile_med)
            if not raw_text:
                profile_mean = np.mean(roi, axis=1)
                raw_text = _decode_1d_profile_code128(profile_mean)

    if not raw_text and active_layout.get("barcode_bars_mm"):
        bars_box = active_layout["barcode_bars_mm"]
        x1 = max(0, int(round((bars_box["x"] + 1.2) * PX_PER_MM)))
        x2 = min(WARP_W, int(round((bars_box["x"] + bars_box["w"] - 1.2) * PX_PER_MM)))
        y1 = max(0, int(round((bars_box["y"] - 3.5) * PX_PER_MM)))
        y2 = min(WARP_H, int(round((bars_box["y"] + bars_box["h"] + 3.5) * PX_PER_MM)))
        roi = gray_warped[y1:y2, x1:x2]
        if roi.size > 0:
            raw_text = _decode_1d_profile_code128(np.median(roi, axis=1))

    if not raw_text:
        return {}

    raw_text = raw_text.strip().upper()
    if raw_text.startswith("BC|"):
        parts = raw_text.split("|")
        reg_no = parts[1].strip() if len(parts) > 1 else ""
        dob_raw = parts[4].strip() if len(parts) > 4 else ""
        dob_fmt = f"{dob_raw[0:2]}/{dob_raw[2:4]}/{dob_raw[4:8]}" if len(dob_raw) == 8 and dob_raw.isdigit() else dob_raw
        return {
            "reg_no": reg_no,
            "name": parts[2].strip() if len(parts) > 2 else "",
            "mobile": clean_10_digit_mobile(parts[3]) if len(parts) > 3 else "",
            "dob": dob_fmt,
            "gender": parts[7].strip() if len(parts) > 7 else "",
            "community": parts[5].strip() if len(parts) > 5 else "",
            "pstm": parts[6].strip() if len(parts) > 6 else "",
        }

    reg_no = raw_text
    info = candidates_lookup.get(reg_no, {})
    return {
        "reg_no": reg_no,
        "name": info.get("name", ""),
        "mobile": clean_10_digit_mobile(info.get("mobile", "")),
        "dob": info.get("dob", ""),
        "gender": info.get("gender", ""),
        "community": info.get("community", ""),
        "pstm": info.get("pstm", ""),
    }


# ==========================================================
# OMR Detection & Evaluation Logic
# ==========================================================
def order_quad(pts):
    pts = np.array(pts, dtype=np.float32)
    s = pts.sum(axis=1)
    diff = np.diff(pts, axis=1).flatten()
    tl = pts[np.argmin(s)]
    br = pts[np.argmax(s)]
    tr = pts[np.argmin(diff)]
    bl = pts[np.argmax(diff)]
    return np.array([tl, tr, bl, br], dtype=np.float32)


def find_corner_markers(image):
    orig_h, orig_w = image.shape[:2]
    scale = 1.0
    if max(orig_h, orig_w) > 1600:
        scale = 1600.0 / max(orig_h, orig_w)
        work = cv2.resize(image, (int(orig_w * scale), int(orig_h * scale)))
    else:
        work = image.copy()

    h, w = work.shape[:2]
    gray = cv2.cvtColor(work, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (5, 5), 0)

    blk = max(31, int(min(h, w) * 0.06) | 1)
    thresh = cv2.adaptiveThreshold(
        blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, blk, 18
    )
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    thresh = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)

    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    img_area = w * h
    candidates = []

    for cnt in contours:
        area = cv2.contourArea(cnt)
        if 0.00018 * img_area < area < 0.025 * img_area:
            x, y, bw, bh = cv2.boundingRect(cnt)
            aspect = bw / float(bh)
            solidity = area / float(bw * bh)
            if 0.68 <= aspect <= 1.45 and solidity > 0.70:
                M = cv2.moments(cnt)
                if M["m00"] != 0:
                    candidates.append((M["m10"] / M["m00"], M["m01"] / M["m00"], area))

    if len(candidates) < 4:
        return None

    candidates = sorted(candidates, key=lambda c: c[2], reverse=True)[:12]
    best_quad = None
    best_score = -1

    for comb in combinations(candidates, 4):
        quad = order_quad([(c[0], c[1]) for c in comb])
        tl, tr, bl, br = quad

        top_w = np.linalg.norm(tr - tl)
        bot_w = np.linalg.norm(br - bl)
        left_h = np.linalg.norm(bl - tl)
        right_h = np.linalg.norm(br - tr)

        if min(top_w, bot_w, left_h, right_h) < 0.25 * min(w, h):
            continue
        if abs(top_w - bot_w) / max(top_w, bot_w) > 0.18:
            continue
        if abs(left_h - right_h) / max(left_h, right_h) > 0.18:
            continue

        avg_w = (top_w + bot_w) / 2.0
        avg_h = (left_h + right_h) / 2.0
        ratio = avg_w / avg_h

        if 0.48 <= ratio <= 0.88:
            areas = [c[2] for c in comb]
            consistency = min(areas) / max(areas)
            if consistency < 0.42:
                continue
            score = (avg_w * avg_h) * (1.0 - abs(ratio - EXPECTED_ASPECT)) * consistency
            if score > best_score:
                best_score = score
                best_quad = quad

    return None if best_quad is None else best_quad / scale


def check_capsule_fill(thresh, cx, cy, hw_px, hh_px):
    y1, y2 = max(0, cy - hh_px), min(thresh.shape[0], cy + hh_px + 1)
    x1, x2 = max(0, cx - hw_px), min(thresh.shape[1], cx + hw_px + 1)
    roi = thresh[y1:y2, x1:x2]
    if roi.size == 0:
        return 0.0

    mask = np.zeros(roi.shape, dtype=np.uint8)
    lcx, lcy = cx - x1, cy - y1
    r = max(2, hh_px)
    dx = max(0, hw_px - r)

    if dx > 0:
        cv2.rectangle(mask, (lcx - dx, lcy - r), (lcx + dx, lcy + r), 255, -1)
    cv2.circle(mask, (lcx - dx, lcy), r, 255, -1)
    cv2.circle(mask, (lcx + dx, lcy), r, 255, -1)

    total_px = cv2.countNonZero(mask)
    if total_px == 0:
        return 0.0
    filled_px = cv2.countNonZero(cv2.bitwise_and(roi, roi, mask=mask))
    return filled_px / float(total_px)


def draw_capsule(img, center, hw_px, hh_px, color, thickness=3):
    cx, cy = center
    r = max(2, hh_px)
    dx = max(0, hw_px - r)
    if dx > 0:
        cv2.line(img, (cx - dx, cy - r), (cx + dx, cy - r), color, thickness)
        cv2.line(img, (cx - dx, cy + r), (cx + dx, cy + r), color, thickness)
    cv2.ellipse(img, (cx - dx, cy), (r, r), 0, 90, 270, color, thickness)
    cv2.ellipse(img, (cx + dx, cy), (r, r), 0, 270, 450, color, thickness)


def read_digit_columns(thresh, annotated, digit_cols_spec, eval_hw, eval_hh, draw_hw, draw_hh, fill_threshold):
    chars = []
    any_shaded = False
    for col_map in digit_cols_spec:
        shaded_digits = []
        for digit_str, (mx, my) in col_map.items():
            cx, cy = int(round(mx * PX_PER_MM)), int(round(my * PX_PER_MM))
            if check_capsule_fill(thresh, cx, cy, eval_hw, eval_hh) >= fill_threshold:
                shaded_digits.append((digit_str, (cx, cy)))

        if len(shaded_digits) == 1:
            any_shaded = True
            chars.append(shaded_digits[0][0])
            draw_capsule(annotated, shaded_digits[0][1], draw_hw, draw_hh, (0, 200, 0), 3)
        elif len(shaded_digits) > 1:
            any_shaded
