import streamlit as st
import streamlit.components.v1 as components
import cv2
import numpy as np
import pandas as pd
import json, os, re, math, base64, shutil, hashlib, urllib.request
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
    page_title="StudyDesk",
    page_icon="📘",
    layout="wide",
    initial_sidebar_state="collapsed"
)

GLOBAL_LAYOUT_FILE = "omr_part1_layout.json"
BASE_TESTS_ROOT = "saved_tests"
os.makedirs(BASE_TESTS_ROOT, exist_ok=True)
OFFICES_CONFIG_FILE = os.path.join(BASE_TESTS_ROOT, "offices_config.json")

# ==========================================================
# Clean StudyDesk Theme (Sunset Violet & Coral — No Sidebar)
# ==========================================================
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Plus Jakarta Sans', 'Nirmala UI', sans-serif !important;
}
.stApp {
    background: linear-gradient(180deg, #fdf4ff 0%, #faf5ff 45%, #f8fafc 100%);
}
/* Hide Left Sidebar Completely */
section[data-testid="stSidebar"],
[data-testid="collapsedControl"],
button[kind="header"] {
    display: none !important;
}

/* Minimal Top Title Banner (Just StudyDesk) */
.sd-top-hero {
    background: linear-gradient(125deg, #3b0764 0%, #7e22ce 52%, #db2777 100%);
    padding: 22px 24px;
    border-radius: 20px;
    text-align: center;
    margin-bottom: 18px;
    box-shadow: 0 14px 34px rgba(126, 34, 206, 0.20);
}
.sd-top-title {
    font-size: 36px;
    font-weight: 800;
    margin: 0;
    letter-spacing: -0.5px;
    color: #ffffff;
}

/* Big Rectangular Module Boxes on Home Page */
.home-btn-wrap .stButton > button {
    height: 150px !important;
    border-radius: 20px !important;
    background: #ffffff !important;
    border: 2px solid #f3e8ff !important;
    box-shadow: 0 10px 28px rgba(126, 34, 206, 0.08) !important;
    color: #3b0764 !important;
    font-size: 24px !important;
    font-weight: 800 !important;
    transition: all 0.2s ease !important;
}
.home-btn-wrap .stButton > button:hover {
    transform: translateY(-4px) !important;
    border-color: #db2777 !important;
    background: linear-gradient(135deg, #7e22ce 0%, #db2777 100%) !important;
    color: #ffffff !important;
    box-shadow: 0 16px 34px rgba(219, 39, 119, 0.24) !important;
}
.home-btn-wrap .stButton > button:hover p {
    color: #ffffff !important;
}

/* Crisp White KPI Cards */
.ad-card {
    background: #ffffff;
    border: 1.5px solid #f3e8ff;
    border-left: 5px solid #9333ea;
    border-radius: 16px;
    padding: 15px 18px;
    box-shadow: 0 6px 20px rgba(126, 34, 206, 0.06);
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 12px;
    margin-bottom: 8px;
}
.ad-card.coral { border-left-color: #db2777; }
.ad-card.amber { border-left-color: #f59e0b; }
.ad-card-lbl { font-size: 11px; font-weight: 700; color: #64748b; text-transform: uppercase; letter-spacing: 0.7px; }
.ad-card-val { font-size: 24px; font-weight: 800; color: #3b0764; margin-top: 3px; }
.ad-card-sub { font-size: 12px; color: #64748b; margin-top: 2px; }

/* Segmented Pill Navigation */
div[role="radiogroup"] {
    background: #ffffff;
    padding: 5px;
    border-radius: 13px;
    border: 1px solid #f3e8ff;
    box-shadow: 0 3px 10px rgba(126, 34, 206, 0.05);
    gap: 6px !important;
}
div[role="radiogroup"] label {
    border-radius: 9px !important;
    padding: 6px 14px !important;
    font-weight: 600 !important;
    color: #3b0764 !important;
}
div[role="radiogroup"] label:has(input:checked) {
    background: linear-gradient(135deg, #7e22ce 0%, #db2777 100%) !important;
    color: #ffffff !important;
    box-shadow: 0 4px 12px rgba(219, 39, 119, 0.28);
}
div[role="radiogroup"] label:has(input:checked) p {
    color: #ffffff !important;
}

/* Primary Buttons, Metrics & Tabs */
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
    background: linear-gradient(135deg, #7e22ce 0%, #db2777 100%) !important;
    border: none !important;
    border-radius: 10px !important;
    font-weight: 700 !important;
    color: #ffffff !important;
    box-shadow: 0 5px 14px rgba(219, 39, 119, 0.25) !important;
}
.stButton > button, .stDownloadButton > button {
    border-radius: 10px !important;
    font-weight: 600 !important;
}
[data-testid="stMetric"] {
    background: #ffffff;
    border: 1px solid #f3e8ff;
    border-radius: 12px;
    padding: 12px 14px;
    box-shadow: 0 3px 10px rgba(126, 34, 206, 0.04);
}
.stTabs [data-baseweb="tab-list"] {
    gap: 6px;
    background: #ffffff;
    padding: 5px;
    border-radius: 12px;
    border: 1px solid #f3e8ff;
}
.stTabs [data-baseweb="tab"] {
    border-radius: 8px !important;
    font-weight: 600 !important;
    padding: 7px 14px !important;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg, #7e22ce 0%, #db2777 100%) !important;
    color: #ffffff !important;
}
</style>
""", unsafe_allow_html=True)

# ==========================================================
# Multi-Office Auth, Self-Registration & Super Admin (Mohanraj)
# ==========================================================
def get_super_admin_credentials():
    try:
        u = str(st.secrets.get("SUPER_ADMIN_USER", "Mohanraj")).strip() or "Mohanraj"
        p = str(st.secrets.get("SUPER_ADMIN_PASSWORD", "admin123")).strip() or "admin123"
        return u, p
    except Exception:
        return "Mohanraj", "admin123"

def _default_offices_dict():
    try:
        enr_u = str(st.secrets.get("ENROLLMENT_WEBHOOK_URL", "")).strip()
        enr_t = str(st.secrets.get("ENROLLMENT_WEBHOOK_TOKEN", "AD_SEC_2027")).strip()
        gd_u = str(st.secrets.get("GDRIVE_WEBHOOK_URL", "")).strip()
        gd_f = str(st.secrets.get("DRIVE_FOLDER_ID", "")).strip()
    except Exception:
        enr_u, enr_t, gd_u, gd_f = "", "AD_SEC_2027", "", ""
    return {
        "cbe_office": {
            "office_id": "cbe_office",
            "name": "DECGC Coimbatore (Main)",
            "password": "cbe123",
            "approved": True,
            "active": True,
            "registered_at": "Default",
            "reg_prefix": "CBD2027",
            "form_heading": "DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, COIMBATORE",
            "enrollment_webhook_url": enr_u,
            "enrollment_webhook_token": enr_t,
            "gdrive_webhook_url": gd_u,
            "drive_folder_id": gd_f,
            "allow_enrollment": True,
            "allow_test": True,
            "allow_delete": True,
        }
    }

def load_offices_config():
    if os.path.exists(OFFICES_CONFIG_FILE):
        try:
            with open(OFFICES_CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and data:
                for _, v in data.items():
                    v.setdefault("approved", True)
                    v.setdefault("active", True)
                return data
        except Exception:
            pass
    default_cfg = _default_offices_dict()
    save_offices_config(default_cfg)
    return default_cfg

def save_offices_config(cfg):
    with open(OFFICES_CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2, ensure_ascii=False)

def delete_office_account(office_id):
    offices_cfg = load_offices_config()
    if office_id not in offices_cfg:
        return False, "அலுவலகம் காணப்படவில்லை."
    if office_id == "cbe_office" or len(offices_cfg) <= 1:
        return False, "Main Office (cbe_office)-ஐ நீக்க முடியாது."
    del offices_cfg[office_id]
    save_offices_config(offices_cfg)
    shutil.rmtree(os.path.join(BASE_TESTS_ROOT, office_id), ignore_errors=True)
    if st.session_state.get("active_office_id") == office_id:
        st.session_state.active_office_id = next(iter(offices_cfg.keys()))
        st.session_state.enrolled_df = pd.DataFrame()
        st.session_state.enr_auto_synced = False
        st.session_state.pending_test_id = "__none__"
    return True, f"அலுவலகம் '{office_id}' வெற்றிகரமாக நீக்கப்பட்டது!"

def get_active_office_id():
    return st.session_state.get("active_office_id", "cbe_office")

def get_active_office_cfg():
    offices = load_offices_config()
    oid = get_active_office_id()
    if oid in offices:
        return offices[oid]
    first_key = next(iter(offices.keys()))
    st.session_state.active_office_id = first_key
    return offices[first_key]

def get_office_tests_root(office_id=None):
    oid = office_id or get_active_office_id()
    path = os.path.join(BASE_TESTS_ROOT, oid)
    os.makedirs(path, exist_ok=True)
    return path

def get_office_index_file(office_id=None):
    return os.path.join(get_office_tests_root(office_id), "tests_index.json")

def is_super_admin():
    return st.session_state.get("auth_role") == "super_admin"

def can_delete_scans():
    if is_super_admin():
        return True
    return bool(get_active_office_cfg().get("allow_delete", True))

# ==========================================================
# Navigation History Helpers (Back + Home + Logout)
# ==========================================================
st.session_state.setdefault("auth_logged_in", False)
st.session_state.setdefault("auth_role", "")
st.session_state.setdefault("active_office_id", "cbe_office")
st.session_state.setdefault("app_page", "home")
st.session_state.setdefault("nav_history", [])

def _current_nav_snapshot():
    return {
        "app_page": st.session_state.get("app_page", "home"),
        "test_selector": st.session_state.get("test_selector", "__none__"),
        "current_tab": st.session_state.get("current_tab", "hd_cam"),
    }

def push_nav_snapshot():
    snap = _current_nav_snapshot()
    hist = st.session_state.nav_history
    if not hist or hist[-1] != snap:
        hist.append(snap)
        if len(hist) > 20:
            hist.pop(0)

def navigate_to_page(target_page):
    push_nav_snapshot()
    st.session_state.app_page = target_page
    st.rerun()

def go_back_step():
    hist = st.session_state.nav_history
    if hist:
        prev = hist.pop()
        st.session_state.app_page = prev.get("app_page", "home")
        if prev.get("app_page") == "test":
            st.session_state.pending_test_id = prev.get("test_selector", "__none__")
            st.session_state.current_tab = prev.get("current_tab", "hd_cam")
    else:
        st.session_state.app_page = "home"
    st.rerun()

def go_home_permanent():
    st.session_state.nav_history = []
    st.session_state.app_page = "home"
    st.rerun()

def do_logout():
    for k in ["auth_logged_in", "auth_role", "active_office_id", "app_page", "nav_history", "enrolled_df", "enr_auto_synced", "test_selector"]:
        if k in st.session_state:
            del st.session_state[k]
    st.rerun()

def render_top_nav_bar(title_text, key_prefix):
    office_name = get_active_office_cfg().get("name", get_active_office_id())
    c_back, c_home, c_title, c_out = st.columns([0.75, 0.75, 3.7, 0.8])
    if c_back.button("⬅️ Back", key=f"{key_prefix}_btn_back", use_container_width=True):
        go_back_step()
    if c_home.button("🏠 Home", key=f"{key_prefix}_btn_home", use_container_width=True):
        go_home_permanent()
    c_title.markdown(
        f"<h3 style='margin:4px 0 0 6px;color:#3b0764;'>{title_text} "
        f"<span style='font-size:13px;font-weight:600;color:#9333ea;'>({office_name})</span></h3>",
        unsafe_allow_html=True
    )
    if c_out.button("🚪 Logout", key=f"{key_prefix}_btn_logout", use_container_width=True):
        do_logout()

# ==========================================================
# Pure-Python Code 128 Encoder & Decoder (for OMR)
# ==========================================================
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

def _match_code128_symbol(six_runs):
    total = float(sum(six_runs))
    if total <= 0: return None, 999.0
    norm = [r / (total / 11.0) for r in six_runs]
    best_code, best_err = None, 999.0
    for idx in range(106):
        pat = CODE128_INT_PATTERNS[idx]
        if max(abs(norm[j] - pat[j]) for j in range(6)) > 0.52: continue
        err = sum((norm[j] - pat[j]) ** 2 for j in range(6))
        if err < best_err: best_err, best_code = err, idx
    return best_code, best_err

def _verify_code128_stop(seven_runs):
    total = float(sum(seven_runs))
    if total <= 0: return False
    norm = [r / (total / 13.0) for r in seven_runs]
    return max(abs(norm[j] - CODE128_INT_PATTERNS[106][j]) for j in range(7)) <= 0.55

def _codes_to_code128_text(codes):
    if not codes or len(codes) < 3 or codes[0] not in (103, 104, 105): return ""
    if ((codes[0] + sum(pos * val for pos, val in enumerate(codes[1:-1], 1))) % 103) != codes[-1]: return ""
    mode = "A" if codes[0] == 103 else ("B" if codes[0] == 104 else "C")
    chars, shift_next = [], False
    for val in codes[1:-1]:
        if mode == "C":
            if val == 100: mode = "B"
            elif val == 101: mode = "A"
            elif 0 <= val <= 99: chars.append(f"{val:02d}")
            continue
        active_mode = ("A" if mode == "B" else "B") if shift_next else mode
        shift_next = False
        if val == 98 and mode in ("A", "B"): shift_next = True
        elif val == 99: mode = "C"
        elif val == 100: mode = "B"
        elif val == 101: mode = "A"
        elif 0 <= val <= 95:
            chars.append(chr(val + 32) if (active_mode == "B" or val <= 63) else chr(val - 64))
    return "".join(chars).strip()

def _decode_1d_profile_code128(profile_1d):
    if profile_1d is None or len(profile_1d) < 30: return ""
    up = cv2.resize(profile_1d.reshape(-1, 1).astype(np.float32), (1, len(profile_1d) * 4), interpolation=cv2.INTER_CUBIC).flatten()
    p_min, p_max = float(np.min(up)), float(np.max(up))
    if p_max - p_min < 25.0: return ""
    otsu_t, _ = cv2.threshold(np.clip(up, 0, 255).astype(np.uint8).reshape(-1, 1), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    thresholds = [float(otsu_t), p_min + 0.45 * (p_max - p_min), p_min + 0.52 * (p_max - p_min), p_min + 0.38 * (p_max - p_min)]
    for direction in (up, up[::-1]):
        for th in thresholds:
            bits = (direction < th).astype(np.uint8)
            changes = np.where(np.diff(bits) != 0)[0] + 1
            starts, ends = np.concatenate(([0], changes)), np.concatenate((changes, [len(bits)]))
            runs, vals = (ends - starts).tolist(), bits[starts].tolist()
            if vals and vals[0] == 0: runs.pop(0); vals.pop(0)
            if vals and vals[-1] == 0: runs.pop(); vals.pop()
            if len(runs) < 25 or (len(runs) - 7) % 6 != 0 or not _verify_code128_stop(runs[-7:]): continue
            codes, valid = [], True
            for i in range((len(runs) - 7) // 6):
                cv_val, _ = _match_code128_symbol(runs[6 * i: 6 * i + 6])
                if cv_val is None: valid = False; break
                codes.append(cv_val)
            if valid:
                decoded = _codes_to_code128_text(codes)
                if decoded: return decoded
    return ""

# ==========================================================
# Per-Office Enrollment Webhook, QR ID Card & A4 Form
# ==========================================================
def get_enrollment_webhook_config():
    cfg = get_active_office_cfg()
    url = str(cfg.get("enrollment_webhook_url", "")).strip()
    token = str(cfg.get("enrollment_webhook_token", "")).strip()
    if not url and get_active_office_id() == "cbe_office":
        try:
            url = str(st.secrets.get("ENROLLMENT_WEBHOOK_URL", "")).strip()
            token = str(st.secrets.get("ENROLLMENT_WEBHOOK_TOKEN", "AD_SEC_2027")).strip()
        except Exception:
            pass
    return url, token

def fetch_enrollment_records_from_webhook(timeout=25):
    url, token = get_enrollment_webhook_config()
    if not url:
        return None, "இந்த அலுவலகத்திற்கு Enrollment Webhook URL அமைக்கப்படவில்லை (Super Admin-ல் சேர்க்கவும்)."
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

def _detect_enrollment_date_series(df):
    for col in df.columns:
        cl = str(col).strip().lower()
        if any(ex in cl for ex in ("birth", "dob", "passing")): continue
        if any(k in cl for k in ("timestamp", "date", "submitted", "created", "enrolled")):
            parsed = pd.to_datetime(df[col], errors="coerce", dayfirst=True)
            if parsed.notna().any(): return col, parsed.dt.date
    return None, None

def _extract_gdrive_file_id(url_str):
    s = str(url_str or "").strip()
    for pat in (r"[?&]id=([a-zA-Z0-9_-]{15,})", r"/file/d/([a-zA-Z0-9_-]{15,})", r"/d/([a-zA-Z0-9_-]{15,})"):
        m = re.search(pat, s)
        if m: return m.group(1)
    return ""

def _resolve_photo_src(raw_val):
    s = str(raw_val or "").strip()
    if not s: return ""
    if s.startswith("data:image/"): return s
    fid = _extract_gdrive_file_id(s)
    if fid: return f"https://drive.google.com/thumbnail?id={fid}&sz=w400"
    return s if s.startswith(("http://", "https://")) else ""

def _pick_field(row_dict, keywords, exclude=()):
    for k, v in row_dict.items():
        kl = str(k).strip().lower()
        if any(ex in kl for ex in exclude): continue
        if any(kw in kl for kw in keywords):
            val = str(v or "").strip()
            if val and val.lower() != "nan": return val
    return ""

def _pick_edu_pair(row_dict, level_kws, exclude_kws=()):
    yr_val, med_val, combined_val = "", "", ""
    for k, v in row_dict.items():
        kl = str(k).strip().lower()
        val = str(v or "").strip()
        if not val or val.lower() == "nan": continue
        if any(ex in kl for ex in exclude_kws): continue
        if any(lw in kl for lw in level_kws):
            if any(yk in kl for yk in ("year", "passing", "yop", "passed")):
                if not yr_val: yr_val = val
            elif any(mk in kl for mk in ("medium", "med", "lang")):
                if not med_val: med_val = val
            else:
                if not combined_val: combined_val = val
    if combined_val and (not yr_val or not med_val):
        m_yr = re.search(r"\b(19\d{2}|20\d{2})\b", combined_val)
        if m_yr and not yr_val:
            yr_val = m_yr.group(1)
            rem = re.sub(r"\b(19\d{2}|20\d{2})\b", "", combined_val).strip(" -/,|:")
            if rem and not med_val: med_val = rem
        elif not med_val and any(w in combined_val.lower() for w in ("tamil", "english", "தமிழ்")):
            med_val = combined_val
        elif not yr_val:
            yr_val = combined_val
    return yr_val, med_val

def _calc_age_from_dob(dob_str):
    s = str(dob_str or "").strip()
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%m/%d/%Y", "%d.%m.%Y"):
        try:
            dt = datetime.strptime(s[:10], fmt)
            today = datetime.now()
            age = today.year - dt.year - ((today.month, today.day) < (dt.month, dt.day))
            if 10 <= age <= 90: return str(age)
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
                return f'<img src="data:image/png;base64,{b64_logo}" alt="TN Govt Logo" style="width:62px;height:62px;object-fit:contain;flex-shrink:0;"/>'
            except Exception:
                pass
    return '<div class="emblem">தமிழ்நாடு<br>அரசு<br><span style="font-size:6.5px;">வாய்மையே வெல்லும்</span></div>'

def build_trendy_id_card_html(heading: str, reg_no: str, row_dict: dict, theme: str = "sunset_plum") -> str:
    name = _pick_field(row_dict, ["full name", "candidate name", "student name", "name"], exclude=["father", "mother", "parent", "guardian", "course", "centre"]) or "CANDIDATE"
    course = _pick_field(row_dict, ["course", "exam", "coaching", "batch"]) or "TNPSC / UPSC Coaching"
    mobile = _pick_field(row_dict, ["mobile", "phone", "whatsapp", "contact"], exclude=["parent", "guardian", "father", "mother"]) or "-"
    address = _pick_field(row_dict, ["residential address", "permanent address", "communication address", "address"], exclude=["email", "e-mail", "mail"]) or "-"
    photo_src = _resolve_photo_src(row_dict.get("_photo_b64") or _pick_field(row_dict, ["photo", "passport", "picture", "image"], exclude=["sign"]))
    logo_html = _get_tn_logo_html()
    themes = {
        "sunset_plum": ("#3b0764", "#7e22ce", "#db2777", "#f3e8ff"),
        "royal_indigo": ("#1e1b4b", "#4338ca", "#6366f1", "#e0e7ff"),
        "emerald_pro": ("#064e3b", "#059669", "#10b981", "#d1fae5"),
        "ocean_sky": ("#0c4a6e", "#0369a1", "#0284c7", "#e0f2fe"),
    }
    dark, primary, accent, soft = themes.get(theme, themes["sunset_plum"])
    photo_el = f'<img src="{photo_src}" alt="Photo" style="width:100%;height:100%;object-fit:cover;" referrerpolicy="no-referrer"/>' if photo_src else '<div style="display:flex;align-items:center;justify-content:center;height:100%;font-size:11px;color:#475569;font-weight:700;">PHOTO</div>'
    qr_url = f"https://api.qrserver.com/v1/create-qr-code/?size=120x120&margin=4&data={quote(f'STUDYDESK|{reg_no}|{name}|{mobile}|{course}')}"

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
      @page {{ size: A4 portrait; margin: 12mm; }}
      body {{ font-family: "Plus Jakarta Sans", "Nirmala UI", Arial, sans-serif; background: #fdf4ff; margin: 0; padding: 10px; }}
      .card {{ width: 100%; max-width: 470px; margin: auto; border-radius: 20px; overflow: hidden; background: #fff; box-shadow: 0 18px 40px rgba(126,34,206,.15); border: 1px solid #f3e8ff; }}
      .top {{ background: linear-gradient(135deg, {dark} 0%, {primary} 55%, {accent} 100%); color: #fff; padding: 14px 18px; display: flex; align-items: center; gap: 12px; }}
      .logo-wrap {{ background: rgba(255,255,255,.96); border-radius: 12px; padding: 4px; display: flex; align-items: center; justify-content: center; flex-shrink: 0; }}
      .logo-wrap img {{ width: 42px !important; height: 42px !important; }}
      .org {{ font-size: 13px; font-weight: 800; line-height: 1.3; }}
      .sub-org {{ font-size: 11px; font-weight: 700; letter-spacing: 0.5px; opacity: 0.92; margin-top: 3px; text-transform: uppercase; }}
      .body {{ padding: 16px 18px; display: flex; gap: 14px; align-items: flex-start; }}
      .avatar {{ width: 92px; height: 112px; border-radius: 14px; overflow: hidden; border: 2px solid {primary}; background: {soft}; flex-shrink: 0; }}
      .info {{ flex: 1; min-width: 0; }}
      .reg {{ display: inline-block; background: {soft}; color: {dark}; font-weight: 800; font-size: 12px; padding: 4px 10px; border-radius: 999px; margin-bottom: 6px; }}
      .name {{ font-size: 17.5px; font-weight: 800; color: #0f172a; margin: 0 0 4px 0; }}
      .meta {{ font-size: 12px; color: #475569; line-height: 1.5; word-wrap: break-word; }}
      .foot {{ background: #faf5ff; border-top: 1px dashed #d8b4fe; padding: 12px 16px; display: flex; justify-content: space-between; align-items: flex-end; gap: 10px; }}
      .valid-box {{ font-size: 11px; color: #475569; line-height: 1.45; }}
      .sign-box {{ text-align: center; font-size: 10.5px; font-weight: 700; color: #0f172a; padding-top: 28px; border-top: 1px solid #94a3b8; min-width: 135px; }}
      .qr-box {{ text-align: center; flex-shrink: 0; }}
      .qr-img {{ width: 62px; height: 62px; border-radius: 10px; border: 1px solid #d8b4fe; padding: 2px; background: #fff; display: block; margin: auto; }}
      .qr-lbl {{ font-size: 9.5px; font-weight: 800; color: #0f172a; letter-spacing: 0.6px; margin-top: 2px; }}
    </style></head><body>
      <div class="card">
        <div class="top"><div class="logo-wrap">{logo_html}</div><div><div class="org">{_esc(heading)}</div><div class="sub-org">Study Circle Student ID Card</div></div></div>
        <div class="body"><div class="avatar">{photo_el}</div><div class="info"><div class="reg">ID: {_esc(reg_no)}</div><div class="name">{_esc(name)}</div><div class="meta"><b>Course:</b> {_esc(course)}<br><b>Mobile:</b> {_esc(mobile)}<br><b>Address:</b> {_esc(address)}</div></div></div>
        <div class="foot"><div class="valid-box">Valid for Study Circle<br><b>Issued:</b> {datetime.now().strftime('%d-%m-%Y')}</div><div class="sign-box">Signature of D.E.O / A.D / D.D</div><div class="qr-box"><img class="qr-img" src="{qr_url}" alt="QR Code" referrerpolicy="no-referrer"/><div class="qr-lbl">{_esc(reg_no)}</div></div></div>
      </div>
    </body></html>"""

def build_printable_enrollment_form_html(heading, reg_no, row_dict):
    course_name = _pick_field(row_dict, ["course", "exam", "coaching", "batch"])
    full_name = _pick_field(row_dict, ["full name", "candidate name", "student name", "name"], exclude=["father", "mother", "parent", "guardian", "course", "centre"])
    gender = _pick_field(row_dict, ["gender", "sex"])
    dob = _pick_field(row_dict, ["date of birth", "dob", "birth"])
    age = _pick_field(row_dict, ["age"]) or _calc_age_from_dob(dob)
    mobile = _pick_field(row_dict, ["mobile", "phone", "whatsapp", "contact"], exclude=["parent", "guardian", "father", "mother"])
    community = _pick_field(row_dict, ["community", "caste", "category"]).upper()
    email = _pick_field(row_dict, ["email", "e-mail", "mail"])
    address = _pick_field(row_dict, ["residential address", "permanent address", "communication address", "address"], exclude=["email", "e-mail", "mail"])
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
    sslc_yr, sslc_med = _pick_edu_pair(row_dict, ["sslc", "10th", "10 th", "x std"])
    hsc_yr, hsc_med = _pick_edu_pair(row_dict, ["hsc", "12th", "12 th", "xii", "higher secondary"])
    ug_yr, ug_med = _pick_edu_pair(row_dict, ["graduate", "ug", "u.g", "degree", "b.a", "b.sc", "b.com"], exclude_kws=["post", "pg", "p.g"])
    pg_yr, pg_med = _pick_edu_pair(row_dict, ["post graduate", "postgraduate", "pg", "p.g", "m.a", "m.sc", "m.com"])
    prof_yr, prof_med = _pick_edu_pair(row_dict, ["professional", "b.e", "b.tech", "mbbs", "ph.d", "diploma", "engineering"])

    comm_html = "".join(f"<span style='margin-right:10px;'>{'&#9745;' if community == c else '&#9744;'} {c}</span>" for c in ["OC", "BC", "BCM", "MBC", "SC", "SCA", "ST"])
    g_low = gender.lower()
    gender_html = " / ".join(f"<b style='border:1px solid #000;padding:1px 5px;border-radius:3px;'>{g}</b>" if (g_low and (g_low == g.lower() or g_low.startswith(g.lower()[0]))) else g for g in ["Male", "Female", "Transgender"])
    photo_html = f'<img src="{photo_src}" alt="Photo" style="width:100%;height:100%;object-fit:cover;display:block;" referrerpolicy="no-referrer"/>' if photo_src else '<div style="font-size:11px;color:#334155;text-align:center;padding:8px;">Paste a recent<br>photograph</div>'
    sign_html = f'<img src="{sign_src}" alt="Signature" style="max-height:38px;max-width:150px;object-fit:contain;display:block;margin:0 auto 2px auto;" referrerpolicy="no-referrer"/>' if sign_src else '<div style="height:34px;"></div>'
    safe_heading = _esc(heading or "STUDYDESK")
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
# Per-Office Google Drive Backup & Restore + Gemini OCR
# ==========================================================
def get_gdrive_webhook_config():
    cfg = get_active_office_cfg()
    webhook_url = str(cfg.get("gdrive_webhook_url", "")).strip()
    folder_id = str(cfg.get("drive_folder_id", "")).strip()
    if (not webhook_url or not folder_id) and get_active_office_id() == "cbe_office":
        try:
            webhook_url = webhook_url or str(st.secrets.get("GDRIVE_WEBHOOK_URL", "")).strip()
            folder_id = folder_id or str(st.secrets.get("DRIVE_FOLDER_ID", "")).strip()
        except Exception:
            pass
    if not webhook_url or not folder_id:
        return "", "", "Google Drive Webhook / Folder ID அமைக்கப்படவில்லை."
    return webhook_url, folder_id, ""

def post_payload_to_gdrive_webhook(payload_dict, timeout=20):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id: return False, cfg_err or "Webhook not configured"
    body = dict(payload_dict); body["folder_id"] = folder_id
    try:
        req = urllib.request.Request(webhook_url, data=json.dumps(body, ensure_ascii=False).encode("utf-8"), headers={"Content-Type": "application/json; charset=utf-8"}, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp_text = resp.read().decode("utf-8", errors="replace").strip()
        if not resp_text: return True, "Synced"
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
    if not webhook_url or not folder_id: return False, cfg_err or "Webhook not configured"
    idx_file = get_office_index_file()
    index_str = open(idx_file, "r", encoding="utf-8").read() if os.path.exists(idx_file) else ""
    hist_str = json.dumps(records, indent=2, ensure_ascii=False)
    csv_str = ""
    safe_name = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in test_name)
    if records:
        df_exp = pd.DataFrame(records)
        if exam_date: df_exp["Exam Date"] = exam_date
        df_exp = df_exp.sort_values(by=["Total Marks", "Correct"], ascending=[False, False]).reset_index(drop=True)
        df_exp.insert(0, "Rank", df_exp.index + 1)
        cols = ["Rank", "Reg No", "Candidate Name", *(["Exam Date"] if exam_date else []), "Mobile No", "Date of Birth", "Gender", "Community", "PSTM", "Total Questions", "Correct", "Invalid / Grace", "Wrong", "Double Shaded", "Total Incorrect", "Option E", "Unanswered", "Total Marks", "Scanned Time"]
        csv_str = df_exp[[c for c in cols if c in df_exp.columns]].to_csv(index=False)
    return post_payload_to_gdrive_webhook({"index_json": index_str, "history_filename": f"backup_{get_active_office_id()}_{test_id}_history.json", "history_json": hist_str, "csv_filename": f"{safe_name}_Results.csv", "csv_text": csv_str})

def restore_test_from_gdrive(test_id, history_file, timeout=20):
    webhook_url, folder_id, cfg_err = get_gdrive_webhook_config()
    if not webhook_url or not folder_id: return False, cfg_err or "Webhook not configured"
    for fname in (f"backup_{get_active_office_id()}_{test_id}_history.json", f"backup_{test_id}_history.json"):
        restore_url = f"{webhook_url}{'&' if '?' in webhook_url else '?'}{urlencode({'action': 'restore', 'folder_id': folder_id, 'filename': fname})}"
        try:
            with urllib.request.urlopen(urllib.request.Request(restore_url, method="GET"), timeout=timeout) as resp:
                parsed = json.loads(resp.read().decode("utf-8", errors="replace").strip())
            if isinstance(parsed, dict) and parsed.get("ok") and isinstance(parsed.get("records"), list):
                with open(history_file, "w", encoding="utf-8") as f:
                    json.dump(parsed["records"], f, indent=2, ensure_ascii=False)
                return True, f"Google Drive-லிருந்து {len(parsed['records'])} பதிவுகள் Restore செய்யப்பட்டன."
        except Exception:
            continue
    return False, "Backup கோப்பு காணப்படவில்லை."

def get_gemini_api_key():
    try: return str(st.secrets.get("GEMINI_API_KEY", "")).strip()
    except Exception: return ""

def recognize_handwritten_name_with_gemini(name_strip_img, timeout=18):
    api_key = get_gemini_api_key()
    if not api_key or name_strip_img is None or name_strip_img.size == 0: return ""
    h, w = name_strip_img.shape[:2]
    crop = name_strip_img[int(h * 0.30):h, 0:w]
    ok_enc, enc_buf = cv2.imencode(".jpg", crop if crop.size > 0 else name_strip_img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    if not ok_enc: return ""
    payload = {
        "contents": [{"parts": [
            {"text": "Read the handwritten candidate name in this OMR box image. Return ONLY the name in UPPERCASE (or exact Tamil script), no extra words. If blank, return empty string."},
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
# OMR Geometry Constants & SVG Sheet Generator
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

def _svg_rect(buf, x, y, w, h, stroke="#E00070", fill="none", sw=0.32):
    buf.append(f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" stroke="{stroke}" fill="{fill}" stroke-width="{sw}"/>')

def _svg_line(buf, x1, y1, x2, y2, stroke="#E00070", sw=0.32, dash=""):
    d_attr = f' stroke-dasharray="{dash}"' if dash else ""
    buf.append(f'<line x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}" stroke="{stroke}" stroke-width="{sw}"{d_attr}/>')

def _svg_text(buf, x, y, content, size=2.3, color="#E00070", anchor="start", bold=False, rotate=0):
    rot = f' transform="rotate({rotate} {x:.2f} {y:.2f})"' if rotate else ""
    buf.append(f'<text x="{x:.2f}" y="{y:.2f}" font-size="{size:.2f}" fill="{color}" text-anchor="{anchor}" font-weight="{"bold" if bold else "normal"}"{rot}>{_esc(content)}</text>')

def _svg_capsule(buf, cx, cy, label, w=CAPSULE_W, h=CAPSULE_H, stroke="#E00070", font_scale=1.36):
    r = h / 2.0
    buf.append(f'<rect x="{cx - w/2:.2f}" y="{cy - h/2:.2f}" width="{w:.2f}" height="{h:.2f}" rx="{r:.2f}" ry="{r:.2f}" stroke="{stroke}" fill="#FFFFFF" stroke-width="0.26"/>')
    if label:
        buf.append(f'<text x="{cx:.2f}" y="{cy + r * 0.44:.2f}" font-size="{r * font_scale:.2f}" fill="{stroke}" text-anchor="middle" font-weight="bold">{label}</text>')

def _render_tn_govt_emblem(buf, cx, cy, r=5.6, color="#E00070"):
    buf.append(f'<g transform="translate({cx:.2f},{cy:.2f})">')
    buf.append(f'<circle cx="0" cy="0" r="{r:.2f}" stroke="{color}" fill="#FFFFFF" stroke-width="0.40"/><circle cx="0" cy="0" r="{r-0.92:.2f}" stroke="{color}" fill="none" stroke-width="0.22"/>')
    buf.append(f'<text x="0" y="{-r+1.50:.2f}" font-size="0.85" fill="{color}" text-anchor="middle" font-weight="bold">தமிழ்நாடு அரசு</text>')
    for tx, ty, tw, th in [(-1.30,-2.75,2.60,.46),(-1.55,-2.24,3.10,.50),(-1.80,-1.69,3.60,.53),(-2.05,-1.11,4.10,.56),(-2.30,-.50,4.60,.60),(-2.55,.14,5.10,.70)]:
        buf.append(f'<rect x="{tx:.2f}" y="{ty:.2f}" width="{tw:.2f}" height="{th:.2f}" stroke="{color}" fill="none" stroke-width="0.24"/>')
    buf.append(f'<text x="0" y="{r-0.82:.2f}" font-size="0.80" fill="{color}" text-anchor="middle" font-weight="bold">வாய்மையே வெல்லும்</text></g>')

def _render_vertical_barcode_svg(buf, payload, accent_color, human_label=""):
    _svg_rect(buf, BARCODE_BOX_X, BARCODE_BOX_Y, BARCODE_BOX_W, BARCODE_BOX_H, stroke=accent_color, fill="#FFFFFF", sw=0.4)
    _svg_line(buf, BARCODE_BOX_X, BARCODE_BOX_Y + 4.5, BARCODE_BOX_X + BARCODE_BOX_W, BARCODE_BOX_Y + 4.5, stroke=accent_color, sw=0.32)
    _svg_text(buf, BARCODE_BOX_X + BARCODE_BOX_W / 2, BARCODE_BOX_Y + 3.2, "ID BARCODE", size=1.80, color=accent_color, anchor="middle", bold=True)
    widths = encode_code128b_bars(payload)
    module_h, cur_y = BARS_H / float(sum(widths)), BARS_Y
    for idx, mod_w in enumerate(widths):
        seg_h = mod_w * module_h
        if idx % 2 == 0:
            buf.append(f'<rect x="{BARS_X:.2f}" y="{cur_y:.3f}" width="{BARS_W:.2f}" height="{seg_h + 0.015:.3f}" fill="#000000"/>')
        cur_y += seg_h
    if human_label:
        _svg_text(buf, BARCODE_BOX_X + 18.6, BARCODE_BOX_Y + BARCODE_BOX_H - 4.0, human_label[:16], size=1.95, color=BLACK, anchor="start", bold=True, rotate=-90)

def build_omr_base_layout_and_svg(total_questions=200, centre_title="District Employment and Career Guidance Centre, Coimbatore - 29", exam_subtitle="OMR ANSWER SHEET / விடைத்தாள்", accent_color="#E00070", alt_row_color="#FCE8F0"):
    total_q = max(1, min(200, int(total_questions)))
    layout_data = {
        "shape": "capsule", "mode": "compact_barcode_omr", "total_questions": total_q, "has_barcode": True, "id_strip_rotate": False,
        "page_mm": [PAGE_W, PAGE_H], "markers_mm": MARKERS, "warp_width_mm": WARP_W_MM, "warp_height_mm": WARP_H_MM,
        "bubble_w_mm": CAPSULE_W, "bubble_h_mm": CAPSULE_H, "digit_w_mm": DIGIT_BUBBLE_W, "digit_h_mm": DIGIT_BUBBLE_H,
        "pstm_w_mm": PSTM_W, "pstm_h_mm": PSTM_H, "gender_w_mm": GENDER_W, "gender_h_mm": GENDER_H, "community_w_mm": COMM_W, "community_h_mm": COMM_H,
        "barcode_box_mm": {"x": round(BARCODE_BOX_X - MARKERS["TL"][0], 3), "y": round(BARCODE_BOX_Y - MARKERS["TL"][1], 3), "w": BARCODE_BOX_W, "h": BARCODE_BOX_H},
        "barcode_bars_mm": {"x": round(BARS_X - MARKERS["TL"][0], 3), "y": round(BARS_Y - MARKERS["TL"][1], 3), "w": BARS_W, "h": BARS_H},
        "id_strip_mm": {"x": round(NAME_BOX["x"] - MARKERS["TL"][0], 3), "y": round(NAME_BOX["y"] - MARKERS["TL"][1], 3), "w": NAME_BOX["w"], "h": NAME_PART_H},
        "pstm": {}, "mobile_digits": [], "dob_digits": [], "gender": {}, "community": {}, "questions": {}, "candidates_map": {}
    }
    base_svg = []
    for _, (mx, my) in MARKERS.items():
        _svg_rect(base_svg, mx - MARKER_SIZE / 2, my - MARKER_SIZE / 2, MARKER_SIZE, MARKER_SIZE, stroke="none", fill=BLACK)
    if os.path.exists("logo.png"):
        with open("logo.png", "rb") as lf:
            b64_logo = base64.b64encode(lf.read()).decode("utf-8")
        base_svg.append(f'<image x="18.7" y="5.6" width="11.2" height="11.2" href="data:image/png;base64,{b64_logo}"/>')
    else:
        _render_tn_govt_emblem(base_svg, cx=24.3, cy=11.2, r=5.6, color=accent_color)

    _svg_text(base_svg, 105.0, 8.7, centre_title, size=2.55, color=accent_color, anchor="middle", bold=True)
    _svg_text(base_svg, 105.0, 12.3, f"{exam_subtitle}  ({total_q} Questions)", size=2.25, color=accent_color, anchor="middle", bold=True)
    _svg_text(base_svg, 105.0, 15.5, "Use Black Ballpoint Pen Only (கருப்பு நிற பந்துமுனைப் பேனாவை மட்டுமே பயன்படுத்தவும்)", size=1.85, color=accent_color, anchor="middle", bold=True)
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
    for p_lbl, p_cx in [("Yes", 49.0), ("No", 64.0)]:
        _svg_capsule(base_svg, p_cx, pstm_top_y + 7.0, p_lbl, w=PSTM_W, h=PSTM_H, stroke=accent_color, font_scale=1.15)
        layout_data["pstm"][p_lbl] = [round(p_cx - MARKERS["TL"][0], 3), round(pstm_top_y + 7.0 - MARKERS["TL"][1], 3)]

    _svg_rect(base_svg, MOB_BOX["x"], MOB_BOX["y"], MOB_BOX["w"], MOB_BOX["h"], stroke=accent_color, sw=0.4)
    _svg_line(base_svg, MOB_BOX["x"], TOP_Y + 4.8, MOB_BOX["x"] + MOB_BOX["w"], TOP_Y + 4.8, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, MOB_BOX["x"] + MOB_BOX["w"] / 2, TOP_Y + 3.4, "MOBILE NUMBER", size=2.05, color=accent_color, anchor="middle", bold=True)
    mob_col_w, mob_start_x, write_box_y, write_box_h, grid_start_y, digit_row_step = 5.20, MOB_BOX["x"] + 3.0, TOP_Y + 5.4, 4.8, TOP_Y + 11.4, 3.42
    _svg_line(base_svg, MOB_BOX["x"], TOP_Y + 10.8, MOB_BOX["x"] + MOB_BOX["w"], TOP_Y + 10.8, stroke=accent_color, sw=0.32)
    for col_idx in range(10):
        bx = mob_start_x + col_idx * mob_col_w; cx = bx + mob_col_w / 2.0
        _svg_rect(base_svg, bx, write_box_y, mob_col_w, write_box_h, stroke=accent_color, fill="#FFFFFF", sw=0.28)
        col_coords = {}
        for digit in range(10):
            cy = grid_start_y + (digit + 0.5) * digit_row_step
            _svg_capsule(base_svg, cx, cy, str(digit), w=DIGIT_BUBBLE_W, h=DIGIT_BUBBLE_H, stroke=accent_color, font_scale=1.32)
            col_coords[str(digit)] = [round(cx - MARKERS["TL"][0], 3), round(cy - MARKERS["TL"][1], 3)]
        layout_data["mobile_digits"].append(col_coords)

    _svg_rect(base_svg, DOB_BOX["x"], DOB_BOX["y"], DOB_BOX["w"], DOB_BOX["h"], stroke=accent_color, sw=0.4)
    _svg_line(base_svg, DOB_BOX["x"], TOP_Y + 4.8, DOB_BOX["x"] + DOB_BOX["w"], TOP_Y + 4.8, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, DOB_BOX["x"] + DOB_BOX["w"] / 2, TOP_Y + 3.4, "DATE OF BIRTH (DD/MM/YYYY)", size=1.95, color=accent_color, anchor="middle", bold=True)
    _svg_line(base_svg, DOB_BOX["x"], TOP_Y + 10.8, DOB_BOX["x"] + DOB_BOX["w"], TOP_Y + 10.8, stroke=accent_color, sw=0.32)
    dob_col_w, dob_cur_x = 5.20, DOB_BOX["x"] + 3.7
    for grp_idx, count in enumerate([2, 2, 4]):
        for _ in range(count):
            cx = dob_cur_x + dob_col_w / 2.0
            _svg_rect(base_svg, dob_cur_x, write_box_y, dob_col_w, write_box_h, stroke=accent_color, fill="#FFFFFF", sw=0.28)
            col_coords = {}
            for digit in range(10):
                cy = grid_start_y + (digit + 0.5) * digit_row_step
                _svg_capsule(base_svg, cx, cy, str(digit), w=DIGIT_BUBBLE_W, h=DIGIT_BUBBLE_H, stroke=accent_color, font_scale=1.32)
                col_coords[str(digit)] = [round(cx - MARKERS["TL"][0], 3), round(cy - MARKERS["TL"][1], 3)]
            layout_data["dob_digits"].append(col_coords)
            dob_cur_x += dob_col_w
        if grp_idx < 2:
            _svg_text(base_svg, dob_cur_x + 1.25, write_box_y + 3.6, "/", size=2.3, color=accent_color, anchor="middle", bold=True)
            _svg_line(base_svg, dob_cur_x + 1.25, TOP_Y + 11.2, dob_cur_x + 1.25, TOP_Y + TOP_H - 1.0, stroke=accent_color, sw=0.25, dash="0.8,0.8")
            dob_cur_x += 2.5

    grid_x, grid_y, col_w, row_step = 18.0, 68.5, 50.0, 3.28
    rows_per_col = max(1, math.ceil(total_q / 3.0))
    grid_h = rows_per_col * row_step
    col_specs = [(grid_x, 1, min(rows_per_col, total_q)), (grid_x + col_w, rows_per_col + 1, min(2 * rows_per_col, total_q)), (grid_x + 2 * col_w, 2 * rows_per_col + 1, total_q)]
    for c_x, q_start, q_end in col_specs:
        if q_start <= q_end:
            for idx, q_num in enumerate(range(q_start, q_end + 1)):
                if q_num % 2 == 1:
                    _svg_rect(base_svg, c_x, grid_y + idx * row_step, col_w, row_step, stroke="none", fill=alt_row_color)
    _svg_rect(base_svg, grid_x, grid_y, col_w * 3, grid_h, stroke=accent_color, sw=0.4)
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
        if q_start <= q_end:
            for idx, q_num in enumerate(range(q_start, q_end + 1)):
                cy = grid_y + (idx + 0.5) * row_step
                _svg_text(base_svg, c_x + 7.2, cy + 0.72, str(q_num), size=2.10, color=accent_color, anchor="end", bold=True)
                q_bubbles = {}
                for opt_idx, opt_lbl in enumerate(OPTIONS):
                    cx = c_x + 12.5 + opt_idx * 8.4
                    _svg_capsule(base_svg, cx, cy, opt_lbl, w=CAPSULE_W, h=CAPSULE_H, stroke=accent_color)
                    q_bubbles[opt_lbl] = [round(cx - MARKERS["TL"][0], 3), round(cy - MARKERS["TL"][1], 3)]
                layout_data["questions"][str(q_num)] = q_bubbles

    _svg_rect(base_svg, COMM_BOX_X, COMM_BOX_Y, COMM_BOX_W, COMM_BOX_H, stroke=accent_color, sw=0.4)
    _svg_line(base_svg, COMM_BOX_X, COMM_BOX_Y + 5.8, COMM_BOX_X + COMM_BOX_W, COMM_BOX_Y + 5.8, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, COMM_BOX_X + COMM_BOX_W / 2, COMM_BOX_Y + 4.0, "COMMUNITY", size=2.05, color=accent_color, anchor="middle", bold=True)
    _svg_text(base_svg, COMM_BOX_X + COMM_BOX_W / 2, COMM_BOX_Y + 9.2, "(Shade One)", size=1.65, color=accent_color, anchor="middle")
    for idx, comm_lbl in enumerate(COMM_OPTIONS):
        c_cx, c_cy = COMM_BOX_X + COMM_BOX_W / 2.0, COMM_BOX_Y + 14.8 + idx * 8.2
        _svg_capsule(base_svg, c_cx, c_cy, comm_lbl, w=COMM_W, h=COMM_H, stroke=accent_color, font_scale=1.05)
        layout_data["community"][comm_lbl] = [round(c_cx - MARKERS["TL"][0], 3), round(c_cy - MARKERS["TL"][1], 3)]

    _svg_rect(base_svg, GENDER_BOX_X, GENDER_BOX_Y, GENDER_BOX_W, GENDER_BOX_H, stroke=accent_color, sw=0.4)
    _svg_line(base_svg, GENDER_BOX_X, GENDER_BOX_Y + 5.2, GENDER_BOX_X + GENDER_BOX_W, GENDER_BOX_Y + 5.2, stroke=accent_color, sw=0.35)
    _svg_text(base_svg, GENDER_BOX_X + GENDER_BOX_W / 2, GENDER_BOX_Y + 3.6, "GENDER", size=2.05, color=accent_color, anchor="middle", bold=True)
    for idx, (g_lbl, g_code) in enumerate(GENDER_OPTIONS):
        g_bx, g_cy = GENDER_BOX_X + 4.0, GENDER_BOX_Y + 9.2 + idx * 7.2
        _svg_capsule(base_svg, g_bx, g_cy, g_code, w=GENDER_W, h=GENDER_H, stroke=accent_color, font_scale=1.25)
        _svg_text(base_svg, GENDER_BOX_X + 7.2, g_cy + 0.78, g_lbl, size=2.15, color=accent_color, anchor="start", bold=True)
        layout_data["gender"][g_lbl] = [round(g_bx - MARKERS["TL"][0], 3), round(g_cy - MARKERS["TL"][1], 3)]
    return layout_data, "".join(base_svg)

def _normalize_dob_to_ddmmyyyy(dob_raw):
    s = str(dob_raw).strip()
    if not s: return ""
    sep = "-" if "-" in s else ("/" if "/" in s else "")
    if sep:
        parts = [p.strip() for p in s.split(sep)]
        if len(parts) == 3 and all(p.isdigit() for p in parts):
            if len(parts[0]) == 4: return f"{parts[2].zfill(2)}{parts[1].zfill(2)}{parts[0]}"
            if len(parts[2]) == 4: return f"{parts[0].zfill(2)}{parts[1].zfill(2)}{parts[2]}"
    return "".join(ch for ch in s if ch.isdigit())[:8]

def _render_omr_html_document(cand_list, base_svg_str, doc_title, accent_color="#E00070", is_onspot=False):
    mob_col_w, mob_start_x, write_box_y, dob_col_w = 5.20, MOB_BOX["x"] + 3.0, TOP_Y + 5.4, 5.20
    pages_html = []
    for cand in cand_list:
        page_svg = [base_svg_str]
        if is_onspot:
            _svg_text(page_svg, NAME_BOX["x"] + 2.2, TOP_Y + 8.6, f"Spot ID : {cand['reg_no']}", size=2.05, color=BLACK, bold=True)
            _svg_text(page_svg, NAME_BOX["x"] + 2.2, TOP_Y + 13.2, "Name (in CAPITAL letters):", size=1.75, color=accent_color, bold=True)
            for ly in (TOP_Y + 21.5, TOP_Y + 30.0):
                _svg_line(page_svg, NAME_BOX["x"] + 2.5, ly, NAME_BOX["x"] + NAME_BOX["w"] - 2.5, ly, stroke=accent_color, sw=0.28, dash="1.0,0.8")
        else:
            _svg_text(page_svg, NAME_BOX["x"] + 2.2, TOP_Y + 8.6, f"Reg No : {cand['reg_no']}", size=2.05, color=BLACK, bold=True)
            if cand.get("name"):
                _svg_text(page_svg, NAME_BOX["x"] + 2.5, TOP_Y + 16.5, cand["name"][:28].upper(), size=2.35, color=BLACK, bold=True)
                if len(cand["name"]) > 28:
                    _svg_text(page_svg, NAME_BOX["x"] + 2.5, TOP_Y + 23.5, cand["name"][28:56].upper(), size=2.20, color=BLACK, bold=True)
            else:
                for ly in (TOP_Y + 21.5, TOP_Y + 30.0):
                    _svg_line(page_svg, NAME_BOX["x"] + 2.5, ly, NAME_BOX["x"] + NAME_BOX["w"] - 2.5, ly, stroke=accent_color, sw=0.28, dash="1.0,0.8")
        for col_idx, ch in enumerate(cand.get("mobile", "")):
            _svg_text(page_svg, mob_start_x + col_idx * mob_col_w + mob_col_w / 2.0, write_box_y + 3.6, ch, size=2.45, color=BLACK, anchor="middle", bold=True)
        dob_x_cursor = DOB_BOX["x"] + 3.7
        for idx_d, ch in enumerate(cand.get("dob_digits", "")):
            if idx_d in (2, 4): dob_x_cursor += 2.5
            _svg_text(page_svg, dob_x_cursor + dob_col_w / 2.0, write_box_y + 3.6, ch, size=2.45, color=BLACK, anchor="middle", bold=True)
            dob_x_cursor += dob_col_w
        _render_vertical_barcode_svg(page_svg, cand["reg_no"], accent_color=accent_color, human_label=cand["reg_no"])
        pages_html.append(f'<div class="sheet"><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {PAGE_W} {PAGE_H}"><rect x="0" y="0" width="{PAGE_W}" height="{PAGE_H}" fill="#ffffff"/>{"".join(page_svg)}</svg></div>')
    return f"""<!DOCTYPE html><html lang="ta"><head><meta charset="UTF-8"><title>{doc_title}</title>
<style>@page{{size:A4 portrait;margin:0}}body{{margin:0;padding:0;background:#fff;font-family:"Nirmala UI","Latha",Arial,sans-serif}}.sheet{{width:210mm;height:297mm;page-break-after:always;break-after:page}}.sheet:last-child{{page-break-after:auto;break-after:auto}}svg{{width:210mm;height:297mm;display:block}}</style>
</head><body>{"".join(pages_html)}</body></html>"""

def get_active_layout(test_dir):
    for p in (os.path.join(test_dir, "layout.json"), GLOBAL_LAYOUT_FILE):
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f: return json.load(f)
            except Exception: pass
    default_layout, _ = build_omr_base_layout_and_svg(total_questions=200)
    try:
        with open(GLOBAL_LAYOUT_FILE, "w", encoding="utf-8") as f: json.dump(default_layout, f, indent=2)
    except Exception: pass
    return default_layout

# ==========================================================
# Per-Office Multi-Test, Candidates & History Storage
# ==========================================================
def load_tests_index(office_id=None):
    idx_file = get_office_index_file(office_id)
    if os.path.exists(idx_file):
        try:
            with open(idx_file, "r", encoding="utf-8") as f:
                tests = json.load(f)
            if isinstance(tests, list): return tests
        except Exception:
            pass
    return []

def save_tests_index(tests, sync_cloud=True):
    idx_file = get_office_index_file()
    with open(idx_file, "w", encoding="utf-8") as f:
        json.dump(tests, f, indent=2, ensure_ascii=False)
    if sync_cloud:
        try: post_payload_to_gdrive_webhook({"index_json": json.dumps(tests, indent=2, ensure_ascii=False)}, timeout=10)
        except Exception: pass

def create_new_test(test_name, exam_date=""):
    tests, clean_name = load_tests_index(), test_name.strip()
    if not clean_name: return None
    test_id = f"test_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')[:18]}"
    os.makedirs(os.path.join(get_office_tests_root(), test_id), exist_ok=True)
    tests.append({"id": test_id, "name": clean_name, "exam_date": str(exam_date or "").strip()})
    save_tests_index(tests)
    return test_id

def update_test_exam_date(test_id, new_exam_date):
    tests = load_tests_index()
    for t in tests:
        if t["id"] == test_id: t["exam_date"] = str(new_exam_date or "").strip(); break
    save_tests_index(tests)

def delete_test(test_id):
    remaining = [t for t in load_tests_index() if t["id"] != test_id]
    shutil.rmtree(os.path.join(get_office_tests_root(), test_id), ignore_errors=True)
    save_tests_index(remaining)
    return remaining[0]["id"] if remaining else "__none__"

def get_test_paths(test_id, office_id=None):
    d = os.path.join(get_office_tests_root(office_id), test_id)
    os.makedirs(d, exist_ok=True)
    return d, os.path.join(d, "history.json"), os.path.join(d, "answer_key.csv"), os.path.join(d, "candidates.csv"), os.path.join(d, "layout.json")

def parse_invalid_questions_text(raw_text):
    nums = set()
    for tok in re.split(r"[,;\s]+", str(raw_text or "").strip()):
        if tok.isdigit():
            val = int(tok)
            if 1 <= val <= 200: nums.add(val)
    return nums

def clean_10_digit_mobile(raw_val):
    s = str(raw_val or "").strip()
    if s.endswith(".0"): s = s[:-2]
    digits = "".join(ch for ch in s if ch.isdigit())
    return digits[-10:] if len(digits) >= 10 else ""

def parse_candidates_csv_file(cand_csv_path, start_reg_no=1001):
    parsed_list = []
    if not os.path.exists(cand_csv_path): return parsed_list
    try:
        df_c = pd.read_csv(cand_csv_path, dtype=str).fillna("")
        cols = [c.strip().lower() for c in df_c.columns]
        for idx, row in df_c.iterrows():
            norm = {cols[i]: str(row.iloc[i]).strip() for i in range(len(cols))}
            reg_no = next((v for k, v in norm.items() if any(w in k for w in ("reg", "roll", "application", "id")) and v), str(start_reg_no + idx))
            name = next((v for k, v in norm.items() if "name" in k and not any(x in k for x in ("father", "mother", "centre")) and v), "")
            mobile = clean_10_digit_mobile(next((v for k, v in norm.items() if any(w in k for w in ("mobile", "phone", "whatsapp", "contact")) and v), ""))
            dob_raw = next((v for k, v in norm.items() if any(w in k for w in ("dob", "birth")) and v), "")
            dob_digits = _normalize_dob_to_ddmmyyyy(dob_raw)
            dob_fmt = f"{dob_digits[0:2]}/{dob_digits[2:4]}/{dob_digits[4:8]}" if len(dob_digits) == 8 else dob_raw
            gender_raw = next((v for k, v in norm.items() if any(w in k for w in ("gender", "sex")) and v), "").capitalize()
            comm = next((v for k, v in norm.items() if any(w in k for w in ("community", "caste", "category")) and v), "").upper()
            pstm_raw = next((v for k, v in norm.items() if any(w in k for w in ("pstm", "tamil medium")) and v), "").capitalize()
            if name or mobile or reg_no:
                parsed_list.append({"reg_no": reg_no, "name": name.upper(), "mobile": mobile, "dob_digits": dob_digits, "dob": dob_fmt, "gender": gender_raw if gender_raw in ("Male", "Female", "Others") else "", "community": comm, "pstm": pstm_raw if pstm_raw in ("Yes", "No") else ""})
    except Exception: pass
    return parsed_list

def build_candidates_lookup(active_layout, cand_csv_path):
    lookup = dict(active_layout.get("candidates_map", {}))
    for item in parse_candidates_csv_file(cand_csv_path):
        lookup[item["reg_no"]] = {k: item[k] for k in ("name", "mobile", "dob", "gender", "community", "pstm")}
    return lookup

def lookup_name_by_mobile(mobile_str, candidates_lookup):
    m10 = clean_10_digit_mobile(mobile_str)
    if not m10 or not candidates_lookup: return ""
    for _, info in candidates_lookup.items():
        if clean_10_digit_mobile(info.get("mobile", "")) == m10 and str(info.get("name", "")).strip():
            return str(info["name"]).strip().upper()
    return ""

def load_history(history_file):
    if os.path.exists(history_file):
        try:
            with open(history_file, "r", encoding="utf-8") as f: return json.load(f)
        except Exception: return []
    return []

def save_history(history_file, records, test_id="", test_name="", exam_date=""):
    with open(history_file, "w", encoding="utf-8") as f: json.dump(records, f, indent=2, ensure_ascii=False)
    if test_id:
        try: sync_test_to_gdrive(test_id, test_name or test_id, exam_date, records)
        except Exception: pass

def reevaluate_saved_scans_with_new_key(test_dir, history_file, new_answer_key, marks_per_q=1.5, invalid_questions=None, test_id="", test_name="", exam_date=""):
    """Re-evaluate all already-scanned OMR sheets using their saved audit CSVs & the new Answer Key."""
    if not new_answer_key:
        return 0
    records = load_history(history_file)
    if not records:
        return 0
    inv_set = set(invalid_questions or [])
    updated_count = 0
    for rec in records:
        audit_name = rec.get("audit_file", "")
        audit_path = os.path.join(test_dir, audit_name) if audit_name else ""
        if not audit_path or not os.path.exists(audit_path):
            continue
        try:
            df_aud = pd.read_csv(audit_path, dtype=str).fillna("")
            correct_cnt = invalid_cnt = wrong_cnt = double_cnt = opt_e_cnt = unanswered_cnt = 0
            new_rows = []
            for _, row in df_aud.iterrows():
                q_num = int(float(row["Question"]))
                marked = str(row.get("Marked", "None")).strip() or "None"
                correct_ans = new_answer_key.get(q_num, "")
                is_invalid_q = (q_num in inv_set) or (correct_ans in ("INVALID", "*", "GRACE", "ALL", "CANCELLED"))
                if is_invalid_q:
                    invalid_cnt += 1
                    status = "Invalid (Grace Mark)"
                elif marked in ("", "None", "nan"):
                    unanswered_cnt += 1
                    marked, status = "None", "Unanswered"
                elif "," in marked:
                    double_cnt += 1
                    status = "Double-Shaded (Wrong)"
                elif marked == "E":
                    opt_e_cnt += 1
                    status = "Option E"
                elif marked == correct_ans:
                    correct_cnt += 1
                    status = "Correct"
                else:
                    wrong_cnt += 1
                    status = "Wrong"
                new_rows.append({"Question": q_num, "Marked": marked, "Answer_Key": "INVALID" if is_invalid_q else correct_ans, "Status": status})
            pd.DataFrame(new_rows).to_csv(audit_path, index=False)
            rec["Total Questions"] = len(new_rows)
            rec["Correct"] = correct_cnt
            rec["Invalid / Grace"] = invalid_cnt
            rec["Wrong"] = wrong_cnt
            rec["Double Shaded"] = double_cnt
            rec["Total Incorrect"] = wrong_cnt + double_cnt
            rec["Option E"] = opt_e_cnt
            rec["Unanswered"] = unanswered_cnt
            rec["Total Marks"] = round((correct_cnt + invalid_cnt) * marks_per_q, 2)
            updated_count += 1
        except Exception:
            continue
    if updated_count > 0:
        save_history(history_file, records, test_id=test_id, test_name=test_name, exam_date=exam_date)
    return updated_count

def upsert_scan_record(test_dir, history_file, scan_id, reg_no, cand_name, summary, annotated_img, name_strip_img, settings_sig, test_id="", test_name="", exam_date=""):
    records = load_history(history_file)
    matched_idx, prev_rec_snapshot, same_mobile_existing = None, None, None
    new_mob_10 = clean_10_digit_mobile(summary.get("Mobile_No", ""))
    for idx, rec in enumerate(records):
        if rec["id"] == scan_id: matched_idx, prev_rec_snapshot = idx, dict(rec); break
    if matched_idx is None and new_mob_10:
        for rec in records:
            if clean_10_digit_mobile(rec.get("Mobile No", "")) == new_mob_10: same_mobile_existing = dict(rec); break

    img_filename, strip_filename, audit_filename = f"scan_{scan_id}.jpg", f"name_{scan_id}.jpg", f"audit_{scan_id}.csv"
    h, w = annotated_img.shape[:2]
    save_img = cv2.resize(annotated_img, (1000, int(h * 1000.0 / w))) if w > 1000 else annotated_img
    cv2.imwrite(os.path.join(test_dir, img_filename), save_img, [int(cv2.IMWRITE_JPEG_QUALITY), 82])
    if name_strip_img is not None and name_strip_img.size > 0:
        cv2.imwrite(os.path.join(test_dir, strip_filename), name_strip_img, [int(cv2.IMWRITE_JPEG_QUALITY), 90])
    else: strip_filename = ""
    pd.DataFrame(summary["Details"]).to_csv(os.path.join(test_dir, audit_filename), index=False)

    new_record = {
        "id": scan_id, "Reg No": reg_no, "Candidate Name": cand_name, "Mobile No": summary["Mobile_No"], "Date of Birth": summary["DOB"],
        "Gender": summary.get("Gender", ""), "Community": summary["Community"], "PSTM": summary["PSTM"],
        "Scanned Time": datetime.now().strftime("%d-%m-%Y %I:%M %p"), "Total Questions": summary["Total_Questions"],
        "Correct": summary["Correct"], "Invalid / Grace": summary.get("Invalid_Grace", 0), "Wrong": summary["Wrong"], "Double Shaded": summary["Double_Shaded"],
        "Total Incorrect": summary["Total_Incorrect"], "Option E": summary["Option_E"], "Unanswered": summary["Unanswered"],
        "Total Marks": summary["Marks"], "img_file": img_filename, "strip_file": strip_filename, "audit_file": audit_filename, "settings_sig": settings_sig
    }
    dup_info = None
    if matched_idx is not None and prev_rec_snapshot is not None:
        for fk in ("Reg No", "Candidate Name", "Mobile No", "Date of Birth", "Gender", "Community", "PSTM"):
            if not new_record[fk] and prev_rec_snapshot.get(fk): new_record[fk] = prev_rec_snapshot[fk]
        records[matched_idx] = new_record
        dup_info = {"type": "same_image", "mobile": new_mob_10 or new_record["Mobile No"] or "-", "reg_no": new_record["Reg No"] or "-", "name": new_record["Candidate Name"] or "பெயர் உள்ளிடவில்லை", "prev_time": prev_rec_snapshot.get("Scanned Time", "-"), "prev_marks": prev_rec_snapshot.get("Total Marks", 0)}
    else:
        records.insert(0, new_record)
        if same_mobile_existing is not None:
            dup_info = {"type": "same_mobile", "mobile": new_mob_10, "reg_no": same_mobile_existing.get("Reg No") or "-", "name": same_mobile_existing.get("Candidate Name") or "பெயர் உள்ளிடவில்லை", "prev_time": same_mobile_existing.get("Scanned Time", "-"), "prev_marks": same_mobile_existing.get("Total Marks", 0)}
    save_history(history_file, records, test_id=test_id, test_name=test_name, exam_date=exam_date)
    return new_record, dup_info

def update_candidate_info(history_file, scan_id, new_reg, new_name, new_mobile, new_dob, new_gender, new_comm, new_pstm, test_id="", test_name="", exam_date=""):
    records = load_history(history_file)
    for rec in records:
        if str(rec.get("id")) == str(scan_id):
            rec.update({"Reg No": str(new_reg or "").strip(), "Candidate Name": str(new_name or "").strip(), "Mobile No": str(new_mobile or "").strip(), "Date of Birth": str(new_dob or "").strip(), "Gender": str(new_gender or "").strip(), "Community": str(new_comm or "").strip(), "PSTM": str(new_pstm or "").strip()})
            save_history(history_file, records, test_id=test_id, test_name=test_name, exam_date=exam_date)
            return True
    return False

def delete_scan_record(test_dir, history_file, scan_id, test_id="", test_name="", exam_date=""):
    remaining = []
    for rec in load_history(history_file):
        if rec["id"] == scan_id:
            for k in ("img_file", "strip_file", "audit_file"):
                fp = os.path.join(test_dir, rec.get(k, ""))
                if os.path.exists(fp): os.remove(fp)
        else: remaining.append(rec)
    save_history(history_file, remaining, test_id=test_id, test_name=test_name, exam_date=exam_date)

def clear_test_history(test_dir, history_file, test_id="", test_name="", exam_date=""):
    for rec in load_history(history_file):
        for k in ("img_file", "strip_file", "audit_file"):
            fp = os.path.join(test_dir, rec.get(k, ""))
            if os.path.exists(fp): os.remove(fp)
    save_history(history_file, [], test_id=test_id, test_name=test_name, exam_date=exam_date)

# ==========================================================
# Camera Capture (Preserves CSV Uploaders!), WhatsApp & Swipe
# ==========================================================
def sync_uploader_capture_attribute(enable_camera):
    components.html(f"""<!DOCTYPE html><html><body><script>
const u={'true' if enable_camera else 'false'};
function a(){{
  try{{
    for(const i of window.parent.document.querySelectorAll('input[type="file"]')){{
      const acc=(i.getAttribute("accept")||"").toLowerCase();
      if(acc.includes("csv")){{
        i.removeAttribute("capture");
        continue;
      }}
      if(u){{
        i.setAttribute("accept","image/*");
        i.setAttribute("capture","environment");
      }}else{{
        i.setAttribute("accept","image/jpeg,image/png,image/jpg,application/pdf,.pdf");
        i.removeAttribute("capture");
      }}
    }}
  }}catch(e){{}}
}}
a();
try{{new MutationObserver(a).observe(window.parent.document.body,{{childList:true,subtree:true}})}}catch(e){{}}
</script></body></html>""", height=0, scrolling=False)

def normalize_indian_phone(raw_mob):
    ten = clean_10_digit_mobile(raw_mob)
    return f"91{ten}" if ten else ""

def build_whatsapp_result_url(rec, test_name, exam_date="", rank=None, total_q=200, marks_per_q=1.5, extra_note=""):
    phone = normalize_indian_phone(rec.get("Mobile No", ""))
    if not phone: return None
    q_cnt = int(rec.get("Total Questions") or total_q)
    max_marks = round(q_cnt * marks_per_q, 2)
    date_line = f"*Exam Date:* {exam_date.strip()}\n" if str(exam_date or "").strip() else ""
    reg_line = f"*Reg No:* {rec['Reg No']}\n" if rec.get("Reg No", "").strip() else ""
    rank_line = f"*Rank:* {rank}\n" if rank is not None else ""
    grace_cnt = int(rec.get("Invalid / Grace", 0) or 0)
    grace_txt = f" | Grace: {grace_cnt}" if grace_cnt > 0 else ""
    note_line = f"\n_{extra_note.strip()}_" if extra_note.strip() else ""
    office_heading = get_active_office_cfg().get("form_heading", "StudyDesk")
    msg = f"*{office_heading}*\n*Exam:* {test_name}\n{date_line}{reg_line}*Name:* {rec.get('Candidate Name','').strip() or 'Candidate'}\n{rank_line}*Marks:* {rec['Total Marks']} / {max_marks}\nCorrect: {rec['Correct']}{grace_txt} | Wrong: {rec['Total Incorrect']} | Unanswered: {rec['Unanswered']}{note_line}"
    return f"https://web.whatsapp.com/send?phone={phone}&text={quote(msg)}"

def render_single_persistent_whatsapp_button(test_id, rec, wa_url):
    if not wa_url: return
    components.html(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{{margin:0;padding:2px 0;font-family:system-ui,Arial,sans-serif}}.wa-btn{{display:block;width:100%;box-sizing:border-box;text-align:center;padding:10px 14px;border-radius:10px;font-size:14px;font-weight:700;text-decoration:none;color:#fff;background:#16a34a}}.wa-btn.resent{{background:#475569}}</style></head><body><a id="w" class="wa-btn" target="DECGC_WA_SENDER" onclick="m()">📲 Send Result on WhatsApp</a><script>const k={json.dumps(f"decgc_wa_sent_{test_id}_{rec['id']}")},u={json.dumps(wa_url)},mb={json.dumps(clean_10_digit_mobile(rec.get('Mobile No','')))},e=document.getElementById("w");e.href=u;function r(){{let s=false;try{{s=localStorage.getItem(k)==="1"}}catch(x){{}}e.className=s?"wa-btn resent":"wa-btn";e.innerText=(s?"✅ Sent — Resend on WhatsApp (":"📲 Send Result on WhatsApp (")+mb+")"}}function m(){{try{{localStorage.setItem(k,"1")}}catch(x){{}}setTimeout(r,100);return true}}r();</script></body></html>""", height=48, scrolling=False)

def render_bulk_whatsapp_launcher(test_id, records, test_name, exam_date, total_q, marks_per_q, extra_note=""):
    ranked_sorted = sorted(records, key=lambda x: (x["Total Marks"], x["Correct"]), reverse=True)
    rank_lookup = {r["id"]: idx + 1 for idx, r in enumerate(ranked_sorted)}
    queue_items, skipped_count = [], 0
    for rec in ranked_sorted:
        wa_url = build_whatsapp_result_url(rec, test_name, exam_date=exam_date, rank=rank_lookup.get(rec["id"]), total_q=total_q, marks_per_q=marks_per_q, extra_note=extra_note)
        if wa_url:
            queue_items.append({"id": rec["id"], "rank": rank_lookup.get(rec["id"], "-"), "reg": rec.get("Reg No", "-") or "-", "name": rec.get("Candidate Name", "").strip() or "Candidate", "mobile": clean_10_digit_mobile(rec.get("Mobile No", "")), "marks": rec.get("Total Marks", 0), "url": wa_url})
        else: skipped_count += 1
    if not queue_items:
        st.warning("சரியான 10 இலக்க Mobile Number கொண்ட மாணவர்கள் யாரும் இல்லை."); return
    if skipped_count > 0:
        st.caption(f"ℹ️ {skipped_count} பதிவுகளில் சரியான 10 இலக்க Mobile Number இல்லாததால் பட்டியலில் சேர்க்கப்படவில்லை.")
    items_json = json.dumps(queue_items, ensure_ascii=False).replace("</", "<\\/")
    html_code = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
body{{font-family:system-ui,Arial,sans-serif;margin:0;padding:12px;background:#faf5ff;color:#0f172a}}.toolbar{{display:flex;flex-wrap:wrap;gap:8px;align-items:center;background:#fff;padding:12px;border-radius:12px;border:1px solid #f3e8ff;margin-bottom:10px}}.btn{{border:none;border-radius:8px;padding:9px 14px;font-size:13px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:5px}}.btn:disabled{{opacity:.45;cursor:not-allowed}}.btn-next{{background:#16a34a;color:#fff}}.btn-bulk{{background:#9333ea;color:#fff}}.btn-pause{{background:#f59e0b;color:#fff}}.btn-stop{{background:#ef4444;color:#fff}}.btn-reset{{background:#e2e8f0;color:#334155}}.btn-single{{background:#25d366;color:#fff;padding:5px 11px;font-size:12.5px;border-radius:6px;text-decoration:none;display:inline-block;font-weight:600}}.btn-single.sent{{background:#64748b}}select{{padding:7px 9px;border-radius:7px;border:1px solid #cbd5e1;font-size:12.5px;background:#fff}}.status-bar{{font-size:13px;font-weight:700;color:#3b0764;margin-left:auto}}.tip{{font-size:12px;color:#3b0764;margin-bottom:10px;background:#fdf4ff;border:1px solid #f5d0fe;padding:8px 11px;border-radius:8px}}.popup-alert{{display:none;font-size:12.5px;color:#991b1b;margin-bottom:10px;background:#fef2f2;border:1px solid #fecaca;padding:8px 11px;border-radius:8px;font-weight:600}}.table-wrap{{max-height:290px;overflow-y:auto;background:#fff;border:1px solid #f3e8ff;border-radius:12px}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:8px 10px;text-align:left;border-bottom:1px solid #f1f5f9}}th{{background:#faf5ff;position:sticky;top:0;font-weight:700;color:#3b0764}}tr.row-sent{{background:#f0fdf4}}tr.row-active{{background:#fef3c7}}.badge{{padding:3px 8px;border-radius:999px;font-size:11.5px;font-weight:600}}.badge-pending{{background:#e2e8f0;color:#475569}}.badge-sent{{background:#dcfce7;color:#15803d}}
</style></head><body>
<div class="toolbar"><a id="nextStepBtn" class="btn btn-next" href="{queue_items[0]['url']}" target="DECGC_WA_SENDER" onclick="handleNextClick()">⏭️ Send Next</a>
<button id="startBtn" class="btn btn-bulk" onclick="startBulkSend()">🚀 Auto-Open All</button>
<button id="pauseBtn" class="btn btn-pause" onclick="togglePause()" disabled>⏸ Pause</button>
<button id="stopBtn" class="btn btn-stop" onclick="stopBulkSend()" disabled>⏹ Stop</button>
<button class="btn btn-reset" onclick="resetStatuses()">Reset</button>
<label style="font-size:12px;color:#475569;">Delay: <select id="delaySel"><option value="4000">4 sec</option><option value="6000" selected>6 sec</option><option value="9000">9 sec</option></select></label>
<div class="status-bar" id="progressText">Sent: 0 / {len(queue_items)}</div></div>
<div id="popupWarn" class="popup-alert">⚠️ Pop-up Blocker தடுத்துள்ளது! பச்சை நிற <b>"⏭️ Send Next"</b> பட்டனை கிளிக் செய்தால் ஒரே Tab-க்குள் திறக்கும்.</div>
<div class="tip">💡 <b>ஒரே Tab-ல் திறக்க:</b> பழைய WhatsApp Web Tab-ஐ Close செய்துவிட்டு முதல் மாணவருக்கு <b>Send</b> அழுத்தவும்; அதன்பிறகு அனைவரும் ஒரே Tab-க்குள் திறப்பார்கள்.</div>
<div class="table-wrap"><table><thead><tr><th>Rank</th><th>Reg No</th><th>Candidate Name</th><th>Mobile No</th><th>Marks</th><th>Status</th><th>Individual Send</th></tr></thead><tbody id="candBody"></tbody></table></div>
<script>
const testId={json.dumps(test_id)},candidates={items_json};let timerId=null,currentIndex=0,isPaused=false,activeRow=-1;
const gKey=i=>"decgc_wa_sent_"+testId+"_"+candidates[i].id;
const isSent=i=>{{try{{return localStorage.getItem(gKey(i))==="1"}}catch(e){{return false}}}};
const setSent=(i,v)=>{{try{{v?localStorage.setItem(gKey(i),"1"):localStorage.removeItem(gKey(i))}}catch(e){{}}}};
function findNext(s){{for(let i=s;i<candidates.length;i++)if(!isSent(i))return i;for(let i=0;i<candidates.length;i++)if(!isSent(i))return i;return -1}}
function updNext(){{const b=document.getElementById("nextStepBtn"),n=findNext(0);if(n===-1){{b.innerText="✅ All Sent ("+candidates.length+"/"+candidates.length+")";b.style.background="#64748b";b.removeAttribute("href")}}else{{const c=candidates[n];b.href=c.url;b.style.background="#16a34a";b.innerText=`⏭️ Send Next (${{n+1}}/${{candidates.length}}: ${{c.name}})`}}}}
function renderTable(){{const tb=document.getElementById("candBody");tb.innerHTML="";let sc=0;candidates.forEach((c,i)=>{{const s=isSent(i);if(s)sc++;const tr=document.createElement("tr");tr.className=i===activeRow?"row-active":(s?"row-sent":"");tr.innerHTML=`<td><b>#${{c.rank}}</b></td><td>${{c.reg}}</td><td><b>${{c.name}}</b></td><td>${{c.mobile}}</td><td><b>${{c.marks}}</b></td><td><span class="badge ${{s?'badge-sent':'badge-pending'}}">${{s?'Sent ✅':'Pending'}}</span></td><td><a class="btn-single ${{s?'sent':''}}" href="${{c.url}}" target="DECGC_WA_SENDER" onclick="markSingle(${{i}})">${{s?'📲 Resend':'📲 Send'}}</a></td>`;tb.appendChild(tr)}});document.getElementById("progressText").innerText=`Sent: ${{sc}} / ${{candidates.length}}`;updNext()}}
function handleNextClick(){{const n=findNext(0);if(n===-1)return false;activeRow=n;setSent(n,true);setTimeout(renderTable,120);return true}}
function markSingle(i){{activeRow=i;setSent(i,true);setTimeout(renderTable,120);return true}}
function openAuto(i){{if(i<0||i>=candidates.length)return false;const w=window.open(candidates[i].url,"DECGC_WA_SENDER");if(!w||w.closed||typeof w.closed==="undefined"){{document.getElementById("popupWarn").style.display="block";stopBulkSend();return false}}activeRow=i;setSent(i,true);renderTable();return true}}
function startBulkSend(){{if(timerId)clearInterval(timerId);document.getElementById("popupWarn").style.display="none";isPaused=false;document.getElementById("startBtn").disabled=true;document.getElementById("pauseBtn").disabled=false;document.getElementById("pauseBtn").innerText="⏸ Pause";document.getElementById("stopBtn").disabled=false;const f=findNext(0);if(f===-1){{alert("அனைத்து மாணவர்களுக்கும் ஏற்கனவே அனுப்பப்பட்டுவிட்டது!");stopBulkSend();return}}currentIndex=f;if(!openAuto(currentIndex))return;timerId=setInterval(()=>{{if(isPaused)return;const n=findNext(currentIndex+1);if(n===-1){{stopBulkSend();document.getElementById("progressText").innerText=`Completed: ${{candidates.length}} / ${{candidates.length}} ✅`;return}}currentIndex=n;openAuto(currentIndex)}},parseInt(document.getElementById("delaySel").value,10))}}
function togglePause(){{isPaused=!isPaused;document.getElementById("pauseBtn").innerText=isPaused?"▶ Resume":"⏸ Pause"}}
function stopBulkSend(){{if(timerId){{clearInterval(timerId);timerId=null}}isPaused=false;activeRow=-1;document.getElementById("startBtn").disabled=false;document.getElementById("pauseBtn").disabled=true;document.getElementById("pauseBtn").innerText="⏸ Pause";document.getElementById("stopBtn").disabled=true;renderTable()}}
function resetStatuses(){{if(!confirm("அனைத்து Sent பதிவுகளையும் அழித்து மீண்டும் Pending-ஆக மாற்றவா?"))return;stopBulkSend();document.getElementById("popupWarn").style.display="none";for(let i=0;i<candidates.length;i++)setSent(i,false);renderTable()}}
renderTable();
</script></body></html>"""
    components.html(html_code, height=min(515, 225 + len(queue_items) * 44), scrolling=False)

def generate_pc_autosender_script(records, test_name, exam_date, total_q, marks_per_q, extra_note=""):
    ranked_sorted = sorted(records, key=lambda x: (x["Total Marks"], x["Correct"]), reverse=True)
    office_heading = get_active_office_cfg().get("form_heading", "StudyDesk")
    payload_list = []
    for rank_idx, rec in enumerate(ranked_sorted, 1):
        phone = normalize_indian_phone(rec.get("Mobile No", ""))
        if not phone: continue
        q_cnt = int(rec.get("Total Questions") or total_q)
        max_marks = round(q_cnt * marks_per_q, 2)
        date_line = f"*Exam Date:* {exam_date.strip()}\n" if str(exam_date or "").strip() else ""
        reg_line = f"Reg No: {rec['Reg No']}\n" if rec.get("Reg No", "").strip() else ""
        name_val = rec.get("Candidate Name", "").strip() or "Candidate"
        grace_cnt = int(rec.get("Invalid / Grace", 0) or 0)
        grace_txt = f" | Grace: {grace_cnt}" if grace_cnt > 0 else ""
        note_line = f"\n_{extra_note.strip()}_" if extra_note.strip() else ""
        msg = f"*{office_heading}*\n*Exam:* {test_name}\n{date_line}{reg_line}*Name:* {name_val}\n*Rank:* {rank_idx}\n*Marks:* {rec['Total Marks']} / {max_marks}\nCorrect: {rec['Correct']}{grace_txt} | Wrong: {rec['Total Incorrect']} | Unanswered: {rec['Unanswered']}{note_line}"
        payload_list.append({"phone": phone, "name": name_val, "msg": msg})
    return f'''import time
from urllib.parse import quote
try:
    import pyautogui, pyperclip
except ImportError:
    print("முதலில் 'python -m pip install pyautogui pyperclip' Run செய்யவும்.")
    raise SystemExit(1)
CANDIDATES = {json.dumps(payload_list, ensure_ascii=False, indent=2)}
WAIT_LOAD_SEC, GAP_SEC = 15, 2
pyautogui.FAILSAFE = True
sw, sh = pyautogui.size()
print("5 வினாடிகளில் தொடங்கும்... Chrome-ல் திறந்திருக்கும் ஒரே WhatsApp Web Tab-ஐ திரையில் காட்டவும்.")
time.sleep(5)
pyautogui.click(sw // 2, sh // 2)
time.sleep(0.5)
for idx, item in enumerate(CANDIDATES, 1):
    url = f"https://web.whatsapp.com/send?phone={{item['phone']}}&text={{quote(item['msg'])}}"
    print(f"[{{idx}}/{{len(CANDIDATES)}}] அனுப்பப்படுகிறது: {{item['name']}} ({{item['phone']}})")
    pyperclip.copy(url)
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.3)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(0.3)
    pyautogui.press("enter")
    time.sleep(WAIT_LOAD_SEC)
    pyautogui.click(int(sw * 0.55), int(sh * 0.91))
    time.sleep(0.5)
    pyautogui.press("enter")
    time.sleep(GAP_SEC)
print("முடிந்தது!")
'''

def render_swipe_gesture_pad(current_idx, total_count, current_title):
    if total_count <= 1: return
    components.html(f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>body{{margin:0;padding:0;font-family:system-ui,Arial,sans-serif;user-select:none}}.z{{background:#fdf4ff;border:1.5px dashed #9333ea;border-radius:12px;padding:10px 14px;text-align:center;color:#581c87;cursor:grab;touch-action:pan-y}}.m{{font-size:13.5px;font-weight:700}}.s{{font-size:11.5px;color:#7e22ce;margin-top:2px}}</style></head><body><div id="b" class="z"><div id="t" class="m">👈 Swipe Right-to-Left for Next Result ({current_idx+1} / {total_count}) 👉</div><div class="s">{_esc(current_title)}</div></div><script>const b=document.getElementById("b"),t=document.getElementById("t");let sx=null,sy=null;function clk(l){{try{{for(const x of window.parent.document.querySelectorAll("button"))if(x.offsetParent!==null&&x.innerText&&x.innerText.includes(l)&&!x.disabled){{x.click();return}}}}catch(e){{}}}}function end(ex,ey){{if(sx===null)return;const dx=sx-ex,dy=Math.abs((sy||0)-ey);sx=sy=null;if(Math.abs(dx)>42&&Math.abs(dx)>dy){{if(dx>0){{t.innerText="⏭️ அடுத்த மாணவரின் Result...";b.style.background="#dcfce7";clk("Next ➡️")}}else{{t.innerText="⏮️ முந்தைய மாணவரின் Result...";b.style.background="#fef3c7";clk("⬅️ Previous")}}}}}}b.addEventListener("touchstart",e=>{{if(e.touches.length===1){{sx=e.touches[0].clientX;sy=e.touches[0].clientY}}}},{{passive:true}});b.addEventListener("touchend",e=>{{if(e.changedTouches.length===1)end(e.changedTouches[0].clientX,e.changedTouches[0].clientY)}},{{passive:true}});b.addEventListener("mousedown",e=>{{sx=e.clientX;sy=e.clientY}});b.addEventListener("mouseup",e=>end(e.clientX,e.clientY));</script></body></html>""", height=62, scrolling=False)

# ==========================================================
# OpenCV OMR Detection & Evaluation Engine (With Invalid/Grace Marks)
# ==========================================================
def decode_candidate_barcode(warped, active_layout, candidates_lookup):
    gray_warped = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY)
    raw_text = ""
    bc_box = active_layout.get("barcode_box_mm")
    if bc_box:
        x1, x2 = max(0, int(round((bc_box["x"] + 3.4) * PX_PER_MM))), min(WARP_W, int(round((bc_box["x"] + 13.6) * PX_PER_MM)))
        y1, y2 = max(0, int(round((bc_box["y"] + 5.0) * PX_PER_MM))), min(WARP_H, int(round((bc_box["y"] + bc_box["h"] - 0.8) * PX_PER_MM)))
        roi = gray_warped[y1:y2, x1:x2]
        if roi.size > 0:
            raw_text = _decode_1d_profile_code128(np.median(roi, axis=1)) or _decode_1d_profile_code128(np.mean(roi, axis=1))
    if not raw_text and active_layout.get("barcode_bars_mm"):
        bb = active_layout["barcode_bars_mm"]
        roi = gray_warped[max(0, int(round((bb["y"] - 3.5) * PX_PER_MM))):min(WARP_H, int(round((bb["y"] + bb["h"] + 3.5) * PX_PER_MM))), max(0, int(round((bb["x"] + 1.2) * PX_PER_MM))):min(WARP_W, int(round((bb["x"] + bb["w"] - 1.2) * PX_PER_MM)))]
        if roi.size > 0: raw_text = _decode_1d_profile_code128(np.median(roi, axis=1))
    if not raw_text: return {}
    raw_text = raw_text.strip().upper()
    if raw_text.startswith("BC|"):
        p = raw_text.split("|")
        dob_r = p[4].strip() if len(p) > 4 else ""
        return {"reg_no": p[1].strip() if len(p) > 1 else "", "name": p[2].strip() if len(p) > 2 else "", "mobile": clean_10_digit_mobile(p[3]) if len(p) > 3 else "", "dob": f"{dob_r[0:2]}/{dob_r[2:4]}/{dob_r[4:8]}" if len(dob_r) == 8 and dob_r.isdigit() else dob_r, "gender": p[7].strip() if len(p) > 7 else "", "community": p[5].strip() if len(p) > 5 else "", "pstm": p[6].strip() if len(p) > 6 else ""}
    info = candidates_lookup.get(raw_text, {})
    return {"reg_no": raw_text, "name": info.get("name", ""), "mobile": clean_10_digit_mobile(info.get("mobile", "")), "dob": info.get("dob", ""), "gender": info.get("gender", ""), "community": info.get("community", ""), "pstm": info.get("pstm", "")}

def order_quad(pts):
    pts = np.array(pts, dtype=np.float32)
    s, diff = pts.sum(axis=1), np.diff(pts, axis=1).flatten()
    return np.array([pts[np.argmin(s)], pts[np.argmin(diff)], pts[np.argmax(diff)], pts[np.argmax(s)]], dtype=np.float32)

def find_corner_markers(image):
    orig_h, orig_w = image.shape[:2]
    scale = 1600.0 / max(orig_h, orig_w) if max(orig_h, orig_w) > 1600 else 1.0
    work = cv2.resize(image, (int(orig_w * scale), int(orig_h * scale))) if scale != 1.0 else image.copy()
    h, w = work.shape[:2]
    blur = cv2.GaussianBlur(cv2.cvtColor(work, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    thresh = cv2.morphologyEx(cv2.adaptiveThreshold(blur, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, max(31, int(min(h, w) * 0.06) | 1), 18), cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
    contours, _ = cv2.findContours(thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    img_area, candidates = w * h, []
    for cnt in contours:
        area = cv2.contourArea(cnt)
        if 0.00018 * img_area < area < 0.025 * img_area:
            x, y, bw, bh = cv2.boundingRect(cnt)
            if 0.68 <= bw / float(bh) <= 1.45 and area / float(bw * bh) > 0.70:
                M = cv2.moments(cnt)
                if M["m00"] != 0: candidates.append((M["m10"] / M["m00"], M["m01"] / M["m00"], area))
    if len(candidates) < 4: return None
    candidates = sorted(candidates, key=lambda c: c[2], reverse=True)[:12]
    best_quad, best_score = None, -1
    for comb in combinations(candidates, 4):
        quad = order_quad([(c[0], c[1]) for c in comb])
        tl, tr, bl, br = quad
        top_w, bot_w, left_h, right_h = np.linalg.norm(tr - tl), np.linalg.norm(br - bl), np.linalg.norm(bl - tl), np.linalg.norm(br - tr)
        if min(top_w, bot_w, left_h, right_h) < 0.25 * min(w, h): continue
        if abs(top_w - bot_w) / max(top_w, bot_w) > 0.18 or abs(left_h - right_h) / max(left_h, right_h) > 0.18: continue
        avg_w, avg_h = (top_w + bot_w) / 2.0, (left_h + right_h) / 2.0
        ratio = avg_w / avg_h
        if 0.48 <= ratio <= 0.88:
            areas = [c[2] for c in comb]
            consistency = min(areas) / max(areas)
            if consistency < 0.42: continue
            score = (avg_w * avg_h) * (1.0 - abs(ratio - EXPECTED_ASPECT)) * consistency
            if score > best_score: best_score, best_quad = score, quad
    return None if best_quad is None else best_quad / scale

def check_capsule_fill(thresh, cx, cy, hw_px, hh_px):
    y1, y2, x1, x2 = max(0, cy - hh_px), min(thresh.shape[0], cy + hh_px + 1), max(0, cx - hw_px), min(thresh.shape[1], cx + hw_px + 1)
    roi = thresh[y1:y2, x1:x2]
    if roi.size == 0: return 0.0
    mask = np.zeros(roi.shape, dtype=np.uint8)
    lcx, lcy, r = cx - x1, cy - y1, max(2, hh_px)
    dx = max(0, hw_px - r)
    if dx > 0: cv2.rectangle(mask, (lcx - dx, lcy - r), (lcx + dx, lcy + r), 255, -1)
    cv2.circle(mask, (lcx - dx, lcy), r, 255, -1); cv2.circle(mask, (lcx + dx, lcy), r, 255, -1)
    total_px = cv2.countNonZero(mask)
    return cv2.countNonZero(cv2.bitwise_and(roi, roi, mask=mask)) / float(total_px) if total_px > 0 else 0.0

def draw_capsule(img, center, hw_px, hh_px, color, thickness=3):
    cx, cy = center; r = max(2, hh_px); dx = max(0, hw_px - r)
    if dx > 0:
        cv2.line(img, (cx - dx, cy - r), (cx + dx, cy - r), color, thickness)
        cv2.line(img, (cx - dx, cy + r), (cx + dx, cy + r), color, thickness)
    cv2.ellipse(img, (cx - dx, cy), (r, r), 0, 90, 270, color, thickness)
    cv2.ellipse(img, (cx + dx, cy), (r, r), 0, 270, 450, color, thickness)

def read_digit_columns(thresh, annotated, digit_cols_spec, eval_hw, eval_hh, draw_hw, draw_hh, fill_threshold):
    chars, any_shaded = [], False
    for col_map in digit_cols_spec:
        shaded = [(ds, (int(round(mx * PX_PER_MM)), int(round(my * PX_PER_MM)))) for ds, (mx, my) in col_map.items() if check_capsule_fill(thresh, int(round(mx * PX_PER_MM)), int(round(my * PX_PER_MM)), eval_hw, eval_hh) >= fill_threshold]
        if len(shaded) == 1: any_shaded = True; chars.append(shaded[0][0]); draw_capsule(annotated, shaded[0][1], draw_hw, draw_hh, (0, 200, 0), 3)
        elif len(shaded) > 1:
            any_shaded = True; chars.append("?")
            for _, pt in shaded: draw_capsule(annotated, pt, draw_hw, draw_hh, (0, 140, 255), 3)
        else: chars.append("_")
    return "".join(chars) if any_shaded else ""

def _read_single_group(thresh, annotated, group_dict, w_mm, h_mm, inner_factor, fill_threshold):
    hw = max(5, int(round((w_mm / 2.0) * PX_PER_MM * inner_factor)))
    hh = max(4, int(round((h_mm / 2.0) * PX_PER_MM * inner_factor)))
    dhw, dhh = int(round((w_mm / 2.0) * PX_PER_MM)) + 3, int(round((h_mm / 2.0) * PX_PER_MM)) + 3
    marks = [(lbl, (int(round(mx * PX_PER_MM)), int(round(my * PX_PER_MM)))) for lbl, (mx, my) in group_dict.items() if check_capsule_fill(thresh, int(round(mx * PX_PER_MM)), int(round(my * PX_PER_MM)), hw, hh) >= fill_threshold]
    if len(marks) == 1:
        draw_capsule(annotated, marks[0][1], dhw, dhh, (0, 200, 0), 3); return marks[0][0]
    if len(marks) > 1:
        for _, pt in marks: draw_capsule(annotated, pt, dhw, dhh, (0, 140, 255), 3)
        return ",".join(m[0] for m in marks)
    return ""

def evaluate_omr(image, answer_key, active_layout, candidates_lookup, eval_q, print_mode="color", fill_threshold=0.45, marks_per_q=1.5, invalid_questions=None):
    pts_src = find_corner_markers(image)
    if pts_src is None: return None, None, None, None
    warped = cv2.warpPerspective(image, cv2.getPerspectiveTransform(pts_src, np.array([[0,0],[WARP_W,0],[0,WARP_H],[WARP_W,WARP_H]], dtype=np.float32)), (WARP_W, WARP_H))
    annotated = warped.copy()
    bc_data = decode_candidate_barcode(warped, active_layout, candidates_lookup)

    name_strip_img = None
    id_box = active_layout.get("id_strip_mm")
    if id_box:
        crop = warped[max(0, int(round(id_box["y"] * PX_PER_MM))):min(WARP_H, int(round((id_box["y"] + id_box["h"]) * PX_PER_MM))), max(0, int(round(id_box["x"] * PX_PER_MM))):min(WARP_W, int(round((id_box["x"] + id_box["w"]) * PX_PER_MM)))]
        if crop.size > 0: name_strip_img = crop

    if print_mode == "color":
        channel, inner_factor, c_val = warped[:, :, 2], 0.85, 18
    else:
        channel, inner_factor, c_val = cv2.cvtColor(warped, cv2.COLOR_BGR2GRAY), 0.72, 22
    thresh = cv2.adaptiveThreshold(cv2.GaussianBlur(channel, (3, 3), 0), 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 101, c_val)

    pstm_shaded = _read_single_group(thresh, annotated, active_layout.get("pstm", {}), active_layout.get("pstm_w_mm", 6.20), active_layout.get("pstm_h_mm", 2.75), inner_factor, fill_threshold)
    d_hw, d_hh = (active_layout.get("digit_w_mm", 3.40) / 2.0) * PX_PER_MM, (active_layout.get("digit_h_mm", 2.30) / 2.0) * PX_PER_MM
    mobile_shaded = read_digit_columns(thresh, annotated, active_layout.get("mobile_digits", []), max(5, int(round(d_hw * inner_factor))), max(4, int(round(d_hh * inner_factor))), int(round(d_hw)) + 2, int(round(d_hh)) + 2, fill_threshold)
    raw_dob = read_digit_columns(thresh, annotated, active_layout.get("dob_digits", []), max(5, int(round(d_hw * inner_factor))), max(4, int(round(d_hh * inner_factor))), int(round(d_hw)) + 2, int(round(d_hh)) + 2, fill_threshold)
    dob_shaded = f"{raw_dob[0:2]}/{raw_dob[2:4]}/{raw_dob[4:8]}" if len(raw_dob) == 8 else raw_dob
    gender_shaded = _read_single_group(thresh, annotated, active_layout.get("gender", {}), active_layout.get("gender_w_mm", 3.80), active_layout.get("gender_h_mm", 2.35), inner_factor, fill_threshold)
    comm_shaded = _read_single_group(thresh, annotated, active_layout.get("community", {}), active_layout.get("community_w_mm", 5.40), active_layout.get("community_h_mm", 2.45), inner_factor, fill_threshold)

    final_mobile = bc_data.get("mobile") or mobile_shaded
    final_dob = bc_data.get("dob") or dob_shaded
    final_gender = gender_shaded or bc_data.get("gender", "")
    final_comm = bc_data.get("community") or comm_shaded
    final_pstm = bc_data.get("pstm") or pstm_shaded

    resolved_name = bc_data.get("name", "").strip()
    if not resolved_name and final_mobile: resolved_name = lookup_name_by_mobile(final_mobile, candidates_lookup)
    if not resolved_name and name_strip_img is not None and name_strip_img.size > 0: resolved_name = recognize_handwritten_name_with_gemini(name_strip_img)
    bc_data = dict(bc_data); bc_data["name"] = resolved_name

    q_hw, q_hh = (active_layout.get("bubble_w_mm", 3.60) / 2.0) * PX_PER_MM, (active_layout.get("bubble_h_mm", 2.15) / 2.0) * PX_PER_MM
    eval_hw, eval_hh, draw_hw, draw_hh = max(5, int(round(q_hw * inner_factor))), max(4, int(round(q_hh * inner_factor))), int(round(q_hw)) + 3, int(round(q_hh)) + 3
    correct_cnt = invalid_cnt = wrong_cnt = double_cnt = opt_e_cnt = unanswered_cnt = 0
    details, layout_questions = [], active_layout.get("questions", {})
    actual_q_limit = min(int(eval_q), len(layout_questions))
    inv_set = set(invalid_questions or [])

    for q_num in range(1, actual_q_limit + 1):
        q_coords = layout_questions[str(q_num)]
        shaded, centers = [], {}
        for opt in OPTIONS:
            mx, my = q_coords[opt]; cx, cy = int(round(mx * PX_PER_MM)), int(round(my * PX_PER_MM))
            centers[opt] = (cx, cy)
            if check_capsule_fill(thresh, cx, cy, eval_hw, eval_hh) >= fill_threshold: shaded.append(opt)
        correct_ans = answer_key.get(q_num, "")
        is_invalid_q = (q_num in inv_set) or (correct_ans in ("INVALID", "*", "GRACE", "ALL", "CANCELLED"))

        if is_invalid_q:
            invalid_cnt += 1
            marked = ",".join(shaded) if shaded else "None"
            status = "Invalid (Grace Mark)"
            for opt in shaded: draw_capsule(annotated, centers[opt], draw_hw, draw_hh, (200, 180, 0), 3)
        elif len(shaded) == 0:
            unanswered_cnt += 1; marked, status = "None", "Unanswered"
        elif len(shaded) > 1:
            double_cnt += 1; marked, status = ",".join(shaded), "Double-Shaded (Wrong)"
            for opt in shaded: draw_capsule(annotated, centers[opt], draw_hw, draw_hh, (0, 140, 255), 3)
            if correct_ans in OPTIONS: draw_capsule(annotated, centers[correct_ans], draw_hw, draw_hh, (255, 0, 0), 2)
        else:
            marked = shaded[0]
            if marked == "E":
                opt_e_cnt += 1; status = "Option E"; draw_capsule(annotated, centers["E"], draw_hw, draw_hh, (120, 120, 120), 3)
                if correct_ans in OPTIONS: draw_capsule(annotated, centers[correct_ans], draw_hw, draw_hh, (255, 0, 0), 2)
            elif marked == correct_ans:
                correct_cnt += 1; status = "Correct"; draw_capsule(annotated, centers[marked], draw_hw, draw_hh, (0, 190, 0), 3)
            else:
                wrong_cnt += 1; status = "Wrong"; draw_capsule(annotated, centers[marked], draw_hw, draw_hh, (0, 0, 255), 3)
                if correct_ans in OPTIONS: draw_capsule(annotated, centers[correct_ans], draw_hw, draw_hh, (255, 0, 0), 2)
        details.append({"Question": q_num, "Marked": marked, "Answer_Key": "INVALID" if is_invalid_q else correct_ans, "Status": status})

    total_marks = round((correct_cnt + invalid_cnt) * marks_per_q, 2)
    return {"Total_Questions": actual_q_limit, "Mobile_No": final_mobile, "DOB": final_dob, "Gender": final_gender, "Community": final_comm, "PSTM": final_pstm, "Correct": correct_cnt, "Invalid_Grace": invalid_cnt, "Wrong": wrong_cnt, "Double_Shaded": double_cnt, "Total_Incorrect": wrong_cnt + double_cnt, "Option_E": opt_e_cnt, "Unanswered": unanswered_cnt, "Marks": total_marks, "Details": details}, annotated, name_strip_img, bc_data

def format_record_title(rec):
    parts = []
    if rec.get("Reg No", "").strip(): parts.append(f"[{rec['Reg No'].strip()}]")
    if rec.get("Candidate Name", "").strip(): parts.append(rec["Candidate Name"].strip())
    if rec.get("Mobile No", "").strip(): parts.append(rec["Mobile No"].strip())
    if rec.get("Community", "").strip(): parts.append(f"({rec['Community'].strip()})")
    return " ".join(parts) if parts else f"Scan #{rec.get('id', '')[:6]} (பெயர் உள்ளிடவில்லை)"

def format_duplicate_alert_text(dup_info, new_marks):
    if dup_info.get("type") == "same_mobile":
        return f"⚠️ **ஒரே Mobile Number எச்சரிக்கை ({dup_info['mobile']})!** இதே எண்ணில் **{dup_info['name']}** ({dup_info['prev_time']}, மதிப்பெண்: **{dup_info['prev_marks']}**) ஏற்கனவே உள்ளார். இது **புதிய தனிப் பதிவாக** சேமிக்கப்பட்டுள்ளது."
    return f"⚠️ **Duplicate Photo எச்சரிக்கை!** இதே OMR படம் (**Mobile:** {dup_info.get('mobile','-')} | **பெயர்:** {dup_info['name']}) ஏற்கனவே **{dup_info['prev_time']}** அன்று ஸ்கேன் செய்யப்பட்டுள்ளது ({dup_info['prev_marks']} → **{new_marks}**)."

# ==========================================================
# Top Header (ONLY "StudyDesk")
# ==========================================================
st.markdown('<div class="sd-top-hero"><div class="sd-top-title">StudyDesk</div></div>', unsafe_allow_html=True)

# ==========================================================
# LOGIN & SELF-REGISTRATION SCREEN (All Blank + Mandatory Backup)
# ==========================================================
if not st.session_state.auth_logged_in:
    _, col_auth, _ = st.columns([0.9, 2.2, 0.9])
    with col_auth:
        auth_tab1, auth_tab2 = st.tabs(["🔐 Office / Admin Login", "📝 Register New Office"])

        with auth_tab1:
            with st.container(border=True):
                in_uid = st.text_input("Office ID / Super Admin", placeholder="எ.கா: cbe_office அல்லது Mohanraj", key="login_uid")
                in_pwd = st.text_input("Password", type="password", placeholder="Enter password...", key="login_pwd")
                if st.button("Sign In ➡️", type="primary", use_container_width=True, key="btn_login_submit"):
                    uid_clean = in_uid.strip()
                    sa_user, sa_pass = get_super_admin_credentials()
                    offices_cfg = load_offices_config()
                    if uid_clean.lower() == sa_user.lower() and in_pwd == sa_pass:
                        st.session_state.auth_logged_in = True
                        st.session_state.auth_role = "super_admin"
                        st.session_state.active_office_id = next(iter(offices_cfg.keys()))
                        st.session_state.app_page = "home"
                        st.session_state.nav_history = []
                        st.rerun()
                    elif uid_clean in offices_cfg:
                        ocfg = offices_cfg[uid_clean]
                        if not ocfg.get("approved", True):
                            st.warning("⏳ உங்கள் அலுவலகப் பதிவு **Super Admin (Mohanraj)** ஒப்புதலுக்காகக் காத்திருக்கிறது (Pending Approval).")
                        elif not ocfg.get("active", True):
                            st.error("⛔ இந்த அலுவலகத்தின் கணக்கு தற்காலிகமாக முடக்கப்பட்டுள்ளது (Blocked by Admin).")
                        elif in_pwd == str(ocfg.get("password", "")):
                            st.session_state.auth_logged_in = True
                            st.session_state.auth_role = "office"
                            st.session_state.active_office_id = uid_clean
                            st.session_state.app_page = "home"
                            st.session_state.nav_history = []
                            st.rerun()
                        else:
                            st.error("தவறான Password!")
                    else:
                        st.error("தவறான Office ID / Username!")

        with auth_tab2:
            with st.container(border=True):
                st.caption("அனைத்து விவரங்களும் (*) கட்டாயம். பதிவு செய்தவுடன் Super Admin (Mohanraj) ஒப்புதல் அளித்த பின் Login செய்யலாம்.")
                with st.form("self_reg_office_form"):
                    rc1, rc2 = st.columns(2)
                    r_oid = rc1.text_input("Desired Office ID (No spaces)*", placeholder="எ.கா: salem_office")
                    r_name = rc2.text_input("Office Name*", placeholder="எ.கா: DECGC Salem")
                    rc3, rc4 = st.columns(2)
                    r_pwd = rc3.text_input("Create Password*", type="password", placeholder="Enter password")
                    r_pref = rc4.text_input("Registration Prefix*", placeholder="எ.கா: SLM2027")
                    r_head = st.text_input("Printable Form Heading*", placeholder="எ.கா: DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, SALEM")
                    r_enr_u = st.text_input("Google Form Enrollment Webhook URL*", placeholder="https://script.google.com/macros/s/.../exec")
                    r_enr_t = st.text_input("Enrollment Webhook Token*", placeholder="எ.கா: YOUR_SECRET_TOKEN")
                    rc5, rc6 = st.columns(2)
                    r_gd_u = rc5.text_input("Google Drive Backup Webhook URL*", placeholder="https://script.google.com/macros/s/.../exec")
                    r_gd_f = rc6.text_input("Google Drive Folder ID*", placeholder="எ.கா: 1AbCdEfGhIjKlMnOpQrStUvWxYz")

                    if st.form_submit_button("📩 Submit Registration Request", type="primary", use_container_width=True):
                        offices_cfg = load_offices_config()
                        sa_user, _ = get_super_admin_credentials()
                        clean_oid = re.sub(r"[^a-zA-Z0-9_-]", "", r_oid.strip().lower())
                        required_fields = [
                            ("Office ID", clean_oid),
                            ("Office Name", r_name.strip()),
                            ("Password", r_pwd.strip()),
                            ("Registration Prefix", r_pref.strip()),
                            ("Printable Form Heading", r_head.strip()),
                            ("Google Form Enrollment Webhook URL", r_enr_u.strip()),
                            ("Enrollment Webhook Token", r_enr_t.strip()),
                            ("Google Drive Backup Webhook URL", r_gd_u.strip()),
                            ("Google Drive Folder ID", r_gd_f.strip()),
                        ]
                        missing = [lbl for lbl, val in required_fields if not val]
                        if missing:
                            st.error(f"கீழ்க்கண்ட கட்டாய விவரங்களை உள்ளிடவும்: {', '.join(missing)}")
                        elif clean_oid in ("admin", sa_user.lower()):
                            st.error("இந்த Office ID-ஐப் பயன்படுத்த முடியாது. வேறு ID உள்ளிடவும்.")
                        elif clean_oid in offices_cfg:
                            st.error("இந்த Office ID ஏற்கனவே பயன்பாட்டில் உள்ளது. வேறு ID முயற்சிக்கவும்.")
                        elif not r_enr_u.strip().startswith(("http://", "https://")) or not r_gd_u.strip().startswith(("http://", "https://")):
                            st.error("Google Form & Google Drive Webhook URL-கள் சரியான https:// இணைப்பாக இருக்க வேண்டும்.")
                        else:
                            offices_cfg[clean_oid] = {
                                "office_id": clean_oid,
                                "name": r_name.strip(),
                                "password": r_pwd.strip(),
                                "approved": False,
                                "active": True,
                                "registered_at": datetime.now().strftime("%d-%m-%Y %I:%M %p"),
                                "reg_prefix": r_pref.strip(),
                                "form_heading": r_head.strip(),
                                "enrollment_webhook_url": r_enr_u.strip(),
                                "enrollment_webhook_token": r_enr_t.strip(),
                                "gdrive_webhook_url": r_gd_u.strip(),
                                "drive_folder_id": r_gd_f.strip(),
                                "allow_enrollment": True,
                                "allow_test": True,
                                "allow_delete": False,
                            }
                            save_offices_config(offices_cfg)
                            st.success(f"✅ '{clean_oid}' பதிவு வெற்றிகரமாக அனுப்பப்பட்டது! Super Admin (Mohanraj) Approve செய்தவுடன் நீங்கள் Login செய்யலாம்.")
    st.stop()

# ==========================================================
# LOGGED-IN USER CONTEXT
# ==========================================================
active_office_cfg = get_active_office_cfg()
_enr_url, _ = get_enrollment_webhook_config()
_gd_url, _gd_fid, _ = get_gdrive_webhook_config()

# ==========================================================
# HOME PAGE: RECTANGULAR MODULE BOXES
# ==========================================================
if st.session_state.app_page == "home":
    offices_all = load_offices_config()
    pending_offices_cnt = sum(1 for o in offices_all.values() if not o.get("approved", True))

    h_info, h_out = st.columns([4.8, 1.2])
    role_badge = "👑 Super Admin (Mohanraj)" if is_super_admin() else "🏢 Office"
    h_info.caption(f"{role_badge} • Active Office: **{active_office_cfg.get('name', get_active_office_id())}**")
    if h_out.button("🚪 Logout", use_container_width=True, key="home_logout_btn"):
        do_logout()

    if is_super_admin() and pending_offices_cnt > 0:
        st.warning(f"⏳ **{pending_offices_cnt}** புதிய அலுவலகப் பதிவு(கள்) உங்கள் ஒப்புதலுக்காகக் காத்திருக்கின்றன — **Admin Panel**-ஐத் திறந்து Approve செய்யவும்.")

    st.markdown('<div class="home-btn-wrap">', unsafe_allow_html=True)
    if is_super_admin():
        c1, c2, c3 = st.columns(3, gap="large")
        with c1:
            if st.button("📝 Enrollment", use_container_width=True, key="home_btn_enrollment"):
                navigate_to_page("enrollment")
        with c2:
            if st.button("🧪 Test", use_container_width=True, key="home_btn_test"):
                navigate_to_page("test")
        with c3:
            adm_lbl = f"👑 Admin Panel ({pending_offices_cnt})" if pending_offices_cnt > 0 else "👑 Admin Panel"
            if st.button(adm_lbl, use_container_width=True, key="home_btn_admin"):
                navigate_to_page("admin")
    else:
        allow_enr = bool(active_office_cfg.get("allow_enrollment", True))
        allow_tst = bool(active_office_cfg.get("allow_test", True))
        _, col_enr, col_test, _ = st.columns([0.6, 2.0, 2.0, 0.6], gap="large")
        with col_enr:
            if allow_enr:
                if st.button("📝 Enrollment", use_container_width=True, key="home_btn_enrollment"):
                    navigate_to_page("enrollment")
        with col_test:
            if allow_tst:
                if st.button("🧪 Test", use_container_width=True, key="home_btn_test"):
                    navigate_to_page("test")
    st.markdown('</div>', unsafe_allow_html=True)

# ==========================================================
# SUPER ADMIN PANEL (Mohanraj — Approvals, Offices & Delete)
# ==========================================================
elif st.session_state.app_page == "admin":
    if not is_super_admin():
        st.error("Super Admin (Mohanraj) அனுமதி தேவை."); st.stop()
    render_top_nav_bar("👑 Super Admin Panel — Mohanraj", "adm")
    offices_cfg = load_offices_config()
    pending_oids = [oid for oid, o in offices_cfg.items() if not o.get("approved", True)]

    adm_t0, adm_t1, adm_t2, adm_t3 = st.tabs([
        f"⏳ Pending Approvals ({len(pending_oids)})",
        "📊 All Offices Overview",
        "➕ Create New Office",
        "⚙️ Edit / Block / Delete Office"
    ])

    with adm_t0:
        if not pending_oids:
            st.success("ஒப்புதலுக்காகக் காத்திருக்கும் புதிய அலுவலகங்கள் எதுவும் இல்லை.")
        else:
            for p_oid in pending_oids:
                po = offices_cfg[p_oid]
                with st.container(border=True):
                    p_l, p_r = st.columns([3.2, 1.8])
                    with p_l:
                        st.markdown(f"**{po.get('name', p_oid)}** (`{p_oid}`) • Prefix: `{po.get('reg_prefix', '-')}`")
                        st.caption(f"Registered: {po.get('registered_at', '-')} | Heading: {po.get('form_heading', '-')}")
                        st.caption(f"Form Webhook: {'✅ Provided' if po.get('enrollment_webhook_url') else '—'} | Drive Backup: {'✅ Provided' if po.get('gdrive_webhook_url') else '—'}")
                    with p_r:
                        b_ap, b_rj = st.columns(2)
                        if b_ap.button("✅ Approve", type="primary", key=f"btn_app_{p_oid}", use_container_width=True):
                            offices_cfg[p_oid]["approved"] = True
                            offices_cfg[p_oid]["active"] = True
                            save_offices_config(offices_cfg)
                            st.toast(f"'{p_oid}' Approve செய்யப்பட்டது!")
                            st.rerun()
                        if b_rj.button("❌ Reject", key=f"btn_rej_{p_oid}", use_container_width=True):
                            del offices_cfg[p_oid]
                            save_offices_config(offices_cfg)
                            st.toast(f"'{p_oid}' நிராகரிக்கப்பட்டது!")
                            st.rerun()

    with adm_t1:
        rows = []
        for oid, o in offices_cfg.items():
            o_tests = load_tests_index(oid)
            total_scans = 0
            for t in o_tests:
                _, h_file, _, _, _ = get_test_paths(t["id"], oid)
                total_scans += len(load_history(h_file))
            status_str = "⏳ Pending" if not o.get("approved", True) else ("✅ Active" if o.get("active", True) else "⛔ Blocked")
            rows.append({
                "Office ID": oid,
                "Office Name": o.get("name", ""),
                "Status": status_str,
                "Reg Prefix": o.get("reg_prefix", ""),
                "Tests": len(o_tests),
                "Total OMR Scans": total_scans,
                "Enrollment": "Yes" if o.get("allow_enrollment", True) else "No",
                "Test": "Yes" if o.get("allow_test", True) else "No",
                "Can Delete": "Yes" if o.get("allow_delete", True) else "No",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True)
        st.divider()
        sw_c1, sw_c2 = st.columns([2.5, 1.5])
        target_oid = sw_c1.selectbox("Switch Active Office (to view/manage their data)", options=list(offices_cfg.keys()), format_func=lambda k: f"{k} — {offices_cfg[k].get('name', '')}", index=list(offices_cfg.keys()).index(get_active_office_id()))
        if sw_c2.button("🔄 Switch to Selected Office", type="primary", use_container_width=True):
            st.session_state.active_office_id = target_oid
            st.session_state.enrolled_df = pd.DataFrame()
            st.session_state.enr_auto_synced = False
            st.session_state.pending_test_id = "__none__"
            st.success(f"Active Office '{offices_cfg[target_oid]['name']}'-ஆக மாற்றப்பட்டது!")
            st.rerun()

    with adm_t2:
        with st.form("create_office_form"):
            nc1, nc2 = st.columns(2)
            new_oid = nc1.text_input("New Office ID (No spaces)*", placeholder="எ.கா: salem_office")
            new_oname = nc2.text_input("Office Name*", placeholder="எ.கா: DECGC Salem")
            nc3, nc4 = st.columns(2)
            new_opwd = nc3.text_input("Login Password*", type="password", placeholder="Enter password")
            new_oprefix = nc4.text_input("Registration Prefix*", placeholder="எ.கா: SLM2027")
            new_ohead = st.text_input("Printable Form Heading*", placeholder="எ.கா: DISTRICT EMPLOYMENT AND CAREER GUIDANCE CENTRE, SALEM")
            new_oenr_url = st.text_input("Google Form Enrollment Webhook URL*", placeholder="https://script.google.com/macros/s/.../exec")
            new_oenr_tok = st.text_input("Enrollment Webhook Token*", placeholder="எ.கா: YOUR_SECRET_TOKEN")
            nc5, nc6 = st.columns(2)
            new_ogd_url = nc5.text_input("Google Drive Backup Webhook URL*", placeholder="https://script.google.com/macros/s/.../exec")
            new_ogd_fid = nc6.text_input("Google Drive Folder ID*", placeholder="எ.கா: 1AbCdEfGhIjKlMnOpQrStUvWxYz")
            p1, p2, p3 = st.columns(3)
            p_enr = p1.checkbox("Allow Enrollment", value=True)
            p_tst = p2.checkbox("Allow Test (OMR)", value=True)
            p_del = p3.checkbox("Allow Delete Scans", value=False)
            if st.form_submit_button("➕ Create Office", type="primary", use_container_width=True):
                sa_user, _ = get_super_admin_credentials()
                clean_oid = re.sub(r"[^a-zA-Z0-9_-]", "", new_oid.strip().lower())
                req_admin = [
                    ("Office ID", clean_oid), ("Office Name", new_oname.strip()), ("Password", new_opwd.strip()),
                    ("Registration Prefix", new_oprefix.strip()), ("Printable Form Heading", new_ohead.strip()),
                    ("Enrollment Webhook URL", new_oenr_url.strip()), ("Enrollment Webhook Token", new_oenr_tok.strip()),
                    ("Drive Backup Webhook URL", new_ogd_url.strip()), ("Drive Folder ID", new_ogd_fid.strip()),
                ]
                miss_adm = [lbl for lbl, val in req_admin if not val]
                if miss_adm:
                    st.error(f"கட்டாய விவரங்களை உள்ளிடவும்: {', '.join(miss_adm)}")
                elif clean_oid in ("admin", sa_user.lower()):
                    st.error("சரியான Office ID-ஐ உள்ளிடவும்.")
                elif clean_oid in offices_cfg:
                    st.error("இந்த Office ID ஏற்கனவே உள்ளது.")
                else:
                    offices_cfg[clean_oid] = {
                        "office_id": clean_oid,
                        "name": new_oname.strip(),
                        "password": new_opwd.strip(),
                        "approved": True,
                        "active": True,
                        "registered_at": datetime.now().strftime("%d-%m-%Y %I:%M %p"),
                        "reg_prefix": new_oprefix.strip(),
                        "form_heading": new_ohead.strip(),
                        "enrollment_webhook_url": new_oenr_url.strip(),
                        "enrollment_webhook_token": new_oenr_tok.strip(),
                        "gdrive_webhook_url": new_ogd_url.strip(),
                        "drive_folder_id": new_ogd_fid.strip(),
                        "allow_enrollment": p_enr,
                        "allow_test": p_tst,
                        "allow_delete": p_del,
                    }
                    save_offices_config(offices_cfg)
                    st.success(f"புதிய அலுவலகம் '{clean_oid}' வெற்றிகரமாக உருவாக்கப்பட்டது!")
                    st.rerun()

    with adm_t3:
        edit_oid = st.selectbox("Select Office to Edit / Delete", options=list(offices_cfg.keys()), format_func=lambda k: f"{k} — {offices_cfg[k].get('name', '')}", key="adm_edit_oid")
        ecfg = offices_cfg[edit_oid]
        with st.form(f"edit_office_form_{edit_oid}"):
            ec1, ec2 = st.columns(2)
            e_name = ec1.text_input("Office Name", value=ecfg.get("name", ""))
            e_pwd = ec2.text_input("Password", value=ecfg.get("password", ""))
            ec3, ec4, ec_ap = st.columns(3)
            e_pref = ec3.text_input("Reg Prefix", value=ecfg.get("reg_prefix", ""))
            e_app = ec_ap.checkbox("Approved", value=bool(ecfg.get("approved", True)))
            e_act = ec4.checkbox("Active (Uncheck to Block)", value=bool(ecfg.get("active", True)))
            e_head = st.text_input("Printable Form Heading", value=ecfg.get("form_heading", ""))
            e_enr_u = st.text_input("Enrollment Webhook URL", value=ecfg.get("enrollment_webhook_url", ""))
            e_enr_t = st.text_input("Enrollment Webhook Token", value=ecfg.get("enrollment_webhook_token", ""))
            ec5, ec6 = st.columns(2)
            e_gd_u = ec5.text_input("Google Drive Webhook URL", value=ecfg.get("gdrive_webhook_url", ""))
            e_gd_f = ec6.text_input("Google Drive Folder ID", value=ecfg.get("drive_folder_id", ""))
            ep1, ep2, ep3 = st.columns(3)
            e_allow_enr = ep1.checkbox("Allow Enrollment", value=bool(ecfg.get("allow_enrollment", True)))
            e_allow_tst = ep2.checkbox("Allow Test", value=bool(ecfg.get("allow_test", True)))
            e_allow_del = ep3.checkbox("Allow Delete Scans", value=bool(ecfg.get("allow_delete", True)))
            if st.form_submit_button("💾 Save Office Changes", type="primary", use_container_width=True):
                offices_cfg[edit_oid].update({
                    "name": e_name.strip(), "password": e_pwd.strip(), "approved": e_app, "active": e_act,
                    "reg_prefix": e_pref.strip(), "form_heading": e_head.strip(),
                    "enrollment_webhook_url": e_enr_u.strip(), "enrollment_webhook_token": e_enr_t.strip(),
                    "gdrive_webhook_url": e_gd_u.strip(), "drive_folder_id": e_gd_f.strip(),
                    "allow_enrollment": e_allow_enr, "allow_test": e_allow_tst, "allow_delete": e_allow_del,
                })
                save_offices_config(offices_cfg)
                st.success(f"'{edit_oid}' விவரங்கள் சேமிக்கப்பட்டன!")
                st.rerun()

        st.divider()
        with st.container(border=True):
            st.markdown(f"#### 🗑️ Delete Office Permanently (`{edit_oid}`)")
            if edit_oid == "cbe_office":
                st.info("🛡️ Main Office (`cbe_office`) பாதுகாக்கப்பட்டுள்ளது — இதை நீக்க முடியாது.")
            else:
                st.caption("இதை நீக்கினால் இந்த அலுவலகத்தின் Login மற்றும் இந்த App-ல் உள்ள local தரவுகள் மட்டுமே அழியும் (அவர்களுடைய Google Drive கோப்புகள் அழியாது).")
                confirm_del = st.checkbox(f"ஆம், '{ecfg.get('name', edit_oid)}' (`{edit_oid}`)-ஐ நிரந்தரமாக நீக்க உறுதிப்படுத்துகிறேன்.", key=f"chk_del_{edit_oid}")
                if st.button(f"🗑️ Delete '{edit_oid}'", disabled=(not confirm_del), use_container_width=True, key=f"btn_del_office_{edit_oid}"):
                    ok_d, msg_d = delete_office_account(edit_oid)
                    if ok_d:
                        st.toast(msg_d)
                        st.rerun()
                    else:
                        st.error(msg_d)

# ==========================================================
# MODULE A: ENROLLMENT (3 Direct Tabs + Split-Screen Preview)
# ==========================================================
elif st.session_state.app_page == "enrollment":
    render_top_nav_bar("📝 Enrollment", "enr")

    st.session_state.setdefault("enrolled_df", pd.DataFrame())
    oid_key = get_active_office_id()
    if st.session_state.get("_enr_loaded_oid") != oid_key:
        st.session_state.enr_reg_prefix = active_office_cfg.get("reg_prefix", "")
        st.session_state.enr_start_num = 1
        st.session_state.enr_form_heading = active_office_cfg.get("form_heading", "")
        st.session_state._enr_loaded_oid = oid_key

    # Auto-Sync on wake-up
    if _enr_url and st.session_state.enrolled_df.empty and not st.session_state.get("enr_auto_synced"):
        with st.spinner("Google Form-லிருந்து மாணவர் விவரங்கள் Auto-Sync ஆகின்றன..."):
            df_auto, auto_msg = fetch_enrollment_records_from_webhook()
            if df_auto is not None:
                st.session_state.enrolled_df = df_auto
                st.toast(f"📋 {auto_msg}")
        st.session_state["enr_auto_synced"] = True

    with st.expander("⚙️ Enrollment Settings, Google Form Sync & CSV Upload", expanded=st.session_state.enrolled_df.empty):
        sc1, sc2, sc3 = st.columns([1.2, 0.8, 2.4])
        sc1.text_input("Registration Prefix", key="enr_reg_prefix")
        sc2.number_input("Start Number", min_value=1, step=1, key="enr_start_num")
        sc3.text_input("Printable Form Heading", key="enr_form_heading")

        ac1, ac2 = st.columns([1.5, 2.5])
        with ac1:
            if st.button("🔄 Sync Now from Google Form", type="primary", use_container_width=True):
                with st.spinner("Google Form-லிருந்து மாணவர் விவரங்கள் Sync ஆகின்றன..."):
                    df_sync, sync_msg = fetch_enrollment_records_from_webhook()
                    if df_sync is not None:
                        st.session_state.enrolled_df = df_sync
                        st.success(sync_msg)
                    else:
                        st.error(sync_msg)
        with ac2:
            enr_csv = st.file_uploader("Upload Google Sheet CSV (Backup)", type=["csv"], key="enr_csv_uploader", label_visibility="collapsed")
            if enr_csv is not None:
                st.session_state.enrolled_df = pd.read_csv(enr_csv, dtype=str).fillna("")
                st.success(f"{len(st.session_state.enrolled_df)} பதிவுகள் CSV-லிருந்து ஏற்றப்பட்டன.")

    reg_prefix = st.session_state.enr_reg_prefix
    start_num = st.session_state.enr_start_num
    form_heading = st.session_state.enr_form_heading

    df_enr = st.session_state.enrolled_df.copy()
    total_enrolled = len(df_enr)
    if total_enrolled > 0 and "Study_Circle_Reg_No" not in df_enr.columns:
        df_enr.insert(0, "Study_Circle_Reg_No", [f"{reg_prefix}{int(start_num) + i:04d}" for i in range(total_enrolled)])

    def _render_enr_filters(base_df, tab_key, stacked=False):
        date_col_name, parsed_dates = _detect_enrollment_date_series(base_df)
        filtered = base_df.copy()
        if stacked:
            if date_col_name is not None:
                valid_dates = sorted(d for d in parsed_dates.dropna().unique())
                df_mode = st.selectbox("📅 Date Filter", ["All Dates", "Specific Date", "Date Range"], key=f"enr_df_{tab_key}")
                if df_mode == "Specific Date" and valid_dates:
                    picked_d = st.date_input("Select Date", value=valid_dates[-1], format="DD/MM/YYYY", key=f"enr_sd_{tab_key}")
                    filtered = filtered[parsed_dates == picked_d]
                elif df_mode == "Date Range" and valid_dates:
                    dr1, dr2 = st.columns(2)
                    d_from = dr1.date_input("From Date", value=valid_dates[0], format="DD/MM/YYYY", key=f"enr_fd_{tab_key}")
                    d_to = dr2.date_input("To Date", value=valid_dates[-1], format="DD/MM/YYYY", key=f"enr_td_{tab_key}")
                    filtered = filtered[(parsed_dates >= d_from) & (parsed_dates <= d_to)]
            q = st.text_input("🔎 Search Name / Reg No / Mobile", placeholder="Type & press Enter...", key=f"enr_q_{tab_key}")
            if q.strip():
                ql = q.strip().lower()
                mask = filtered.astype(str).apply(lambda col: col.str.lower().str.contains(ql, regex=False, na=False)).any(axis=1)
                filtered = filtered[mask]
        else:
            fc1, fc2 = st.columns([1.4, 2.0])
            with fc1:
                if date_col_name is not None:
                    valid_dates = sorted(d for d in parsed_dates.dropna().unique())
                    df_mode = st.selectbox("📅 Date Filter", ["All Dates", "Specific Date", "Date Range"], key=f"enr_df_{tab_key}")
                    if df_mode == "Specific Date" and valid_dates:
                        picked_d = st.date_input("Select Date", value=valid_dates[-1], format="DD/MM/YYYY", key=f"enr_sd_{tab_key}")
                        filtered = filtered[parsed_dates == picked_d]
                    elif df_mode == "Date Range" and valid_dates:
                        dr1, dr2 = st.columns(2)
                        d_from = dr1.date_input("From Date", value=valid_dates[0], format="DD/MM/YYYY", key=f"enr_fd_{tab_key}")
                        d_to = dr2.date_input("To Date", value=valid_dates[-1], format="DD/MM/YYYY", key=f"enr_td_{tab_key}")
                        filtered = filtered[(parsed_dates >= d_from) & (parsed_dates <= d_to)]
                else:
                    st.caption("📅 Date Filter: Timestamp / Date column காணப்படவில்லை.")
            with fc2:
                q = st.text_input("🔎 Search by Name / Reg No / Mobile (Press Enter)", placeholder="Type student name, reg no, or mobile...", key=f"enr_q_{tab_key}")
                if q.strip():
                    ql = q.strip().lower()
                    mask = filtered.astype(str).apply(lambda col: col.str.lower().str.contains(ql, regex=False, na=False)).any(axis=1)
                    filtered = filtered[mask]
        return filtered

    def _student_label_map(sub_df):
        labels = {}
        for _, r in sub_df.iterrows():
            rd = r.to_dict()
            reg = str(rd.get("Study_Circle_Reg_No", "")).strip()
            nm = _pick_field(rd, ["full name", "candidate name", "student name", "name"], exclude=["father", "mother", "parent", "guardian", "course", "centre"]) or "CANDIDATE"
            mb = _pick_field(rd, ["mobile", "phone", "whatsapp", "contact"], exclude=["parent", "guardian", "father", "mother"])
            labels[reg] = f"{reg} — {nm}" + (f" ({mb})" if mb else "")
        return labels

    if total_enrolled == 0:
        st.info("மேலே உள்ள **Sync Now from Google Form** பட்டனை அழுத்தவும் அல்லது CSV கோப்பை Upload செய்யவும்.")
    else:
        tab_list, tab_id, tab_a4 = st.tabs([f"📋 Total Enrolled Students ({total_enrolled})", "🪪 ID Card", "🖨️ A4 Form"])

        with tab_list:
            view_list = _render_enr_filters(df_enr, "list", stacked=False)
            st.caption(f"Showing **{len(view_list)}** of **{total_enrolled}** enrolled students")
            st.dataframe(view_list, use_container_width=True, height=340)
            dl_e1, dl_e2 = st.columns(2)
            dl_e1.download_button("📥 Download Filtered List (CSV)", view_list.to_csv(index=False).encode("utf-8"), f"enrolled_students_{datetime.now().strftime('%Y%m%d')}.csv", "text/csv", use_container_width=True)
            if dl_e2.button("➡️ Send List to Active Test OMR Candidates", use_container_width=True, key="btn_send_to_omr"):
                avail_tests = load_tests_index()
                target_tid = st.session_state.get("test_selector", "")
                if not target_tid or target_tid == "__none__":
                    target_tid = avail_tests[0]["id"] if avail_tests else ""
                if not target_tid:
                    st.warning("முதலில் **Test** பகுதியில் ஒரு புதிய Test-ஐ உருவாக்கவும்.")
                else:
                    _, _, _, target_cand_csv, _ = get_test_paths(target_tid)
                    view_list.to_csv(target_cand_csv, index=False)
                    st.success("மாணவர் பட்டியல் Active Test-ன் OMR Candidates-ஆக இணைக்கப்பட்டது!")

        with tab_id:
            id_left, id_right = st.columns([1.25, 1.75], gap="large")
            with id_left:
                view_id = _render_enr_filters(df_enr, "id", stacked=True)
                if view_id.empty:
                    st.warning("தேடிய பெயர் / தேதிக்குப் பொருந்தும் மாணவர் இல்லை.")
                    sel_reg_id, id_card_html = None, None
                else:
                    st.caption(f"Matched **{len(view_id)}** student(s)")
                    lbl_map_id = _student_label_map(view_id)
                    sel_reg_id = st.selectbox("Select Student", options=list(lbl_map_id.keys()), format_func=lambda k: lbl_map_id[k], key="enr_sel_reg_id_tab")
                    theme_labels = {"sunset_plum": "Sunset Violet & Coral", "royal_indigo": "Royal Indigo", "emerald_pro": "Emerald Pro", "ocean_sky": "Ocean Sky"}
                    card_theme = st.selectbox("ID Card Theme", list(theme_labels.keys()), format_func=lambda k: theme_labels[k], key="enr_card_theme_tab")
                    sel_row_id = view_id[view_id["Study_Circle_Reg_No"] == sel_reg_id].iloc[0].to_dict()
                    id_card_html = build_trendy_id_card_html(form_heading, sel_reg_id, sel_row_id, theme=card_theme)
                    st.download_button(f"📥 Download QR ID Card ({sel_reg_id})", id_card_html.encode("utf-8"), f"{sel_reg_id}_QR_ID_Card.html", "text/html", type="primary", use_container_width=True)
                    batch_html = "".join(build_trendy_id_card_html(form_heading, r["Study_Circle_Reg_No"], r.to_dict(), theme=card_theme) for _, r in view_id.head(20).iterrows())
                    st.download_button(f"📦 Download Batch QR ID Cards ({min(20, len(view_id))} Students)", batch_html.encode("utf-8"), "batch_qr_id_cards.html", "text/html", use_container_width=True)
            with id_right:
                if id_card_html:
                    components.html(id_card_html, height=370, scrolling=False)

        with tab_a4:
            a4_left, a4_right = st.columns([1.15, 2.05], gap="large")
            with a4_left:
                view_a4 = _render_enr_filters(df_enr, "a4", stacked=True)
                if view_a4.empty:
                    st.warning("தேடிய பெயர் / தேதிக்குப் பொருந்தும் மாணவர் இல்லை.")
                    sel_reg_a4, form_html = None, None
                else:
                    st.caption(f"Matched **{len(view_a4)}** student(s)")
                    lbl_map_a4 = _student_label_map(view_a4)
                    sel_reg_a4 = st.selectbox("Select Student", options=list(lbl_map_a4.keys()), format_func=lambda k: lbl_map_a4[k], key="enr_sel_reg_a4_tab")
                    sel_row_a4 = view_a4[view_a4["Study_Circle_Reg_No"] == sel_reg_a4].iloc[0].to_dict()
                    form_html = build_printable_enrollment_form_html(form_heading, sel_reg_a4, sel_row_a4)
                    st.download_button(f"📥 Download Printable A4 Form ({sel_reg_a4})", form_html.encode("utf-8"), f"{sel_reg_a4}_enrollment_form.html", "text/html", type="primary", use_container_width=True)
                    st.caption("💡 பதிவிறக்கிய HTML கோப்பை Chrome-ல் திறந்து **Ctrl + P** அழுத்தி A4 Print எடுக்கலாம்.")
            with a4_right:
                if form_html:
                    components.html(form_html, height=760, scrolling=True)

# ==========================================================
# MODULE B: TEST / OMR EVALUATION (CSV Fix + Delete Key + Auto Re-Eval)
# ==========================================================
elif st.session_state.app_page == "test":
    render_top_nav_bar("🧪 Test (OMR Evaluation)", "test")

    tests_list = load_tests_index()
    test_ids = [t["id"] for t in tests_list]
    id_to_name = {t["id"]: t["name"] for t in tests_list}
    id_to_date = {t["id"]: t.get("exam_date", "").strip() for t in tests_list}
    wh_url, wh_fid, wh_err = get_gdrive_webhook_config()

    select_options = ["__none__"] + test_ids
    if "pending_test_id" in st.session_state:
        st.session_state.test_selector = st.session_state.pop("pending_test_id")
    if "test_selector" not in st.session_state or st.session_state.test_selector not in select_options:
        st.session_state.test_selector = "__none__"

    prev_tid = st.session_state.get("_last_active_tid", "__none__")
    active_test_id = st.selectbox("Active Test தேர்ந்தெடுக்கவும்", options=select_options, format_func=lambda tid: "-- Select a Test --" if tid == "__none__" else (f"{id_to_name[tid]} ({id_to_date[tid]})" if id_to_date[tid] else id_to_name[tid]), key="test_selector")
    if active_test_id != prev_tid:
        if prev_tid != "__none__" or active_test_id != "__none__":
            st.session_state.nav_history.append({"app_page": "test", "test_selector": prev_tid, "current_tab": st.session_state.get("current_tab", "hd_cam")})
        st.session_state._last_active_tid = active_test_id

    if active_test_id == "__none__":
        st.info("மேலே உள்ள Dropdown-ல் ஒரு Test-ஐத் தேர்ந்தெடுக்கவும் அல்லது கீழே புதிய Test-ஐ உருவாக்கவும்.")
        with st.container(border=True):
            st.markdown("#### ➕ புதிய Test உருவாக்க")
            nt_c1, nt_c2 = st.columns([2, 1])
            new_t_name = nt_c1.text_input("புதிய Test பெயர்", placeholder="எ.கா: State Level Mock Test 1", key="empty_new_t_name")
            new_t_date = nt_c2.date_input("Date of Examination", value=datetime.now().date(), format="DD/MM/YYYY", key="empty_new_t_date")
            if st.button("➕ Create New Test", type="primary", use_container_width=True, key="empty_create_t_btn"):
                if new_t_name.strip():
                    push_nav_snapshot()
                    st.session_state.pending_test_id = create_new_test(new_t_name, exam_date=new_t_date.strftime("%d-%m-%Y"))
                    st.rerun()
                else:
                    st.warning("Test பெயரை டைப் செய்யவும்.")
    else:
        active_test_name, active_test_date = id_to_name[active_test_id], id_to_date[active_test_id]
        TEST_DIR, HISTORY_FILE, SAVED_KEY_FILE, SAVED_CAND_CSV, TEST_LAYOUT_FILE = get_test_paths(active_test_id)

        auto_restored_key = f"auto_restored_{get_active_office_id()}_{active_test_id}"
        if wh_url and wh_fid and not st.session_state.get(auto_restored_key):
            if not load_history(HISTORY_FILE):
                with st.spinner("Google Drive-லிருந்து பழைய OMR பதிவுகள் Auto-Restore ஆகின்றன..."):
                    ok_ar, msg_ar = restore_test_from_gdrive(active_test_id, HISTORY_FILE)
                    if ok_ar: st.toast(f"☁️ {msg_ar}")
            st.session_state[auto_restored_key] = True

        ACTIVE_LAYOUT = get_active_layout(TEST_DIR)
        MAX_LAYOUT_Q = int(ACTIVE_LAYOUT.get("total_questions", len(ACTIVE_LAYOUT.get("questions", {})) or 200))

        def _parse_answer_key_file(fpath):
            if not os.path.exists(fpath): return None, "nokey"
            try:
                with open(fpath, "rb") as kf:
                    h_val = hashlib.md5(kf.read()).hexdigest()[:8]
                df_k = pd.read_csv(fpath)
                df_k.columns = [c.strip().lower() for c in df_k.columns]
                parsed = {int(row[df_k.columns[0]]): str(row[df_k.columns[1]]).strip().upper() for _, row in df_k.iterrows()}
                return parsed, h_val
            except Exception:
                return None, "nokey"

        answer_key, key_hash = _parse_answer_key_file(SAVED_KEY_FILE)
        key_reset_state = f"key_up_reset_{active_test_id}"
        st.session_state.setdefault(key_reset_state, 0)

        # Read scanner values first (using session defaults so Answer Key upload can auto re-evaluate)
        cur_mpq = float(st.session_state.get(f"mpq_{active_test_id}", 1.5))
        cur_inv_set = parse_invalid_questions_text(st.session_state.get(f"invalid_qs_{active_test_id}", ""))

        with st.expander("⚙️ Test Manager, Answer Key & Scanner Settings", expanded=(answer_key is None)):
            set_t1, set_t2, set_t3 = st.tabs(["📋 Test Manager", "🔑 Answer Key & Candidates", "🎛️ Scanner & Drive"])
            with set_t1:
                tc_a, tc_b = st.columns(2)
                with tc_a:
                    new_t_name = st.text_input("புதிய Test பெயர்", placeholder="எ.கா: Mock Test 2")
                    new_t_date = st.date_input("Date of Examination", value=datetime.now().date(), format="DD/MM/YYYY", key="new_test_exam_date_input")
                    if st.button("➕ Create New Test", type="primary", use_container_width=True):
                        if new_t_name.strip():
                            push_nav_snapshot()
                            st.session_state.pending_test_id = create_new_test(new_t_name, exam_date=new_t_date.strftime("%d-%m-%Y"))
                            st.rerun()
                        else:
                            st.warning("Test பெயரை டைப் செய்யவும்.")
                with tc_b:
                    try: default_edit_dt = datetime.strptime(active_test_date, "%d-%m-%Y").date() if active_test_date else datetime.now().date()
                    except Exception: default_edit_dt = datetime.now().date()
                    edit_t_date = st.date_input("Update Exam Date", value=default_edit_dt, format="DD/MM/YYYY", key=f"edit_exam_date_{active_test_id}")
                    if st.button("📅 Update Exam Date", use_container_width=True, key=f"btn_upd_date_{active_test_id}"):
                        update_test_exam_date(active_test_id, edit_t_date.strftime("%d-%m-%Y"))
                        st.toast("தேர்வுத் தேதி புதுப்பிக்கப்பட்டது!"); st.rerun()
                    if can_delete_scans() and st.button(f"🗑️ Delete '{active_test_name}'", use_container_width=True):
                        st.session_state.pending_test_id = delete_test(active_test_id); st.rerun()

            with set_t2:
                kc1, kc2 = st.columns(2)
                with kc1:
                    uploaded_key = st.file_uploader(
                        f"Upload / Replace CSV Answer Key for '{active_test_name}' (CSV Only)",
                        type=["csv"],
                        key=f"key_uploader_{active_test_id}_{st.session_state[key_reset_state]}"
                    )
                    if uploaded_key is not None:
                        with open(SAVED_KEY_FILE, "wb") as kf:
                            kf.write(uploaded_key.getvalue())
                        new_ak, _ = _parse_answer_key_file(SAVED_KEY_FILE)
                        reeval_cnt = reevaluate_saved_scans_with_new_key(
                            TEST_DIR, HISTORY_FILE, new_ak,
                            marks_per_q=cur_mpq, invalid_questions=cur_inv_set,
                            test_id=active_test_id, test_name=active_test_name, exam_date=active_test_date
                        )
                        st.session_state[key_reset_state] += 1
                        if reeval_cnt > 0:
                            st.toast(f"✅ புதிய Answer Key சேமிக்கப்பட்டு, {reeval_cnt} பழைய OMR தாள்கள் தானாக Re-Evaluate செய்யப்பட்டன!")
                        else:
                            st.toast(f"✅ '{active_test_name}' Answer Key சேமிக்கப்பட்டது!")
                        st.rerun()

                    if answer_key:
                        st.info(f"✅ Active Key: **{len(answer_key)}** கேள்விகள் தயார்")
                        ak_b1, ak_b2 = st.columns(2)
                        if ak_b1.button("🗑️ Remove Answer Key", use_container_width=True, key=f"btn_rm_key_{active_test_id}"):
                            if os.path.exists(SAVED_KEY_FILE):
                                os.remove(SAVED_KEY_FILE)
                            st.session_state[key_reset_state] += 1
                            st.toast("Answer Key நீக்கப்பட்டது! இப்போது புதிய CSV-ஐ Upload செய்யலாம்.")
                            st.rerun()
                        if ak_b2.button("🔄 Re-Evaluate Saved Scans", use_container_width=True, key=f"btn_reeval_{active_test_id}"):
                            cnt_re = reevaluate_saved_scans_with_new_key(
                                TEST_DIR, HISTORY_FILE, answer_key,
                                marks_per_q=cur_mpq, invalid_questions=cur_inv_set,
                                test_id=active_test_id, test_name=active_test_name, exam_date=active_test_date
                            )
                            st.toast(f"🔄 {cnt_re} OMR தாள்கள் மீண்டும் மதிப்பீடு செய்யப்பட்டன!")
                            st.rerun()
                    else:
                        st.warning(f"'{active_test_name}'-க்கு Answer Key Upload செய்யவில்லை.")

                with kc2:
                    uploaded_cands = st.file_uploader("Google Form Candidates CSV (Optional)", type=["csv"], key=f"cand_uploader_{active_test_id}")
                    if uploaded_cands is not None:
                        with open(SAVED_CAND_CSV, "wb") as cf: cf.write(uploaded_cands.getvalue())
                        st.success("Candidates பட்டியல் புதுப்பிக்கப்பட்டது!")

            with set_t3:
                sc_1, sc_2, sc_3 = st.columns(3)
                default_q_count = min(MAX_LAYOUT_Q, max(answer_key.keys())) if answer_key else MAX_LAYOUT_Q
                eval_q_count = int(sc_1.number_input(f"Questions (Max: {MAX_LAYOUT_Q})", min_value=1, max_value=MAX_LAYOUT_Q, value=int(default_q_count), step=1, key=f"eval_q_{active_test_id}_{MAX_LAYOUT_Q}_{key_hash}"))
                marks_per_q = sc_2.number_input("Marks per Question", min_value=0.5, max_value=5.0, value=1.5, step=0.5, key=f"mpq_{active_test_id}")
                sensitivity = sc_3.slider("Shading Sensitivity", 0.25, 0.75, 0.45, 0.05, key=f"sens_{active_test_id}")
                invalid_q_raw = st.text_input("Invalid / Grace Questions — Full Marks to All (Optional)", placeholder="எ.கா: 12, 45, 88 (அல்லது Answer Key CSV-ல் INVALID / * எனப் போடலாம்)", key=f"invalid_qs_{active_test_id}")
                invalid_q_set = parse_invalid_questions_text(invalid_q_raw)
                if invalid_q_set:
                    st.caption(f"✅ Grace Marks வழங்கப்படும் கேள்விகள் ({len(invalid_q_set)}): {', '.join(str(x) for x in sorted(invalid_q_set))}")
                mode_choice = st.radio("OMR Print Mode", ["Color Print (Pink/Magenta OMR)", "Black & White / Photocopy"], horizontal=True, key=f"pmode_{active_test_id}")
                print_mode = "color" if "Color" in mode_choice else "bw"
                if wh_url and wh_fid:
                    if st.button("⬇️ Restore Scans from Google Drive", use_container_width=True):
                        with st.spinner("Google Drive-லிருந்து Restore ஆகிறது..."):
                            ok_r, msg_r = restore_test_from_gdrive(active_test_id, HISTORY_FILE)
                        if ok_r: st.success(msg_r); st.rerun()
                        else: st.warning(msg_r)

        candidates_lookup = build_candidates_lookup(ACTIVE_LAYOUT, SAVED_CAND_CSV)
        inv_sig = "-".join(str(x) for x in sorted(invalid_q_set)) if invalid_q_set else "none"
        settings_sig = f"{get_active_office_id()}_{active_test_id}_{key_hash}_{MAX_LAYOUT_Q}_{eval_q_count}_{print_mode}_{sensitivity}_{marks_per_q}_{inv_sig}"
        saved_records = load_history(HISTORY_FILE)
        pending_count = sum(1 for r in saved_records if not r.get("Candidate Name", "").strip())

        tc1, tc2, tc3 = st.columns(3)
        tc1.markdown(f"<div class='ad-card'><div><div class='ad-card-lbl'>ACTIVE EXAM</div><div class='ad-card-val' style='font-size:20px;'>{_esc(active_test_name)}</div><div class='ad-card-sub'>{_esc(active_test_date or 'Date not set')} &bull; {eval_q_count}/{MAX_LAYOUT_Q} Qs</div></div></div>", unsafe_allow_html=True)
        tc2.markdown(f"<div class='ad-card coral'><div><div class='ad-card-lbl'>TOTAL SCANNED SHEETS</div><div class='ad-card-val'>{len(saved_records)}</div><div class='ad-card-sub'>Evaluated &amp; Saved</div></div></div>", unsafe_allow_html=True)
        tc3.markdown(f"<div class='ad-card amber'><div><div class='ad-card-lbl'>PENDING NAME ENTRY</div><div class='ad-card-val'>{pending_count}</div><div class='ad-card-sub'>Quick Inline Edit Ready</div></div></div>", unsafe_allow_html=True)
        st.write("")

        NAV_OPTIONS = ["hd_cam", "gallery", "saved", "gen"]
        if "current_tab" not in st.session_state or st.session_state.current_tab not in NAV_OPTIONS:
            st.session_state.current_tab = "hd_cam"
        picked_tab = st.radio("Navigation", options=NAV_OPTIONS, index=NAV_OPTIONS.index(st.session_state.current_tab), format_func=lambda k: {"hd_cam": "📸 HD Camera", "gallery": "📁 Gallery / PDF Upload", "saved": f"📂 Saved Scans ({len(saved_records)})", "gen": "🖨️ Generate Custom OMR"}[k], horizontal=True, label_visibility="collapsed", key="nav_radio_widget")
        if picked_tab != st.session_state.current_tab:
            push_nav_snapshot()
            st.session_state.current_tab = picked_tab
        active_nav = st.session_state.current_tab
        st.divider()

        def process_image_bytes(raw_bytes):
            img = cv2.imdecode(np.frombuffer(raw_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None: return None, None
            summary, annotated_img, name_strip_img, bc_data = evaluate_omr(img, answer_key, ACTIVE_LAYOUT, candidates_lookup, eval_q_count, print_mode, sensitivity, marks_per_q, invalid_questions=invalid_q_set)
            if summary is None: return None, None
            reg_no, cand_name = bc_data.get("reg_no", "").strip(), bc_data.get("name", "").strip()
            img_hash = hashlib.md5(raw_bytes).hexdigest()[:12]
            return upsert_scan_record(TEST_DIR, HISTORY_FILE, f"{reg_no}_{img_hash}" if reg_no else img_hash, reg_no, cand_name, summary, annotated_img, name_strip_img, settings_sig, test_id=active_test_id, test_name=active_test_name, exam_date=active_test_date)

        def expand_uploaded_files_to_images(uploaded_files):
            st.session_state.setdefault("pdf_pages_cache", {})
            expanded_items, pdf_errors = [], []
            for f_obj in uploaded_files:
                fname, raw_b = f_obj.name, f_obj.getvalue()
                if fname.lower().endswith(".pdf"):
                    if fitz is None: pdf_errors.append(f"**{fname}**: `pymupdf` தேவை."); continue
                    pdf_md5 = hashlib.md5(raw_b).hexdigest()
                    if pdf_md5 not in st.session_state.pdf_pages_cache:
                        try:
                            doc = fitz.open(stream=raw_b, filetype="pdf"); mat = fitz.Matrix(200.0 / 72.0, 200.0 / 72.0)
                            st.session_state.pdf_pages_cache[pdf_md5] = [doc.load_page(i).get_pixmap(matrix=mat, alpha=False).tobytes("png") for i in range(len(doc))]
                            doc.close()
                        except Exception as err:
                            pdf_errors.append(f"**{fname}**: PDF பிழை ({err})."); continue
                    pages = st.session_state.pdf_pages_cache.get(pdf_md5, [])
                    for p_idx, page_png in enumerate(pages, 1):
                        expanded_items.append((f"{fname} (Page {p_idx}/{len(pages)})", page_png))
                else:
                    expanded_items.append((fname, raw_b))
            return expanded_items, pdf_errors

        def render_inline_details_editor(rec, key_prefix, current_tab_lock):
            col_img, col_form = st.columns([1.2, 2.8])
            with col_img:
                sp = os.path.join(TEST_DIR, rec.get("strip_file", ""))
                if rec.get("strip_file") and os.path.exists(sp): st.image(sp, caption="Candidate Box", use_container_width=True)
            with col_form:
                reg_val = rec.get("Reg No", "").strip()
                if reg_val: st.caption(f"✅ ID: **{reg_val}** (தேவைப்பட்டால் கீழே எடிட் செய்யலாம்)")
                else: st.caption("⚠️ Barcode தெளிவாகப் படிக்கப்படவில்லை — கீழே Reg / Spot ID-ஐ உள்ளிடவும்.")
                r1, r2 = st.columns([1.2, 2.8])
                in_reg = r1.text_input("Reg / Spot ID", value=reg_val, key=f"{key_prefix}_reg_{active_test_id}_{rec['id']}")
                in_name = r2.text_input("Candidate Name", value=rec.get("Candidate Name", ""), key=f"{key_prefix}_name_{active_test_id}_{rec['id']}")
                f1, f2, f3, f4, f5 = st.columns([1.7, 1.7, 1.2, 1.1, 1.0])
                in_mobile = f1.text_input("Mobile No", value=rec.get("Mobile No", ""), key=f"{key_prefix}_mob_{active_test_id}_{rec['id']}")
                in_dob = f2.text_input("DOB (DD/MM/YYYY)", value=rec.get("Date of Birth", ""), key=f"{key_prefix}_dob_{active_test_id}_{rec['id']}")
                cur_gen = rec.get("Gender", ""); gen_opts = GENDER_LIST if cur_gen in GENDER_LIST else [cur_gen] + GENDER_LIST
                in_gender = f3.selectbox("Gender", options=gen_opts, index=gen_opts.index(cur_gen), key=f"{key_prefix}_gen_{active_test_id}_{rec['id']}")
                cur_comm = rec.get("Community", ""); comm_opts = COMMUNITY_LIST if cur_comm in COMMUNITY_LIST else [cur_comm] + COMMUNITY_LIST
                in_comm = f4.selectbox("Community", options=comm_opts, index=comm_opts.index(cur_comm), key=f"{key_prefix}_comm_{active_test_id}_{rec['id']}")
                cur_pstm = rec.get("PSTM", ""); pstm_opts = PSTM_LIST if cur_pstm in PSTM_LIST else [cur_pstm] + PSTM_LIST
                in_pstm = f5.selectbox("PSTM", options=pstm_opts, index=pstm_opts.index(cur_pstm), key=f"{key_prefix}_pstm_{active_test_id}_{rec['id']}")
                if st.button("Save Candidate Details", type="primary", key=f"{key_prefix}_save_{active_test_id}_{rec['id']}", use_container_width=True):
                    st.session_state.current_tab = current_tab_lock
                    update_candidate_info(HISTORY_FILE, rec["id"], in_reg, in_name, in_mobile, in_dob, in_gender, in_comm, in_pstm, test_id=active_test_id, test_name=active_test_name, exam_date=active_test_date)
                    st.toast(f"'{in_name.strip() or in_reg.strip()}' விவரங்கள் சேமிக்கப்பட்டன!"); st.rerun()

        def render_swipeable_result_carousel(records_list, state_key_prefix, current_tab_lock, ranked_sorted=None, extra_note="", allow_delete=False, dup_lookup=None):
            total = len(records_list)
            if total == 0: return
            idx_key = f"{state_key_prefix}_idx_{active_test_id}"
            st.session_state[idx_key] = max(0, min(total - 1, st.session_state.get(idx_key, 0)))
            cur_idx = st.session_state[idx_key]
            rec = records_list[cur_idx]
            rec_q = int(rec.get("Total Questions") or eval_q_count)
            nav_prev, nav_mid, nav_next = st.columns([1.1, 2.8, 1.1])
            if nav_prev.button("⬅️ Previous", key=f"{state_key_prefix}_prev_{active_test_id}_{cur_idx}", disabled=(cur_idx <= 0), use_container_width=True):
                st.session_state.current_tab = current_tab_lock; st.session_state[idx_key] = cur_idx - 1; st.rerun()
            sel_idx = nav_mid.selectbox("Candidate Result Selector", options=list(range(total)), index=cur_idx, format_func=lambda i: f"{i+1}/{total} — {format_record_title(records_list[i])} ({records_list[i]['Total Marks']} Marks)", label_visibility="collapsed", key=f"{state_key_prefix}_jump_{active_test_id}_{cur_idx}")
            if sel_idx != cur_idx:
                st.session_state.current_tab = current_tab_lock; st.session_state[idx_key] = sel_idx; st.rerun()
            if nav_next.button("Next ➡️", type="primary", key=f"{state_key_prefix}_next_{active_test_id}_{cur_idx}", disabled=(cur_idx >= total - 1), use_container_width=True):
                st.session_state.current_tab = current_tab_lock; st.session_state[idx_key] = cur_idx + 1; st.rerun()

            render_swipe_gesture_pad(cur_idx, total, f"{format_record_title(rec)}  |  Marks: {rec['Total Marks']} ({rec['Correct']}/{rec_q})")
            with st.container(border=True):
                if dup_lookup and dup_lookup.get(rec["id"]): st.warning(format_duplicate_alert_text(dup_lookup[rec["id"]], rec["Total Marks"]))
                m1, m2, m3, m4, m5, m6, m7 = st.columns(7)
                m1.metric("Correct", f"{rec['Correct']}/{rec_q}"); m2.metric("Invalid/Grace", rec.get("Invalid / Grace", 0)); m3.metric("Wrong", rec["Wrong"]); m4.metric("Double Shaded", rec["Double Shaded"]); m5.metric("Option E", rec["Option E"]); m6.metric("Unanswered", rec["Unanswered"]); m7.metric("Marks", rec["Total Marks"])
                render_inline_details_editor(rec, f"{state_key_prefix}_card", current_tab_lock)
                if ranked_sorted is not None:
                    cand_rank = next((i + 1 for i, r in enumerate(ranked_sorted) if r["id"] == rec["id"]), None)
                    render_single_persistent_whatsapp_button(active_test_id, rec, build_whatsapp_result_url(rec, active_test_name, exam_date=active_test_date, rank=cand_rank, total_q=rec_q, marks_per_q=marks_per_q, extra_note=extra_note))
                if st.checkbox("Show Annotated OMR Sheet", value=True, key=f"{state_key_prefix}_show_img_{active_test_id}_{rec['id']}"):
                    img_path = os.path.join(TEST_DIR, rec.get("img_file", ""))
                    if os.path.exists(img_path): st.image(img_path, caption="Green: Correct | Cyan: Invalid/Grace | Red: Wrong | Orange: Double-Shaded | Blue: Actual Key | Grey: Option E", use_container_width=True)
                if allow_delete:
                    safe_tf = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in active_test_name)
                    c_dl, c_del = st.columns(2)
                    ap = os.path.join(TEST_DIR, rec.get("audit_file", ""))
                    if os.path.exists(ap):
                        with open(ap, "rb") as af:
                            c_dl.download_button(f"Download {rec_q}-Q Audit CSV", af.read(), f"{safe_tf}_audit_{rec.get('Reg No', rec['id'])}.csv", "text/csv", key=f"{state_key_prefix}_dl_{active_test_id}_{rec['id']}", use_container_width=True)
                    if can_delete_scans() and c_del.button("🗑️ Delete This Scan", key=f"{state_key_prefix}_del_{active_test_id}_{rec['id']}", use_container_width=True):
                        st.session_state.current_tab = current_tab_lock
                        delete_scan_record(TEST_DIR, HISTORY_FILE, rec["id"], test_id=active_test_id, test_name=active_test_name, exam_date=active_test_date)
                        st.toast("பதிவு நீக்கப்பட்டது!"); st.rerun()

        def run_batch_scanner_pipeline(uploaded_files, cache_key_prefix, order_state_key, carousel_prefix, current_tab_lock):
            st.session_state.setdefault("upload_scan_cache", {})
            st.session_state.setdefault(order_state_key, [])
            if not uploaded_files:
                st.session_state[order_state_key] = []; return False
            expanded_items, pdf_errors = expand_uploaded_files_to_images(uploaded_files)
            for err_msg in pdf_errors: st.error(err_msg)
            if not expanded_items: return False
            failed_names, need_scan_files, batch_dup_lookup, batch_dup_summaries, newly_evaluated_ids = [], [], {}, [], []
            for label_name, raw_b in expanded_items:
                c_key = f"{cache_key_prefix}_{settings_sig}_{hashlib.md5(raw_b).hexdigest()}"
                if c_key not in st.session_state.upload_scan_cache: need_scan_files.append((label_name, raw_b, c_key))
            if need_scan_files:
                prog, any_dup = st.progress(0, text="OMR தாள்கள் ஸ்கேன் செய்யப்படுகின்றன..."), False
                for i_f, (label_name, raw_b, c_key) in enumerate(need_scan_files, 1):
                    rec_new, dup_info = process_image_bytes(raw_b)
                    if rec_new:
                        st.session_state.upload_scan_cache[c_key] = {"id": rec_new["id"], "dup": dup_info}
                        newly_evaluated_ids.append(rec_new["id"])
                        if dup_info is not None: any_dup = True
                    else: st.session_state.upload_scan_cache[c_key] = None
                    prog.progress(i_f / len(need_scan_files), text=f"Scanned {i_f}/{len(need_scan_files)}: {label_name}")
                prog.empty()
                if any_dup: st.toast("⚠️ ஒரே Mobile Number / Duplicate Scan கண்டறியப்பட்டுள்ளது.", icon="⚠️")

            current_valid_ids = []
            for label_name, raw_b in expanded_items:
                ce = st.session_state.upload_scan_cache.get(f"{cache_key_prefix}_{settings_sig}_{hashlib.md5(raw_b).hexdigest()}")
                if ce and ce.get("id"):
                    sid = ce["id"]
                    if sid not in current_valid_ids: current_valid_ids.append(sid)
                    if ce.get("dup"):
                        d_inf = ce["dup"]; batch_dup_lookup[sid] = d_inf
                        batch_dup_summaries.append(f"**Mobile: {d_inf['mobile']}** — {d_inf['name']} ({d_inf['prev_marks']} Marks)")
                else: failed_names.append(label_name)

            ordered_ids = [sid for sid in st.session_state[order_state_key] if sid in current_valid_ids]
            for sid in newly_evaluated_ids:
                if sid in ordered_ids: ordered_ids.remove(sid)
                ordered_ids.append(sid)
            for sid in current_valid_ids:
                if sid not in ordered_ids: ordered_ids.append(sid)
            st.session_state[order_state_key] = ordered_ids
            if newly_evaluated_ids and ordered_ids:
                st.session_state[f"{carousel_prefix}_idx_{active_test_id}"] = ordered_ids.index(newly_evaluated_ids[0]) if newly_evaluated_ids[0] in ordered_ids else len(ordered_ids) - 1
                st.session_state[f"saved_carousel_idx_{active_test_id}"] = 0
            if failed_names: st.error(f"4 மூலை கருப்பு சதுரங்கள் தெளிவாகத் தெரியாத கோப்புகள்: {', '.join(failed_names)}")
            if batch_dup_summaries: st.warning(f"⚠️ **Mobile Number Doubling எச்சரிக்கை ({len(batch_dup_summaries)} தாள்):**\n\n" + "\n".join(f"- {l}" for l in batch_dup_summaries))
            if ordered_ids:
                latest_all = load_history(HISTORY_FILE); id_to_rec = {r["id"]: r for r in latest_all}
                batch_records = [id_to_rec[sid] for sid in ordered_ids if sid in id_to_rec]
                if batch_records:
                    render_swipeable_result_carousel(batch_records, carousel_prefix, current_tab_lock, sorted(latest_all, key=lambda x: (x["Total Marks"], x["Correct"]), reverse=True), allow_delete=False, dup_lookup=batch_dup_lookup)
                    return True
            return False

        if active_nav == "hd_cam":
            if not answer_key: st.warning(f"மேலே உள்ள **Answer Key & Candidates** பகுதியில் '{active_test_name}'-க்கான Answer Key CSV-ஐ Upload செய்யவும்.")
            else:
                sync_uploader_capture_attribute(True)
                st.session_state.setdefault("hd_cam_reset_counter", 0)
                hd_files = st.file_uploader(f"Capture OMR Sheet using HD Camera for '{active_test_name}'", type=["jpg", "jpeg", "png"], accept_multiple_files=True, key=f"hd_cam_uploader_{active_test_id}_{st.session_state.hd_cam_reset_counter}")
                if run_batch_scanner_pipeline(hd_files, "hdcam", f"hdcam_batch_order_{active_test_id}", "hdcam_carousel", "hd_cam"):
                    if st.button("🧹 Clear HD Camera Session (Keep All Saved Scans)", use_container_width=True):
                        st.session_state.current_tab = "hd_cam"; st.session_state.hd_cam_reset_counter += 1; st.session_state[f"hdcam_batch_order_{active_test_id}"] = []; st.session_state[f"hdcam_carousel_idx_{active_test_id}"] = 0; st.rerun()

        elif active_nav == "gallery":
            if not answer_key: st.warning(f"மேலே உள்ள **Answer Key & Candidates** பகுதியில் '{active_test_name}'-க்கான Answer Key CSV-ஐ Upload செய்யவும்.")
            else:
                sync_uploader_capture_attribute(False)
                st.session_state.setdefault("gallery_reset_counter", 0)
                gal_files = st.file_uploader(f"Select OMR Photos or Multi-Page PDFs for '{active_test_name}' (JPG / PNG / PDF)", type=["jpg", "jpeg", "png", "pdf"], accept_multiple_files=True, key=f"gallery_uploader_{active_test_id}_{st.session_state.gallery_reset_counter}")
                if run_batch_scanner_pipeline(gal_files, "gallery", f"gallery_batch_order_{active_test_id}", "gallery_carousel", "gallery"):
                    if st.button("🧹 Clear Gallery / PDF Batch View (Keep All Saved Scans)", use_container_width=True):
                        st.session_state.current_tab = "gallery"; st.session_state.gallery_reset_counter += 1; st.session_state[f"gallery_batch_order_{active_test_id}"] = []; st.session_state[f"gallery_carousel_idx_{active_test_id}"] = 0; st.rerun()

        elif active_nav == "saved":
            records = load_history(HISTORY_FILE)
            if not records: st.info(f"'{active_test_name}'-ல் இதுவரை எந்த OMR தாளும் சேமிக்கப்படவில்லை.")
            else:
                st.subheader(f"{active_test_name}{f' ({active_test_date})' if active_test_date else ''} — Exam Results ({len(records)})")
                for r in records:
                    for k in ("Reg No", "Candidate Name", "Mobile No", "Date of Birth", "Gender", "Community", "PSTM"): r.setdefault(k, "")
                    r.setdefault("Total Questions", eval_q_count)
                    r.setdefault("Invalid / Grace", 0)
                safe_tf = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in active_test_name)
                with st.expander("📲 Send Results on WhatsApp (Same Tab in Chrome)", expanded=False):
                    wa_extra_note = st.text_input("கூடுதல் செய்தி (Optional)", placeholder="எ.கா: Next Mock Test on Sunday 10:00 AM", key=f"wa_note_{active_test_id}")
                    render_bulk_whatsapp_launcher(active_test_id, records, active_test_name, active_test_date, eval_q_count, marks_per_q, extra_note=wa_extra_note)
                    st.download_button("💻 Download Hands-Free PC Auto-Sender Script (.py)", generate_pc_autosender_script(records, active_test_name, active_test_date, eval_q_count, marks_per_q, extra_note=wa_extra_note).encode("utf-8"), f"{safe_tf}_whatsapp_autosend.py", "text/x-python", use_container_width=True)

                f_col1, f_col2 = st.columns(2)
                view_filter = f_col1.radio("Filter Scans", ["All Scans", f"Pending Name ({pending_count})"], horizontal=True)
                sort_mode = f_col2.radio("Order", ["Scan Order (Latest First)", "Rank List (Highest Marks First)"], horizontal=True)
                export_df = pd.DataFrame(records)
                if active_test_date: export_df["Exam Date"] = active_test_date
                date_part = ["Exam Date"] if active_test_date else []
                if "Rank List" in sort_mode:
                    export_df = export_df.sort_values(by=["Total Marks", "Correct"], ascending=[False, False]).reset_index(drop=True)
                    export_df.insert(0, "Rank", export_df.index + 1)
                    summary_cols = ["Rank", "Reg No", "Candidate Name"] + date_part + ["Mobile No", "Date of Birth", "Gender", "Community", "PSTM", "Total Questions", "Correct", "Invalid / Grace", "Wrong", "Double Shaded", "Total Incorrect", "Option E", "Unanswered", "Total Marks", "Scanned Time"]
                else:
                    summary_cols = ["Reg No", "Candidate Name"] + date_part + ["Mobile No", "Date of Birth", "Gender", "Community", "PSTM", "Total Questions", "Correct", "Invalid / Grace", "Wrong", "Double Shaded", "Total Incorrect", "Option E", "Unanswered", "Total Marks", "Scanned Time"]
                summary_df = export_df[summary_cols]
                with st.expander("📊 Full Rank List Table, Google Drive Backup & CSV Download", expanded=False):
                    st.dataframe(summary_df, use_container_width=True)
                    b1, b2, b3 = st.columns(3)
                    b1.download_button(f"Download '{active_test_name}' Results (CSV)", summary_df.to_csv(index=False).encode("utf-8"), f"{safe_tf}_results_{datetime.now().strftime('%Y%m%d')}.csv", "text/csv", type="primary", use_container_width=True)
                    if b2.button("☁️ Sync Now to Google Drive", use_container_width=True):
                        st.session_state.current_tab = "saved"
                        ok_s, msg_s = sync_test_to_gdrive(active_test_id, active_test_name, active_test_date, records)
                        if ok_s: st.success("Google Drive-ல் வெற்றிகரமாகச் சேமிக்கப்பட்டது!")
                        else: st.error(f"Google Drive Sync தோல்வி: {msg_s}")
                    if can_delete_scans() and b3.button(f"Clear '{active_test_name}' Scans", use_container_width=True):
                        st.session_state.current_tab = "saved"
                        clear_test_history(TEST_DIR, HISTORY_FILE, test_id=active_test_id, test_name=active_test_name, exam_date=active_test_date); st.rerun()

                st.divider()
                ranked_sorted = sorted(records, key=lambda x: (x["Total Marks"], x["Correct"]), reverse=True)
                shown_records = [r for r in (ranked_sorted if "Rank List" in sort_mode else records) if view_filter == "All Scans" or not r.get("Candidate Name", "").strip()]
                render_swipeable_result_carousel(shown_records, "saved_carousel", "saved", ranked_sorted, extra_note=wa_extra_note, allow_delete=True)

        elif active_nav == "gen":
            st.subheader(f"🖨️ Custom OMR Sheet Generator — {active_test_name}")
            default_omr_subtitle = f"{active_test_name} ({active_test_date}) — OMR ANSWER SHEET" if active_test_date else f"{active_test_name} — OMR ANSWER SHEET"
            g_col1, g_col2 = st.columns(2)
            with g_col1:
                gen_total_q = int(st.number_input("Number of Questions (1 – 200)", min_value=1, max_value=200, value=int(MAX_LAYOUT_Q), step=10, key=f"gen_q_count_{active_test_id}"))
                gen_centre_title = st.text_input("Centre / Institution Heading", value=active_office_cfg.get("form_heading", ""), key=f"gen_centre_{active_test_id}")
                gen_exam_subtitle = st.text_input("Exam Title & Date on OMR Sheet", value=default_omr_subtitle, key=f"gen_subtitle_{active_test_id}_{active_test_date}")
                gen_color_choice = st.radio("OMR Sheet Print Color", ["Pink OMR (Standard Scanner Friendly)", "Black & White Print"], horizontal=True, key=f"gen_color_{active_test_id}")
            with g_col2:
                gen_onspot_prefix = st.text_input("On-Spot ID Prefix", value="SPOT", key=f"gen_spot_prefix_{active_test_id}")
                s_c1, s_c2 = st.columns(2)
                gen_onspot_start = int(s_c1.number_input("On-Spot Start No", min_value=1, max_value=9999, value=1, step=1, key=f"gen_spot_start_{active_test_id}"))
                gen_onspot_count = int(s_c2.number_input("On-Spot Sheet Count", min_value=1, max_value=500, value=200, step=10, key=f"gen_spot_count_{active_test_id}"))
                r_c1, r_c2 = st.columns(2)
                gen_skip_n = int(r_c1.number_input("Skip First N Registered", min_value=0, max_value=5000, value=0, step=1, key=f"gen_skip_{active_test_id}"))
                gen_start_reg = int(r_c2.number_input("Auto Reg No Start (if missing)", min_value=1, max_value=999999, value=1001, step=1, key=f"gen_start_reg_{active_test_id}"))
            gen_cand_upload = st.file_uploader("Registered Candidates CSV (Optional)", type=["csv"], key=f"gen_cand_csv_{active_test_id}")

            if st.button(f"✨ Generate {gen_total_q}-Question Custom OMR & Sync Scanner", type="primary", use_container_width=True, key=f"btn_generate_omr_{active_test_id}"):
                st.session_state.current_tab = "gen"
                if gen_cand_upload is not None:
                    with open(SAVED_CAND_CSV, "wb") as cf: cf.write(gen_cand_upload.getvalue())
                accent_hex, alt_hex = ("#E00070", "#FCE8F0") if "Pink" in gen_color_choice else ("#000000", "#F1F5F9")
                new_layout, base_svg_str = build_omr_base_layout_and_svg(gen_total_q, gen_centre_title.strip() or "StudyDesk", gen_exam_subtitle.strip() or default_omr_subtitle, accent_hex, alt_hex)
                all_reg_cands = parse_candidates_csv_file(SAVED_CAND_CSV, start_reg_no=gen_start_reg)
                for c_item in all_reg_cands:
                    new_layout["candidates_map"][c_item["reg_no"]] = {k: c_item[k] for k in ("name", "mobile", "dob", "gender", "community", "pstm")}
                reg_to_print = all_reg_cands[gen_skip_n:]
                clean_prefix = (gen_onspot_prefix.strip() or "SPOT").upper()
                onspot_cands = []
                for num in range(gen_onspot_start, gen_onspot_start + gen_onspot_count):
                    spot_id = f"{clean_prefix}{num:03d}"
                    onspot_cands.append({"reg_no": spot_id, "name": "", "mobile": "", "dob_digits": "", "gender": "", "community": "", "pstm": ""})
                    new_layout["candidates_map"].setdefault(spot_id, {"name": "", "mobile": "", "dob": "", "gender": "", "community": "", "pstm": ""})
                with open(TEST_LAYOUT_FILE, "w", encoding="utf-8") as lf: json.dump(new_layout, lf, indent=2)
                try:
                    with open(GLOBAL_LAYOUT_FILE, "w", encoding="utf-8") as gf: json.dump(new_layout, gf, indent=2)
                except Exception: pass
                reg_html_str = _render_omr_html_document(reg_to_print, base_svg_str, f"{active_test_name} ({gen_total_q}Q Registered OMR)", accent_hex, False) if reg_to_print else ""
                onspot_html_str = _render_omr_html_document(onspot_cands, base_svg_str, f"{active_test_name} ({gen_total_q}Q On-Spot OMR)", accent_hex, True)
                st.session_state[f"gen_bundle_{active_test_id}"] = {"total_q": gen_total_q, "reg_count": len(reg_to_print), "onspot_count": len(onspot_cands), "spot_range": f"{onspot_cands[0]['reg_no']} – {onspot_cands[-1]['reg_no']}", "reg_html": reg_html_str, "onspot_html": onspot_html_str, "preview_html": reg_html_str or onspot_html_str}
                st.rerun()

            gen_bundle = st.session_state.get(f"gen_bundle_{active_test_id}")
            if gen_bundle:
                st.success(f"✅ **{gen_bundle['total_q']} Questions** Custom OMR தயார்! (Registered: **{gen_bundle['reg_count']}** | On-Spot: **{gen_bundle['onspot_count']}** [{gen_bundle['spot_range']}])")
                safe_gf = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in active_test_name)
                dl1, dl2 = st.columns(2)
                if gen_bundle["reg_html"]:
                    dl1.download_button(f"📥 Download Registered OMR ({gen_bundle['reg_count']} Pages - HTML)", gen_bundle["reg_html"].encode("utf-8"), f"{safe_gf}_{gen_bundle['total_q']}Q_registered.html", "text/html", type="primary", use_container_width=True)
                else:
                    dl1.info("Registered OMR வேண்டுமென்றால் மேலே Candidates CSV-ஐ Upload செய்யவும்.")
                dl2.download_button(f"📥 Download On-Spot OMR ({gen_bundle['onspot_count']} Pages - HTML)", gen_bundle["onspot_html"].encode("utf-8"), f"{safe_gf}_{gen_bundle['total_q']}Q_onspot.html", "text/html", type="primary", use_container_width=True)
                st.caption("💡 பதிவிறக்கிய HTML கோப்பை Chrome Browser-ல் திறந்து **Ctrl + P** அழுத்தினால் A4 Print அல்லது Save as PDF செய்யலாம்.")
                with st.expander("👁️ OMR Sheet Live Preview (Page 1)", expanded=False):
                    components.html(gen_bundle["preview_html"], height=680, scrolling=True)

