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


def build_printable_enrollment_form_html(heading, reg_no, row_dict):
    rows_html = []
    for k, v in row_dict.items():
        ks = str(k).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        vs = str(v).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        rows_html.append(
            f"<tr><td style='font-weight:700;width:36%;padding:7px 9px;border:1px solid #cbd5e1;background:#f8fafc;'>{ks}</td>"
            f"<td style='padding:7px 9px;border:1px solid #cbd5e1;'>{vs}</td></tr>"
        )
    safe_heading = str(heading).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return f"""<!DOCTYPE html>
<html lang="ta">
<head>
<meta charset="UTF-8">
<title>Enrollment Form - {reg_no}</title>
<style>
  @page {{ size: A4 portrait; margin: 12mm; }}
  body {{ font-family: "Nirmala UI", Arial, sans-serif; color: #0f172a; margin: 0; padding: 12px; background: #fff; }}
  .wrap {{ max-width: 780px; margin: auto; border: 2px solid #0f172a; padding: 22px; }}
  .hdr {{ text-align: center; border-bottom: 2px solid #0f172a; padding-bottom: 10px; margin-bottom: 14px; }}
  .top-row {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; }}
  .photo {{ width: 110px; height: 130px; border: 1.5px dashed #475569; display: flex; align-items: center; justify-content: center; font-size: 11px; color: #475569; text-align: center; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  .sign-row {{ display: flex; justify-content: space-between; margin-top: 46px; font-size: 13px; }}
</style>
</head>
<body>
  <div class="wrap">
    <div class="hdr">
      <h2 style="margin:0;font-size:17px;">{safe_heading}</h2>
      <div style="margin-top:4px;font-size:12.5px;font-weight:700;">STUDENT ENROLLMENT &amp; STUDY CIRCLE REGISTRATION FORM</div>
    </div>
    <div class="top-row">
      <div>
        <div style="font-size:12px;color:#475569;">STUDY CIRCLE REGISTRATION NO</div>
        <div style="font-size:20px;font-weight:800;margin-top:2px;">{reg_no}</div>
      </div>
      <div class="photo">Affix Passport<br>Size Photo</div>
    </div>
    <table>{"".join(rows_html)}</table>
    <div class="sign-row">
      <div>___________________________<br>Candidate Signature</div>
      <div>___________________________<br>Authorized Officer Signature</div>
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
    if not
