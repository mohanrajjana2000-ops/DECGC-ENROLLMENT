import streamlit as st
import streamlit.components.v1 as components
import cv2
import numpy as np
import pandas as pd
import json
import os
import re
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
# Enrollment Webhook & Official A4 Form Builder
# ==========================================================
def get_enrollment_webhook_config():
    try:
        return (
            str(st.secrets.get("ENROLLMENT_WEBHOOK_URL", "")).strip(),
            str(st.secrets.get("ENROLLMENT_WEBHOOK_TOKEN", "AD_SEC_2027")).strip()
        )
    except Exception:
        return "", "AD_SEC_2027"

def fetch_enrollment_records_from_webhook(timeout=25):
    url, token = get_enrollment_webhook_config()
    if not url:
        return None, "Secrets-ல் ENROLLMENT_WEBHOOK_URL அமைக்கப்படவில்லை."
    full_url = f"{url}{'&' if '?' in url else '?'}{urlencode({'token': token})}" if token else url
    try:
        with urllib.request.urlopen(urllib.request.Request(full_url, method="GET"), timeout=timeout) as resp:
            raw_text = resp.read().decode("utf-8", errors="replace").strip()
        data = json.loads(raw_text)
        if isinstance(data, dict):
            if data.get("ok") is False:
                return None, str(data.get("error") or "Unauthorized / Webhook error")
            if isinstance(data.get("records"), list):
                return pd.DataFrame(data["records"]), f"{len(data['records'])} மாணவர் பதிவுகள் Google Form-லிருந்து Sync செய்யப்பட்டன."
        elif isinstance(data, list):
            return pd.DataFrame(data), f"{len(data)} மாணவர் பதிவுகள் Sync செய்யப்பட்டன."
        return None, f"எதிர்பாராத Webhook பதில்: {raw_text[:180]}"
    except Exception as e:
        return None, f"Enrollment Sync பிழை: {type(e).__name__}: {e}"

def _extract_gdrive_file_id(url_str):
    s = str(url_str or "").strip()
    for pat in (r"[?&]id=([a-zA-Z0-9_-]{15,})", r"/file/d/([a-zA-Z0-9_-]{15,})", r"/d/([a-zA-Z0-9_-]{15,})"):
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
    return s if s.startswith(("http://", "https://")) else ""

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

def _get_tn_logo_html():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(base_dir, "logo.png"), "logo.png"):
        if os.path.exists(path):
            try:
                with open(path, "rb") as lf:
                    b64_logo = base64.b64encode(lf.read()).decode("utf-8")
                return (
                    f'<img src="data:image/png;base64,{b64_logo}" alt="TN Govt Logo" '
                    f'style="width:62px;height:62px;object-fit:contain;flex-shrink:0;"/>'
                )
            except Exception:
                pass
    return (
        '<div class="emblem">தமிழ்நாடு<br>அரசு<br>'
        '<span style="font-size:6.5px;">வாய்மையே வெல்லும்</span></div>'
    )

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

    photo_src = _resolve_photo_src(row_dict.get("_photo_b64") or _pick_field(row_dict, ["photo", "passport", "picture", "image"], exclude=["sign"]))
    sign_src = _resolve_photo_src(row_dict.get("_sign_b64") or _pick_field(row_dict, ["signature", "sign"]))

    sslc_yr, sslc_med = _pick_field(row_dict, ["sslc year", "10th year", "sslc passing"]), _pick_field(row_dict, ["sslc medium", "10th medium"])
    hsc_yr, hsc_med = _pick_field(row_dict, ["hsc year", "12th year", "hsc passing"]), _pick_field(row_dict, ["hsc medium", "12th medium"])
    ug_yr, ug_med = _pick_field(row_dict, ["graduate year", "ug year", "degree year"]), _pick_field(row_dict, ["graduate medium", "ug medium", "degree medium"])
    pg_yr, pg_med = _pick_field(row_dict, ["post graduate year", "pg year"]), _pick_field(row_dict, ["post graduate medium", "pg medium"])
    prof_yr, prof_med = _pick_field(row_dict, ["professional year", "be year", "b.e year"]), _pick_field(row_dict, ["professional medium", "be medium", "b.e medium"])

    comm_html = "".join(
        f"<span style='margin-right:10px;'>{'&#9745;' if community == c else '&#9744;'} {c}</span>"
        for c in ["OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]
    )
    g_low = gender.lower()
    gender_html = " / ".join(
        f"<b style='border:1px solid #000;padding:1px 5px;border-radius:3px;'>{g}</b>"
        if (g_low and (g_low == g.lower() or g_low.startswith(g.lower()[0]))) else g
        for g in ["Male", "Female", "Transgender"]
    )
    photo_html = f'<img src="{photo_src}" alt="Photo" style="width:100%;height:100%;object-fit:cover;display:block;" referrerpolicy="no-referrer"/>' if photo_src else '<div style="font-size:11px;color:#334155;text-align:center;padding:8px;">Paste a recent<br>photograph</div>'
    sign_html = f'<img src="{sign_src}" alt="Signature" style="max-height:38px;max-width:150px;object-fit:contain;display:block;margin:0 auto 2px auto;" referrerpolicy="no-referrer"/>' if sign_src else '<div style="height:34px;"></div>'
    safe_heading = _esc(heading or "DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, COIMBATORE")
    logo_html = _get_tn_logo_html()

    return f"""<!DOCTYPE html><html lang="ta"><head><meta charset="UTF-8"><title>Student Registration Form - {_esc(reg_no)}</title>
<style>@page{{size:A4 portrait;margin:10mm}}*{{box-sizing:border-box}}body{{font-family:"Nirmala UI",Arial,sans-serif;color:#000;margin:0;padding:10px;background:#fff;font-size:12.5px;line-height:1.45}}.page{{max-width:780px;margin:auto;border:1.8px solid #000;padding:18px 22px;background:#fff}}.hdr{{display:flex;align-items:center;justify-content:center;gap:14px;border-bottom:1.5px solid #000;padding-bottom:8px;margin-bottom:10px}}.emblem{{width:58px;height:58px;border:1.5px solid #000;border-radius:50%;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:7.5px;font-weight:700;text-align:center;flex-shrink:0}}.hdr-txt{{text-align:center}}.hdr-txt .t1{{font-size:14px;font-weight:800;letter-spacing:.3px}}.hdr-txt .t2{{font-size:13px;font-weight:800;margin-top:2px}}.top-grid{{display:flex;justify-content:space-between;align-items:flex-start;gap:14px}}.top-left{{flex:1}}.photo-box{{width:112px;height:136px;border:1.4px solid #000;display:flex;align-items:center;justify-content:center;overflow:hidden;flex-shrink:0;background:#fafafa}}.row{{margin-bottom:6px}}.lbl{{font-weight:700}}.val{{border-bottom:1px dotted #333;padding:0 6px;display:inline-block;min-width:140px}}table.edu{{width:100%;border-collapse:collapse;margin:6px 0 10px 0;font-size:12px}}table.edu th,table.edu td{{border:1px solid #000;padding:5px 7px;text-align:left}}table.edu th{{background:#f1f5f9;font-weight:700;text-align:center}}.office-box{{border-top:1.5px solid #000;margin-top:12px;padding-top:8px}}.sign-row{{display:flex;justify-content:space-between;align-items:flex-end;margin-top:22px}}.sign-col{{text-align:center;min-width:190px}}</style>
</head><body><div class="page">
<div class="hdr">{logo_html}<div class="hdr-txt"><div class="t1">DEPARTMENT OF EMPLOYMENT AND TRAINING</div><div class="t2">{safe_heading}</div></div></div>
<div class="row" style="text-align:center;margin-bottom:10px;"><span class="lbl">Course Name:</span> <span class="val" style="min-width:260px;">{_esc(course_name)}</span></div>
<div class="top-grid"><div class="top-left">
<div class="row"><span class="lbl">1) Full Name:</span> <span class="val" style="min-width:300px;">{_esc(full_name)}</span></div>
<div class="row"><span class="lbl">2) Gender:</span> {gender_html}</div>
<div class="row"><span class="lbl">3) Date of Birth:</span> <span class="val" style="min-width:130px;">{_esc(dob)}</span> &nbsp;&nbsp;<span class="lbl">Age:</span> <span class="val" style="min-width:60px;">{_esc(age)}</span></div>
<div class="row"><span class="lbl">4) Mobile Number:</span> <span class="val" style="min-width:220px;">{_esc(mobile)}</span></div>
<div class="row"><span class="lbl">5) Community:</span> {comm_html}</div>
<div class="row"><span class="lbl">6) Email Id:</span> <span class="val" style="min-width:280px;">{_esc(email)}</span></div>
</div><div class="photo-box">{photo_html}</div></div>
<div class="row"><span class="lbl">7) Address:</span> <span class="val" style="min-width:560px;">{_esc(address)}</span></div>
<div class="row"><span class="lbl">8) District:</span> <span class="val" style="min-width:220px;">{_esc(district)}</span> &nbsp;&nbsp;<span class="lbl">Pin code:</span> <span class="val" style="min-width:120px;">{_esc(pincode)}</span></div>
<div class="row"><span class="lbl">9) Aadhar Number:</span> <span class="val" style="min-width:240px;">{_esc(aadhar)}</span></div>
<div class="row"><span class="lbl">10) Are you Differently Abled:</span> <span class="val" style="min-width:90px;">{_esc(diff_abled or 'Yes / No')}</span> &nbsp;&nbsp;<span class="lbl">If yes (Ortho / VH / HI):</span> <span class="val" style="min-width:150px;">{_esc(diff_type)}</span></div>
<div class="row"><span class="lbl">11) Parent / Guardian Name &amp; Mobile Number:</span> <span class="val" style="min-width:340px;">{_esc(parent_info)}</span></div>
<div class="row"><span class="lbl">12) Educational Details:</span></div>
<table class="edu"><thead><tr><th style="width:8%;">S.No</th><th style="width:46%;">Qualification</th><th style="width:23%;">Year of Passing</th><th style="width:23%;">Medium</th></tr></thead><tbody>
<tr><td style="text-align:center;">1</td><td>SSLC</td><td>{_esc(sslc_yr)}</td><td>{_esc(sslc_med)}</td></tr>
<tr><td style="text-align:center;">2</td><td>HSC</td><td>{_esc(hsc_yr)}</td><td>{_esc(hsc_med)}</td></tr>
<tr><td style="text-align:center;">3</td><td>Graduate (B.A / B.Sc / B.Com / Others)</td><td>{_esc(ug_yr)}</td><td>{_esc(ug_med)}</td></tr>
<tr><td style="text-align:center;">4</td><td>Post Graduate (M.A / M.Sc / M.Com / Others)</td><td>{_esc(pg_yr)}</td><td>{_esc(pg_med)}</td></tr>
<tr><td style="text-align:center;">5</td><td>Professional (B.E / B.Tech / MBBS / MD / Ph.D / Others)</td><td>{_esc(prof_yr)}</td><td>{_esc(prof_med)}</td></tr>
</tbody></table>
<div class="row"><span class="lbl">13) Prelims / Tier 1 / Tier 2 / Mains Registration Number:</span> <span class="val" style="min-width:240px;">{_esc(prelims_reg)}</span></div>
<div class="row"><span class="lbl">14) Medium:</span> <span class="val" style="min-width:150px;">{_esc(medium or 'Tamil / English')}</span> &nbsp;&nbsp;<span class="lbl">15) Mode of Training:</span> <span class="val" style="min-width:150px;">{_esc(training_mode or 'Offline / Online')}</span></div>
<div class="office-box"><div class="row"><span class="lbl">OFFICE USE:</span></div>
<div class="row"><span class="lbl">Study Circle Registration Number:</span> <strong style="font-size:15px;letter-spacing:.5px;">{_esc(reg_no)}</strong></div>
<div class="sign-row"><div class="sign-col"><div style="height:34px;"></div><strong>Signature of D.E.O / A.D / D.D</strong></div>
<div class="sign-col">{sign_html}<strong>Signature of the Candidate</strong></div></div></div>
</div></body></html>"""

# ==========================================================
# OMR Geometry & Pure-Python Code 128
# ==========================================================
PAGE_W, PAGE_H, BLACK, MARKER_SIZE = 210.0, 297.0, "#000000", 6.0
MARKERS = {"TL": (12.5, 9.5), "TR": (197.5, 9.5), "BL": (12.5, 287.5), "BR": (197.5, 287.5)}
WARP_W_MM, WARP_H_MM, PX_PER_MM = MARKERS["TR"][0] - MARKERS["TL"][0], MARKERS["BL"][1] - MARKERS["TL"][1], 10
WARP_W, WARP_H, EXPECTED_ASPECT = int(round(WARP_W_MM * PX_PER_MM)), int(round(WARP_H_MM * PX_PER_MM)), WARP_W_MM / WARP_H_MM
CAPSULE_W, CAPSULE_H, DIGIT_BUBBLE_W, DIGIT_BUBBLE_H = 3.60, 2.15, 3.40, 2.30
PSTM_W, PSTM_H, COMM_W, COMM_H, GENDER_W, GENDER_H = 6.20, 2.75, 5.40, 2.45, 3.80, 2.35
COMM_OPTIONS = ["OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]
GENDER_OPTIONS = [("Male", "M"), ("Female", "F"), ("Others", "O")]
TOP_Y, TOP_H, NAME_PART_H = 18.0, 46.5, 32.5
NAME_BOX = {"x": 18.0, "y": TOP_Y, "w": 58.0, "h": TOP_H}
MOB_BOX = {"x": 78.0, "y": TOP_Y, "w": 58.0, "h": TOP_H}
DOB_BOX = {"x": 138.0, "y": TOP_Y, "w": 54.0, "h": TOP_H}
COMM_BOX_X, COMM_BOX_Y, COMM_BOX_W, COMM_BOX_H = 171.0, 68.5, 21.0, 72.0
GENDER_BOX_X, GENDER_BOX_Y, GENDER_BOX_W, GENDER_BOX_H = 171.0, 143.0, 21.0, 28.0
BARCODE_BOX_X, BARCODE_BOX_Y, BARCODE_BOX_W, BARCODE_BOX_H = 171.0, 174.0, 21.0, 50.0
BARS_X, BARS_Y, BARS_W, BARS_H = BARCODE_BOX_X + 2.2, BARCODE_BOX_Y + 9.0, 13.0, 36.5
OPTIONS = ["A", "B", "C", "D", "E"]
GENDER_LIST = ["", "Male", "Female", "Others"]
COMMUNITY_LIST = ["", "OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"]
PSTM_LIST = ["", "Yes", "No"]

CODE128_PATTERNS = [
    "212222","222122","222221","121223","121322","131222","122213","122312","132212","221213","221312","231212","112232","122132","122231","113222",
    "123122","123221","223211","221132","221231","213212","223112","312131","311222","321122","321221","312212","322112","322211","212123","212321",
    "232121","111323","131123","131321","112313","132113","132311","211313","231113","231311","112133","112331","132131","113123","113321","133121",
    "313121","211331","231131","213113","213311","213131","311123","311321","331121","312113","312311","332111","314111","221411","431111","111224",
    "111422","121124","121421","141122","141221","112214","112412","122114","122411","142112","142211","241211","221114","413111","241112","134111",
    "111242","121142","121241","114212","124112","124211","411212","421112","421211","212141","214121","412121","111143","111341","131141","114113",
    "114311","411113","411311","113141","114131","311141","411131","211412","211214","211232","2331112"
]
CODE128_INT_PATTERNS = [[int(d) for d in p] for p in CODE128_PATTERNS]

def encode_code128b_bars(payload):
    clean = "".join(ch if 32 <= ord(ch) <= 126 else " " for ch in str(payload))
    codes, cs = [104], 104
    for pos, ch in enumerate(clean, 1):
        val = ord(ch) - 32
        codes.append(val)
        cs += val * pos
    codes.extend([cs % 103, 106])
    widths = []
    for c in codes:
        widths.extend(CODE128_INT_PATTERNS[c])
    return widths

def _build_code128_svg_barcode(payload: str, width_px: int = 175, height_px: int = 38) -> str:
    widths = encode_code128b_bars(payload)
    total_mod = max(1, sum(widths))
    x_cur = 0.0
    unit = width_px / float(total_mod)
    rects = []
    for idx, mw in enumerate(widths):
        sw = mw * unit
        if idx % 2 == 0:
            rects.append(f'<rect x="{x_cur:.2f}" y="0" width="{sw + 0.15:.2f}" height="{height_px}" fill="#0f172a"/>')
        x_cur += sw
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width_px} {height_px}" '
        f'style="width:{width_px}px;height:{height_px}px;display:block;background:#ffffff;border-radius:6px;padding:3px;border:1px solid #cbd5e1;">'
        f'{"".join(rects)}</svg>'
    )

def build_trendy_id_card_html(heading: str, reg_no: str, row_dict: dict, theme: str = "aurora") -> str:
    name = _pick_field(row_dict, ["full name", "candidate name", "student name", "name"], exclude=["father", "mother", "parent", "guardian", "course", "centre"]) or "CANDIDATE"
    course = _pick_field(row_dict, ["course", "exam", "coaching", "batch"]) or "TNPSC / UPSC Coaching"
    mobile = _pick_field(row_dict, ["mobile", "phone", "whatsapp", "contact"], exclude=["parent", "guardian", "father", "mother"]) or "-"
    district = _pick_field(row_dict, ["district"]) or "Coimbatore"
    community = _pick_field(row_dict, ["community", "caste", "category"]).upper() or "-"
    photo_src = _resolve_photo_src(row_dict.get("_photo_b64") or _pick_field(row_dict, ["photo", "passport", "picture", "image"], exclude=["sign"]))
    logo_html = _get_tn_logo_html()

    themes = {
        "aurora": ("#0b1933", "#1d4ed8", "#06b6d4", "#e0f2fe"),
        "emerald": ("#06281e", "#059669", "#10b981", "#d1fae5"),
        "royal": ("#1e1b4b", "#6d28d9", "#ec4899", "#ede9fe"),
    }
    dark, primary, accent, soft = themes.get(theme, themes["aurora"])
    photo_el = (
        f'<img src="{photo_src}" alt="Photo" style="width:100%;height:100%;object-fit:cover;" referrerpolicy="no-referrer"/>'
        if photo_src else
        '<div style="display:flex;align-items:center;justify-content:center;height:100%;font-size:11px;color:#475569;font-weight:700;">PHOTO</div>'
    )
    barcode_svg = _build_code128_svg_barcode(reg_no, width_px=175, height_px=38)

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
      @page {{ size: A4 portrait; margin: 12mm; }}
      body {{ font-family: "Inter", "Nirmala UI", Arial, sans-serif; background: #f1f5f9; margin: 0; padding: 18px; }}
      .card {{ width: 450px; margin: auto; border-radius: 20px; overflow: hidden; background: #fff; box-shadow: 0 20px 45px rgba(15,23,42,.16); border: 1px solid #e2e8f0; }}
      .top {{ background: linear-gradient(135deg, {dark} 0%, {primary} 60%, {accent} 100%); color: #fff; padding: 15px 18px; display: flex; align-items: center; gap: 12px; }}
      .logo-wrap {{ background: rgba(255,255,255,.96); border-radius: 12px; padding: 4px; display: flex; align-items: center; justify-content: center; }}
      .logo-wrap img {{ width: 42px !important; height: 42px !important; }}
      .tag {{ font-size: 10px; letter-spacing: 1.2px; text-transform: uppercase; opacity: .92; font-weight: 700; }}
      .org {{ font-size: 12.5px; font-weight: 800; line-height: 1.25; margin-top: 2px; }}
      .body {{ padding: 16px 18px; display: flex; gap: 14px; align-items: center; }}
      .avatar {{ width: 92px; height: 112px; border-radius: 14px; overflow: hidden; border: 2px solid {primary}; background: {soft}; flex-shrink: 0; }}
      .info {{ flex: 1; min-width: 0; }}
      .reg {{ display: inline-block; background: {soft}; color: {dark}; font-weight: 800; font-size: 12px; padding: 4px 10px; border-radius: 999px; margin-bottom: 6px; }}
      .name {{ font-size: 17.5px; font-weight: 800; color: #0f172a; margin: 0 0 4px 0; }}
      .meta {{ font-size: 12px; color: #475569; line-height: 1.55; }}
      .foot {{ background: #f8fafc; border-top: 1px dashed #cbd5e1; padding: 11px 18px; display: flex; justify-content: space-between; align-items: center; gap: 10px; }}
      .bc-wrap {{ text-align: right; }}
      .bc-lbl {{ font-size: 10px; font-weight: 800; color: #0f172a; letter-spacing: 1px; margin-top: 2px; }}
    </style></head><body>
      <div class="card">
        <div class="top">
          <div class="logo-wrap">{logo_html}</div>
          <div>
            <div class="tag">AssessDesk Verified Barcode Pass</div>
            <div class="org">{_esc(heading)}</div>
          </div>
        </div>
        <div class="body">
          <div class="avatar">{photo_el}</div>
          <div class="info">
            <div class="reg">ID: {_esc(reg_no)}</div>
            <div class="name">{_esc(name)}</div>
            <div class="meta">
              <b>Course:</b> {_esc(course)}<br>
              <b>Mobile:</b> {_esc(mobile)}<br>
              <b>Comm / Dist:</b> {_esc(community)} &bull; {_esc(district)}
            </div>
          </div>
        </div>
        <div class="foot">
          <div style="font-size:11px;color:#64748b;">Valid for Study Circle &amp; OMR Hall<br><b>Issued:</b> {datetime.now().strftime('%d-%m-%Y')}</div>
          <div class="bc-wrap">
            {barcode_svg}
            <div class="bc-lbl">{_esc(reg_no)}</div>
          </div>
        </div>
      </div>
    </body></html>"""

# ==========================================================
# Google Drive Backup, Restore & Gemini OCR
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

def post_payload_to_gdrive_webhook(payload_dict, timeout=20):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"
    body = dict(payload_dict)
    body["folder_id"] = folder_id
    try:
        req = urllib.request.Request(webhook_url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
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
            return (False, resp_text[:300]) if ("error" in resp_text.lower() or "exception" in resp_text.lower()) else (True, "Synced")
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"

def sync_test_to_gdrive(test_id, test_name, exam_date, records):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"
    index_str = open(TESTS_INDEX_FILE, "r", encoding="utf-8").read() if os.path.exists(TESTS_INDEX_FILE) else ""
    hist_str = json.dumps(records, indent=2, ensure_ascii=False)
    csv_str = ""
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in test_name)
    if records:
        df_exp = pd.DataFrame(records)
        if exam_date:
            df_exp["Exam Date"] = exam_date
        df_exp = df_exp.sort_values(by=["Total Marks", "Correct"], ascending=[False, False]).reset_index(drop=True)
        df_exp.insert(0, "Rank", df_exp.index + 1)
        cols = ["Rank", "Reg No", "Candidate Name", *(["Exam Date"] if exam_date else []), "Mobile No", "Date of Birth", "Gender", "Community", "PSTM", "Total Questions", "Correct", "Wrong", "Double Shaded", "Total Incorrect", "Option E", "Unanswered", "Total Marks", "Scanned Time"]
        csv_str = df_exp[[c for c in cols if c in df_exp.columns]].to_csv(index=False)
    return post_payload_to_gdrive_webhook({"index_json": index_str, "history_filename": f"backup_{test_id}_history.json", "history_json": hist_str, "csv_filename": f"{safe_name}_Results.csv", "csv_text": csv_str})

def restore_test_from_gdrive(test_id, history_file, timeout=20):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id:
        return False, cfg_err or "Webhook not configured"
    restore_url = f"{webhook_url}{'&' if '?' in webhook_url else '?'}{urlencode({'action': 'restore', 'folder_id': folder_id, 'filename': f'backup_{test_id}_history.json'})}"
    try:
        with urllib.request.urlopen(urllib.request.Request(restore_url, method="GET"), timeout=timeout) as resp:
            parsed = json.loads(resp.read().decode("utf-8", errors="replace").strip())
        if isinstance(parsed, dict) and parsed.get("ok") and isinstance(parsed.get("records"), list):
            with open(history_file, "w", encoding="utf-8") as f:
                json.dump(parsed["records"], f, indent=2, ensure_ascii=False)
            return True, f"Google Drive-லிருந்து {len(parsed['records'])} பதிவுகள் Restore செய்யப்பட்டன."
        return False, str(parsed.get("error") if isinstance(parsed, dict) else "Backup கோப்பு காணப்படவில்லை.")
    except Exception as e:
        return False, f"Restore பிழை: {type(e).__name__}: {e}"

def get_gemini_api_key():
    try:
        return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception:
        return ""

def recognize_handwritten_name_with_gemini(name_strip_img, timeout=18):
    api_key = get_gemini_api_key()
    if not api_key or name_strip_img is None or name_strip_img.size == 0:
        return ""
    h, w = name_strip_img.shape[:2]
    crop = name_strip_img[int(h * 0.30):h, 0:w]
    ok_enc, enc_buf = cv2.imencode(".jpg", crop if crop.size > 0 else name_strip_img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok_enc:
        return ""
    payload = {
        "contents": [{"parts": [
            {"text": "Read the handwritten candidate name in this OMR box image. Return ONLY the name in UPPERCASE (or Tamil script), no extra words. If blank, return empty string."},
            {"inline_data": {"mime_type": "image/jpeg", "data": base64.b64encode(enc_buf.tobytes()).decode("utf-8")}}
        ]}],
        "generationConfig": {"temperature": 0.1, "maxOutputTokens": 40}
    }
    raw_bytes = json.dumps(payload).encode("utf-8")
    for model_name in ["gemini-2.5-flash", "gemini-2.0-flash"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={quote(api_key)}"
            with urllib.request.urlopen(urllib.request.Request(url, data=raw_bytes, headers={"Content-Type": "application/json"}, method="POST"), timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8", errors="replace"))
            cands = data.get("candidates") or []
            if cands:
                txt = "".join(str(p.get("text", "")) for p in ((cands[0].get("content") or {}).get("parts") or [])).strip().strip('"').strip("'").strip()
                if txt and txt.upper() not in ("NONE", "N/A", "BLANK", "EMPTY", "NULL"):
                    return (txt.upper() if txt.isascii() else txt)[:60]
        except Exception:
            continue
    return ""

# ==========================================================
# Hero Banner & Top-Level Switcher
# ==========================================================
_enr_url, _ = get_enrollment_webhook_config()
_gd_url, _gd_fid, _ = get_gdrive_webhook_config()
_gem_key = get_gemini_api_key()

st.markdown(f"""
<div class="ad-hero">
  <div class="ad-title">AssessDesk</div>
  <div class="ad-sub">Student Enrollment &amp; Barcode ID Cards &bull; Printable A4 Forms &bull; OMR Suite</div>
  <div class="ad-pills">
    <span class="ad-pill {'ad-pill-on' if _enr_url else ''}">📋 Enrollment Auto-Sync: {'ON' if _enr_url else 'Offline/CSV'}</span>
    <span class="ad-pill {'ad-pill-on' if (_gd_url and _gd_fid) else ''}">☁️ Drive Backup: {'ON' if (_gd_url and _gd_fid) else 'OFF'}</span>
    <span class="ad-pill {'ad-pill-on' if _gem_key else ''}">✨ AI Name Reader: {'Active' if _gem_key else 'OFF'}</span>
  </div>
</div>
""", unsafe_allow_html=True)

app_mode = st.radio(
    "AssessDesk Module",
    options=["enrollment", "test"],
    format_func=lambda m: "📝 Enrollment (ID Cards & A4 Forms)" if m == "enrollment" else "🧪 Test (OMR Scanner & Generator)",
    horizontal=True,
    label_visibility="collapsed"
)

def load_tests_index():
    if os.path.exists(TESTS_INDEX_FILE):
        try:
            tests = json.load(open(TESTS_INDEX_FILE, "r", encoding="utf-8"))
            if tests:
                return tests
        except Exception:
            pass
    default_test = [{"id": "exam_test_1", "name": "Mock Test 1", "exam_date": ""}]
    json.dump(default_test, open(TESTS_INDEX_FILE, "w", encoding="utf-8"), indent=2)
    os.makedirs(os.path.join(TESTS_ROOT, "exam_test_1"), exist_ok=True)
    return default_test

def get_test_paths(test_id):
    d = os.path.join(TESTS_ROOT, test_id)
    os.makedirs(d, exist_ok=True)
    return d, os.path.join(d, "history.json"), os.path.join(d, "answer_key.csv"), os.path.join(d, "candidates.csv"), os.path.join(d, "layout.json")

if app_mode == "enrollment":
    st.session_state.setdefault("enrolled_df", pd.DataFrame())
    with st.sidebar:
        st.header("Enrollment Settings")
        reg_prefix = st.text_input("Registration Prefix", value="CBD2027")
        start_num = st.number_input("Start Number", min_value=1, value=1, step=1)
        form_heading = st.text_input("Printable Form Heading", value="DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, COIMBATORE")
        if st.button("🔄 Sync Now from Google Form", type="primary", use_container_width=True):
            with st.spinner("Syncing..."):
                df_sync, msg = fetch_enrollment_records_from_webhook()
                if df_sync is not None:
                    st.session_state.enrolled_df = df_sync
                    st.success(msg)
                else:
                    st.error(msg)
        enr_csv = st.file_uploader("Upload Google Sheet CSV", type=["csv"])
        if enr_csv is not None:
            st.session_state.enrolled_df = pd.read_csv(enr_csv, dtype=str).fillna("")

    df_enr = st.session_state.enrolled_df.copy()
    total_enrolled = len(df_enr)
    next_reg_no = f"{reg_prefix}{int(start_num) + total_enrolled:04d}"

    c1, c2, c3 = st.columns(3)
    c1.markdown(f"<div class='ad-card'><div class='ad-card-lbl'>TOTAL ENROLLED</div><div class='ad-card-val'>{total_enrolled}</div><div class='ad-card-sub'>Google Form Sync</div></div>", unsafe_allow_html=True)
    c2.markdown(f"<div class='ad-card'><div class='ad-card-lbl'>NEXT REG NO</div><div class='ad-card-val'>{next_reg_no}</div><div class='ad-card-sub'>{reg_prefix}{int(start_num):04d}+</div></div>", unsafe_allow_html=True)
    c3.markdown("<div class='ad-card'><div class='ad-card-lbl'>ID &amp; FORM</div><div class='ad-card-val'>Code128 + A4</div><div class='ad-card-sub'>Logo + Photo + Signature</div></div>", unsafe_allow_html=True)

    if total_enrolled == 0:
        st.info("Sidebar-ல் **Sync Now from Google Form** அழுத்தவும் அல்லது CSV Upload செய்யவும்.")
    else:
        if "Study_Circle_Reg_No" not in df_enr.columns:
            df_enr.insert(0, "Study_Circle_Reg_No", [f"{reg_prefix}{int(start_num) + i:04d}" for i in range(total_enrolled)])
        search_q = st.text_input("🔎 Search Student (Name / Reg No / Mobile)")
        view_enr = df_enr[df_enr.apply(lambda r: search_q.strip().lower() in " ".join(r.astype(str)).lower(), axis=1)] if search_q.strip() else df_enr
        st.dataframe(view_enr, use_container_width=True, height=260)

        s_col, t_col = st.columns([2.2, 1])
        sel_reg = s_col.selectbox("Select Student", view_enr["Study_Circle_Reg_No"].tolist())
        theme = t_col.selectbox("Card Theme", ["aurora", "emerald", "royal"], format_func=str.title)
        sel_row = view_enr[view_enr["Study_Circle_Reg_No"] == sel_reg].iloc[0].to_dict()

        id_html = build_trendy_id_card_html(form_heading, sel_reg, sel_row, theme=theme)
        form_html = build_printable_enrollment_form_html(form_heading, sel_reg, sel_row)

        t1, t2, t3 = st.tabs(["🪪 Instant ID Card (Barcode)", "🖨️ Printable A4 Form", "📦 Batch ID Cards"])
        with t1:
            components.html(id_html, height=345, scrolling=False)
            st.download_button("⬇️ Download Barcode ID Card (HTML)", id_html.encode("utf-8"), f"{sel_reg}_ID_Card.html", "text/html", type="primary")
        with t2:
            st.download_button("⬇️ Download Printable A4 Form (HTML)", form_html.encode("utf-8"), f"{sel_reg}_enrollment_form.html", "text/html", type="primary")
            components.html(form_html, height=740, scrolling=True)
        with t3:
            batch_html = "".join(build_trendy_id_card_html(form_heading, r["Study_Circle_Reg_No"], r.to_dict(), theme=theme) for _, r in view_enr.head(20).iterrows())
            st.download_button("⬇️ Download Batch Barcode ID Cards (HTML)", batch_html.encode("utf-8"), "batch_barcode_id_cards.html", "text/html", type="primary")
else:
    tests = load_tests_index()
    active_test = st.selectbox("Active Test", tests, format_func=lambda t: t["name"])
    test_dir, history_file, key_file, cand_file, layout_file = get_test_paths(active_test["id"])
    st.info(f"Active Test: **{active_test['name']}** — OMR Scanner & Generator ready.")
