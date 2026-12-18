"""Look and feel of the SkipCheck page: colours, top bar, tables and banners.

Pure text and HTML helpers, no checks and no Streamlit calls, so the page
only has to place them and tests can read them directly.  Nothing here
names a language: every heading, column and banner takes the languages
from the uploaded form.  Every colour is chosen for light and dark mode.
"""

import html

# Colours for the two themes.  Light is a white top bar and cards on a
# pale grey page with blue accents; dark is soft tints on a dark page.
PALETTES = {
    "light": {
        "page_bg": "#f5f6fa",
        "topbar_bg": "#ffffff",
        "panel_bg": "#ffffff",
        "text": "#111827",
        "muted": "#5b6472",
        "border": "#e5e7eb",
        "accent": "#2563eb",
        "accent_text": "#ffffff",
        "accent_soft": "#e0ecff",
        "accent_soft_text": "#1d4ed8",
        "card_bg": "#ffffff",
        "card_border": "#e5e7ee",
        "table_head_bg": "#f3f5f9",
        "locked_bg": "#eef0f4",
        "locked_text": "#5b6472",
        "locked_border": "#e2e5eb",
        "done_bg": "#dcfce7",
        "done_text": "#15803d",
        "red_bg": "#fee2e2",
        "red_text": "#b91c1c",
        "red_border": "#fca5a5",
        "green_bg": "#dcfce7",
        "green_text": "#15803d",
        "green_border": "#86efac",
        "amber_bg": "#fef3c7",
        "amber_text": "#92400e",
        "amber_border": "#fcd34d",
        "asks_bg": "#dcfce7",
        "asks_text": "#15803d",
        "skips_bg": "#fee2e2",
        "skips_text": "#b91c1c",
        "total_bad": "#dc2626",
        "total_good": "#16a34a",
        "orange": "#ea580c",
        "grey_edge": "#94a3b8",
        "banner_red_bg": "#fef2f2",
        "banner_red_border": "#fecaca",
        "banner_red_text": "#b91c1c",
        "banner_yellow_bg": "#fffbeb",
        "banner_yellow_border": "#fde68a",
        "banner_yellow_text": "#92400e",
        "confirmed_bg": "#dcfce7",
        "confirmed_text": "#15803d",
        "confirmed_border": "#86efac",
        "row_flipped_bg": "#fff1f2",
        "row_flipped_border": "#f87171",
        "xlsx_bg": "#15803d",
        "xlsx_text": "#ffffff",
        "shadow": "rgba(15, 23, 42, 0.07)",
        "shadow_strong": "rgba(15, 23, 42, 0.13)",
        "note": "#4b5563",
        "grad_a": "#eaf2ff",
        "grad_b": "#fdf0f7",
        "pill_from": "#3b82f6",
        "pill_to": "#1d4ed8",
        "scheme": "light",
    },
    "dark": {
        "page_bg": "#0b0f17",
        "topbar_bg": "#111827",
        "panel_bg": "#111827",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "border": "#1f2937",
        "accent": "#60a5fa",
        "accent_text": "#0b0f17",
        "accent_soft": "rgba(96, 165, 250, 0.16)",
        "accent_soft_text": "#93c5fd",
        "card_bg": "#111827",
        "card_border": "#1f2937",
        "table_head_bg": "#131c2b",
        "locked_bg": "#161d2b",
        "locked_text": "#7c8798",
        "locked_border": "#1f2937",
        "done_bg": "rgba(74, 222, 128, 0.16)",
        "done_text": "#86efac",
        "red_bg": "rgba(248, 113, 113, 0.16)",
        "red_text": "#fca5a5",
        "red_border": "rgba(248, 113, 113, 0.45)",
        "green_bg": "rgba(74, 222, 128, 0.14)",
        "green_text": "#86efac",
        "green_border": "rgba(74, 222, 128, 0.42)",
        "amber_bg": "rgba(251, 191, 36, 0.15)",
        "amber_text": "#fcd34d",
        "amber_border": "rgba(251, 191, 36, 0.45)",
        "asks_bg": "rgba(74, 222, 128, 0.14)",
        "asks_text": "#86efac",
        "skips_bg": "rgba(248, 113, 113, 0.16)",
        "skips_text": "#fca5a5",
        "total_bad": "#f87171",
        "total_good": "#4ade80",
        "orange": "#fb923c",
        "grey_edge": "#64748b",
        "banner_red_bg": "rgba(248, 113, 113, 0.12)",
        "banner_red_border": "rgba(248, 113, 113, 0.45)",
        "banner_red_text": "#fca5a5",
        "banner_yellow_bg": "rgba(251, 191, 36, 0.10)",
        "banner_yellow_border": "rgba(251, 191, 36, 0.4)",
        "banner_yellow_text": "#fcd34d",
        "confirmed_bg": "rgba(74, 222, 128, 0.16)",
        "confirmed_text": "#86efac",
        "confirmed_border": "rgba(74, 222, 128, 0.45)",
        "row_flipped_bg": "rgba(248, 113, 113, 0.10)",
        "row_flipped_border": "rgba(248, 113, 113, 0.6)",
        "xlsx_bg": "#15803d",
        "xlsx_text": "#ffffff",
        "shadow": "rgba(0, 0, 0, 0.35)",
        "shadow_strong": "rgba(0, 0, 0, 0.5)",
        "note": "#cbd5e1",
        "grad_a": "#101b36",
        "grad_b": "#1a1030",
        "pill_from": "#60a5fa",
        "pill_to": "#818cf8",
        "scheme": "dark",
    },
}

_FONT = (
    "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
    "Helvetica, Arial, sans-serif"
)


def _css(p: dict) -> str:
    return f"""
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"],
[data-testid="stHeaderActionElements"] {{
  display: none !important;
}}
html, body, .stApp, .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp label, .stApp button, .stApp input, .stApp textarea, .stApp table {{
  font-family: {_FONT};
}}
.stApp {{
  color-scheme: {p['scheme']};
  background: linear-gradient(120deg, {p['page_bg']} 0%, {p['grad_a']} 28%,
    {p['page_bg']} 52%, {p['grad_b']} 78%, {p['page_bg']} 100%);
  background-size: 300% 300%;
  background-attachment: fixed;
  animation: sc-bg 26s ease-in-out infinite;
  color: {p['text']};
}}
@keyframes sc-bg {{
  0% {{ background-position: 0% 50%; }}
  50% {{ background-position: 100% 50%; }}
  100% {{ background-position: 0% 50%; }}
}}
[data-testid="stAppViewContainer"] {{ background: transparent; color: {p['text']}; }}
.block-container {{
  padding-top: 6rem !important; padding-bottom: 2.5rem; max-width: 1100px; margin: 0 auto;
}}
h1, h2, h3, h4 {{ letter-spacing: -0.02em; color: {p['text']}; }}
.stApp h2 {{ font-size: 1.9rem; font-weight: 800; margin: 0.2rem 0 0.1rem 0; }}
.stApp p, .stApp li, .stApp label, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stExpander"] summary,
.stApp [data-testid="stExpander"] p {{ color: {p['text']}; }}
.stApp [data-testid="stCaptionContainer"] p, .stApp [data-testid="stCaptionContainer"] {{
  color: {p['note']};
}}
.stApp input::placeholder, .stApp textarea::placeholder {{ color: {p['muted']}; }}
.stApp [data-testid="stTable"] table {{ background: {p['card_bg']}; color: {p['text']}; }}
.stApp [data-testid="stTable"] th {{ background: {p['table_head_bg']}; color: {p['text']}; border-color: {p['card_border']}; }}
.stApp [data-testid="stTable"] td {{ color: {p['text']}; border-color: {p['card_border']}; }}
.stApp [data-testid="stTable"] p {{ color: {p['text']} !important; }}
/* Expander headers: our card colour and text colour, open or closed, so
   Streamlit's own (possibly dark) theme never shows through. */
.stApp div[data-testid="stExpander"] details > summary,
.stApp div[data-testid="stExpander"] details[open] > summary {{
  background: {p['card_bg']} !important; color: {p['text']} !important;
}}
.stApp div[data-testid="stExpander"] summary p,
.stApp div[data-testid="stExpander"] summary span,
.stApp div[data-testid="stExpander"] summary div {{ color: {p['text']} !important; }}
.stApp div[data-testid="stExpander"] details[open] > summary {{
  border-bottom: 1px solid {p['card_border']};
}}
/* Built-in success / error / info alerts in our own colours. */
.stApp .stAlertContainer {{ background: transparent !important; }}
.stApp [data-testid="stAlertContentSuccess"] {{
  background: {p['confirmed_bg']}; color: {p['confirmed_text']};
  border: 1px solid {p['confirmed_border']}; border-radius: 0.7rem; padding: 0.65rem 0.9rem;
}}
.stApp [data-testid="stAlertContentError"] {{
  background: {p['banner_red_bg']}; color: {p['banner_red_text']};
  border: 1px solid {p['banner_red_border']}; border-radius: 0.7rem; padding: 0.65rem 0.9rem;
}}
.stApp [data-testid="stAlertContentInfo"] {{
  background: {p['accent_soft']}; color: {p['accent_soft_text']};
  border: 1px solid {p['accent']}; border-radius: 0.7rem; padding: 0.65rem 0.9rem;
}}
.stApp [data-testid="stAlertContentWarning"] {{
  background: {p['banner_yellow_bg']}; color: {p['banner_yellow_text']};
  border: 1px solid {p['banner_yellow_border']}; border-radius: 0.7rem; padding: 0.65rem 0.9rem;
}}
.stApp [data-testid="stAlertContentSuccess"] p, .stApp [data-testid="stAlertContentSuccess"] span,
.stApp [data-testid="stAlertContentError"] p, .stApp [data-testid="stAlertContentError"] span,
.stApp [data-testid="stAlertContentInfo"] p, .stApp [data-testid="stAlertContentInfo"] span,
.stApp [data-testid="stAlertContentWarning"] p, .stApp [data-testid="stAlertContentWarning"] span {{
  color: inherit !important;
}}
.stApp input, .stApp textarea {{
  background: {p['panel_bg']}; color: {p['text']}; border-color: {p['border']};
}}
.st-key-topbar {{
  position: fixed; top: 0; left: 0; right: 0; width: 100%; z-index: 999;
  background: {p['topbar_bg']}; border-bottom: 1px solid {p['border']};
  padding: 0.7rem 1.5rem; margin: 0;
  box-shadow: 0 4px 20px {p['shadow']};
}}
.st-key-topbar [data-testid="stHorizontalBlock"] {{
  max-width: 1100px; margin: 0 auto; align-items: center; gap: 0.8rem;
  width: 100%; padding-left: 5rem; padding-right: 5rem; box-sizing: border-box;
}}
.st-key-topbar .stButton button {{
  border-radius: 999px; padding: 0.3rem 0.7rem; background: {p['panel_bg']};
  border-color: {p['border']}; color: {p['text']}; font-size: 1.05rem; line-height: 1.2;
}}
.sc-topbar-inner {{
  display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap;
  width: 100%;
}}
.sc-brand-wrap {{ display: flex; align-items: center; gap: 0.6rem; }}
.sc-logo {{
  width: 2rem; height: 2rem; border-radius: 0.55rem; background: {p['accent']};
  color: {p['accent_text']}; display: inline-flex; align-items: center;
  justify-content: center; flex: none;
}}
.sc-brand {{ font-weight: 800; font-size: 1.25rem; color: {p['text']}; letter-spacing: -0.02em; }}
.sc-pills {{ display: flex; align-items: center; gap: 0.4rem; flex-wrap: nowrap; }}
.sc-pill {{
  display: inline-flex; align-items: center; justify-content: center; gap: 0.4rem;
  min-width: 7.5rem; padding: 0.5rem 0.8rem; box-sizing: border-box;
  border-radius: 999px; font-weight: 600; font-size: 0.86rem; line-height: 1.2;
  text-align: center; white-space: nowrap; border: 1px solid transparent;
  background: {p['locked_bg']}; color: {p['locked_text']};
  transition: transform 0.16s ease, box-shadow 0.16s ease;
}}
.sc-pill:hover {{ transform: translateY(-1px); }}
.sc-pill-icon {{
  display: inline-flex; width: 1.3rem; height: 1.3rem; align-items: center;
  justify-content: center; border-radius: 999px; flex: none;
  font-size: 0.78rem; font-weight: 800;
}}
.sc-pill-current {{
  background: linear-gradient(135deg, {p['pill_from']} 0%, {p['pill_to']} 100%);
  color: {p['accent_text']}; font-weight: 700; border-color: transparent;
  box-shadow: 0 0 0 4px {p['accent_soft']}, 0 8px 20px {p['shadow_strong']};
}}
.sc-pill-current .sc-pill-icon {{ background: rgba(255, 255, 255, 0.22); color: {p['accent_text']}; }}
.sc-pill-done {{
  background: {p['done_bg']}; color: {p['done_text']}; border-color: {p['green_border']};
}}
.sc-pill-done .sc-pill-icon {{ background: transparent; color: {p['done_text']}; }}
.sc-pill-locked {{ background: {p['locked_bg']}; color: {p['locked_text']}; border-color: {p['locked_border']}; }}
.sc-pill-next {{ background: {p['accent_soft']}; color: {p['accent_soft_text']}; border-color: transparent; }}
.sc-pill-next .sc-pill-icon {{ background: transparent; color: {p['accent_soft_text']}; }}
.sc-pill-locked .sc-pill-icon {{ color: {p['locked_text']}; }}
.sc-pill-link {{
  display: inline-block; width: 0.85rem; height: 2px; border-radius: 2px;
  background: {p['locked_border']}; flex: none;
}}
.sc-pill-reason {{ display: none; }}
.sc-step-sub {{ color: {p['muted']}; font-size: 1.05rem; margin: -0.1rem 0 1.2rem 0; }}
[class*="st-key-step-content"] {{
  animation: sc-fade-in 0.3s ease both;
  border-left: 3px solid {p['accent']}; padding-left: 1.1rem;
}}
@keyframes sc-fade-in {{
  from {{ opacity: 0; transform: translateY(6px); }}
  to {{ opacity: 1; transform: none; }}
}}
div.stButton > button {{
  border-radius: 0.7rem; font-weight: 600; padding: 0.5rem 1.1rem;
  transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease,
    background 0.15s ease;
}}
div.stButton > button:disabled {{ opacity: 0.55; cursor: not-allowed; }}
div.stButton > button:hover {{
  transform: translateY(-1px); box-shadow: 0 6px 16px {p['shadow_strong']};
  border-color: {p['accent']};
}}
div.stButton > button:not([kind="primary"]) {{
  background: {p['card_bg']}; color: {p['text']}; border-color: {p['border']};
}}
div.stButton > button[kind="primary"] {{
  background: {p['accent']} !important; border-color: {p['accent']} !important;
  color: {p['accent_text']} !important;
}}
div.stButton > button[kind="primary"] p {{ color: {p['accent_text']} !important; }}
div.stButton > button[kind="primary"]:hover {{ filter: brightness(1.06); }}
div[data-testid="stExpander"] details {{
  border-radius: 0.85rem; border: 1px solid {p['card_border']}; background: {p['card_bg']};
  box-shadow: 0 1px 2px {p['shadow']};
}}
.st-key-upload-card {{
  position: relative; border: 2px dashed {p['locked_border']}; border-radius: 1.2rem;
  background: {p['panel_bg']}; padding: 2.6rem 1.5rem;
  max-width: 900px; margin: 0.6rem auto 0.9rem auto; text-align: center;
  min-height: 360px; display: flex; flex-direction: column; align-items: center;
  justify-content: center; cursor: pointer;
  box-shadow: 0 1px 2px {p['shadow']}, 0 8px 22px {p['shadow']};
  transition: border-color 0.2s ease, box-shadow 0.25s ease, transform 0.2s ease;
}}
.st-key-upload-card [data-testid="stMarkdownContainer"] {{
  display: flex; justify-content: center; width: 100%;
}}
.sc-drop-stack {{
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 0.55rem; width: 100%; text-align: center;
}}
.st-key-upload-card div:has(> iframe) {{ display: none; }}
.st-key-upload-card:hover, .st-key-upload-card:focus-within, .st-key-upload-card.sc-dragover {{
  border-color: {p['accent']}; transform: translateY(-2px);
  box-shadow: 0 0 0 6px {p['accent_soft']}, 0 16px 38px {p['shadow_strong']};
}}
/* The file uploader's own wrapper (keyed "form-upload") is stretched over the
   whole box, invisibly: clicking anywhere opens the chooser and dropping
   anywhere lands on Streamlit's drop zone. */
.st-key-upload-card .st-key-form-upload {{
  position: absolute; inset: 0; z-index: 5; opacity: 0;
  width: auto !important; height: auto !important;
}}
.st-key-upload-card .st-key-form-upload [data-testid="stFileUploader"] {{
  width: 100%; height: 100%; margin: 0; padding: 0;
}}
.st-key-upload-card .st-key-form-upload [data-testid="stWidgetLabel"] {{ display: none; }}
.st-key-upload-card [data-testid="stFileUploaderDropzone"] {{
  width: 100%; height: 100%; min-height: 100%; padding: 0; margin: 0;
  background: transparent; border: none; position: relative;
}}
.st-key-upload-card [data-testid="stFileUploaderDropzone"] button {{
  position: absolute; inset: 0; width: 100%; height: 100%; margin: 0;
  cursor: pointer; opacity: 0;
}}
.st-key-upload-card [data-testid="stFileUploaderDropzoneInstructions"] {{ display: none; }}
.sc-drop-icon {{
  display: inline-flex; width: 3.8rem; height: 3.8rem; align-items: center;
  justify-content: center; border-radius: 1rem; background: {p['accent_soft']};
  color: {p['accent_soft_text']}; margin: 0;
}}
.sc-drop-title {{ font-size: 1.55rem; font-weight: 700; color: {p['text']}; margin: 0; }}
.sc-drop-sub {{ font-size: 0.95rem; color: {p['muted']}; margin: 0; }}
.sc-upload-btn {{
  display: inline-block; background: {p['accent']}; color: {p['accent_text']};
  font-weight: 700; padding: 0.6rem 1.4rem; border-radius: 0.75rem;
  box-shadow: 0 6px 16px {p['shadow']}; margin-top: 0.5rem;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}}
.sc-sample-wrap {{ display: flex; justify-content: center; margin: 0.2rem 0 1rem 0; }}
.st-key-try-sample div.stButton > button {{
  background: transparent; color: {p['accent_soft_text']};
  border: 1.5px solid {p['accent']}; border-radius: 999px;
  padding: 0.55rem 1.25rem; font-weight: 700;
}}
.st-key-try-sample div.stButton > button:hover {{
  background: {p['accent']}; color: {p['accent_text']};
  border-color: {p['accent']};
  transform: translateY(-2px); box-shadow: 0 10px 22px {p['shadow_strong']};
}}
.st-key-try-sample div.stButton > button:active {{ transform: translateY(0); }}
.sc-file-card {{
  display: flex; align-items: center; gap: 0.9rem; max-width: 760px; margin: 0 auto 0.9rem auto;
  background: {p['card_bg']}; border: 1px solid {p['card_border']}; border-radius: 0.9rem;
  padding: 0.9rem 1.1rem; box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}}
.sc-file-card:hover {{ transform: translateY(-2px); box-shadow: 0 10px 26px {p['shadow_strong']}; }}
.sc-xlsx-icon {{
  width: 2.9rem; height: 2.9rem; border-radius: 0.55rem; background: {p['xlsx_bg']};
  color: {p['xlsx_text']}; font-weight: 800; font-size: 0.78rem; letter-spacing: 0.02em;
  display: inline-flex; align-items: center; justify-content: center; flex: none;
}}
.sc-file-name {{ font-weight: 700; font-size: 1.08rem; color: {p['text']}; }}
.sc-file-sub {{ color: {p['muted']}; font-size: 0.85rem; }}
.sc-loaded {{
  margin-left: auto; background: {p['confirmed_bg']}; color: {p['confirmed_text']};
  border: 1px solid {p['confirmed_border']}; border-radius: 999px;
  padding: 0.18rem 0.75rem; font-weight: 700; font-size: 0.85rem; white-space: nowrap;
}}
.sc-numbers {{
  display: flex; gap: 0.85rem; flex-wrap: wrap; max-width: 760px; margin: 0 auto 1.1rem auto;
}}
.sc-number-card {{
  flex: 1 1 190px; background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-radius: 0.9rem; padding: 1rem 1.15rem;
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}}
.sc-number-card:hover {{ transform: translateY(-2px); box-shadow: 0 10px 26px {p['shadow_strong']}; }}
.sc-number-value {{ font-size: 2.2rem; font-weight: 800; line-height: 1.1; color: {p['text']}; }}
.sc-number-label {{ color: {p['muted']}; font-size: 0.9rem; margin-top: 0.15rem; }}
.sc-number-accent .sc-number-value {{ color: {p['accent_soft_text']}; }}
.sc-badge {{
  display: inline-block; padding: 0.18rem 0.65rem; border-radius: 999px;
  font-size: 0.85rem; font-weight: 700; border: 1px solid; white-space: nowrap;
  color: {p['text']};
}}
.sc-badge-flipped {{ background: {p['red_bg']}; color: {p['red_text']}; border-color: {p['red_border']}; }}
.sc-badge-changed {{ background: {p['amber_bg']}; color: {p['amber_text']}; border-color: {p['amber_border']}; }}
.sc-badge-same {{ background: {p['green_bg']}; color: {p['green_text']}; border-color: {p['green_border']}; }}
.sc-badge-person {{ background: {p['amber_bg']}; color: {p['amber_text']}; border-color: {p['amber_border']}; }}
.sc-badge-unknown {{ background: {p['locked_bg']}; color: {p['locked_text']}; border-color: {p['locked_border']}; }}
.sc-review-head {{ display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; margin: 0.1rem 0 0.5rem 0; }}
.sc-qname {{ font-weight: 700; font-size: 1.05rem; color: {p['text']}; }}
.sc-table-wrap {{
  overflow-x: auto; border: 1px solid {p['card_border']}; border-left: 3px solid {p['accent']};
  border-radius: 0.9rem; margin: 0.5rem 0 1rem 0; background: {p['card_bg']};
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
}}
.sc-table tbody tr {{ transition: background 0.15s ease; }}
.sc-table tbody tr:hover td {{ background: {p['accent_soft']}; }}
.sc-table tbody tr:hover td:first-child {{ box-shadow: inset 3px 0 0 {p['accent']}; }}
.sc-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; color: {p['text']}; }}
.sc-table th {{
  background: {p['table_head_bg']}; text-align: left; padding: 0.65rem 0.85rem;
  border-bottom: 1px solid {p['card_border']}; font-weight: 700; color: {p['note']};
}}
.sc-table td {{ padding: 0.7rem 0.85rem; border-bottom: 1px solid {p['card_border']}; vertical-align: top; }}
.sc-table tr:last-child td {{ border-bottom: none; }}
.sc-td-question {{ font-weight: 700; font-size: 0.98rem; }}
.sc-reading {{ font-weight: 700; color: {p['text']}; }}
.sc-quote {{ color: {p['note']}; font-style: italic; font-size: 0.86rem; margin-top: 0.15rem; }}
.sc-row-flipped td {{ background: {p['row_flipped_bg']}; border-top: 1px solid {p['row_flipped_border']}; border-bottom: 1px solid {p['row_flipped_border']}; }}
.sc-row-flipped td:first-child {{ border-left: 3px solid {p['row_flipped_border']}; }}
.sc-row-flipped td:last-child {{ border-right: 3px solid {p['row_flipped_border']}; }}
.sc-row-swapped td {{ background: {p['banner_red_bg']}; border-top: 1px solid {p['row_flipped_border']}; border-bottom: 1px solid {p['row_flipped_border']}; }}
.sc-row-swapped td:first-child {{ border-left: 3px solid {p['row_flipped_border']}; }}
.sc-row-swapped td:last-child {{ border-right: 3px solid {p['row_flipped_border']}; }}
.sc-cell-line {{ font-weight: 600; font-size: 0.9rem; margin: 0.12rem 0; }}
.sc-cell-ok {{ color: {p['green_text']}; }}
.sc-cell-bad {{ color: {p['red_text']}; }}
.sc-mark {{ font-weight: 800; margin-right: 0.25rem; }}
.sc-label-wrong {{ color: {p['red_text']}; font-weight: 700; }}
.sc-label-ok {{ font-weight: 600; }}
.sc-banner {{
  border-radius: 0.75rem; padding: 0.75rem 1rem; margin: 0.6rem 0;
  font-weight: 600; border: 1px solid; font-size: 0.95rem;
}}
.sc-banner-red {{ background: {p['banner_red_bg']}; border-color: {p['banner_red_border']}; color: {p['banner_red_text']}; }}
.sc-banner-yellow {{ background: {p['banner_yellow_bg']}; border-color: {p['banner_yellow_border']}; color: {p['banner_yellow_text']}; }}
.sc-banner-green {{ background: {p['green_bg']}; border-color: {p['green_border']}; color: {p['green_text']}; }}
.sc-banner-title {{ font-weight: 800; font-size: 1.05rem; margin-bottom: 0.2rem; }}
.sc-banner-line {{ font-weight: 600; }}
.sc-banner-note {{ font-weight: 500; font-size: 0.9rem; margin-top: 0.2rem; opacity: 0.95; }}
.sc-fix-label {{ font-weight: 700; color: {p['note']}; font-size: 0.95rem; margin: 0.2rem 0 0.15rem 0; }}
.sc-fix-source {{ color: {p['muted']}; font-size: 0.95rem; margin: 0.35rem 0 0.2rem 0; }}
[class*="st-key-fix-card"] {{
  background: {p['card_bg']}; border: 1px solid {p['card_border']}; border-radius: 0.9rem;
  padding: 0.9rem 1.1rem 0.7rem 1.1rem; margin: 0.7rem 0 1rem 0;
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
}}
.stApp [data-testid="stTextInput"] input {{
  font-size: 1.05rem; font-weight: 600; border-radius: 0.7rem; padding: 0.55rem 0.8rem;
  border: 1.5px solid {p['border']}; background: {p['panel_bg']}; color: {p['text']};
}}
.stApp [data-testid="stTextInput"] input:focus {{
  border-color: {p['accent']}; box-shadow: 0 0 0 3px {p['accent_soft']};
}}
.sc-confirmed {{
  display: inline-flex; align-items: center; gap: 0.35rem;
  background: {p['confirmed_bg']}; color: {p['confirmed_text']};
  border: 1px solid {p['confirmed_border']}; padding: 0.5rem 1rem;
  border-radius: 0.7rem; font-weight: 700;
}}
.sc-requests-line {{
  color: {p['muted']}; font-size: 0.85rem; margin: -0.35rem 0 0.9rem 0;
}}
.sc-summary-line {{
  margin: 1.5rem 0 0.4rem 0; padding: 0.95rem 1.1rem; text-align: center;
  background: {p['panel_bg']}; border: 1px solid {p['card_border']};
  border-radius: 0.85rem; font-weight: 700; font-size: 1.05rem; color: {p['text']};
  box-shadow: 0 1px 2px {p['shadow']};
}}
.sc-faq-a {{ color: {p['muted']}; margin: 0; }}
.sc-note {{ color: {p['note']}; font-size: 0.9rem; }}
.st-key-faq-section [data-testid="stExpander"] details {{
  background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-left: 3px solid {p['card_border']}; border-radius: 0.9rem;
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
  transition: background 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease,
    transform 0.18s ease;
}}
.st-key-faq-section [data-testid="stExpander"] details:hover,
.st-key-faq-section [data-testid="stExpander"] details:hover > summary {{
  background: {p['accent_soft']} !important;
}}
.st-key-faq-section [data-testid="stExpander"] details:hover {{
  border-left-color: {p['accent']};
  transform: translateY(-1px); box-shadow: 0 10px 26px {p['shadow_strong']};
}}
.st-key-faq-section [data-testid="stExpander"] summary:hover,
.st-key-faq-section [data-testid="stExpander"] summary:hover p,
.st-key-faq-section [data-testid="stExpander"] summary:hover span {{
  color: {p['accent_soft_text']} !important;
}}
.st-key-faq-section [data-testid="stExpander"] summary p {{ font-weight: 700; }}
.st-key-faq-section [data-testid="stHorizontalBlock"] {{ align-items: center; }}
.st-key-faq-controls [data-testid="stHorizontalBlock"] {{
  gap: 0 !important; justify-content: flex-end; flex-wrap: nowrap;
}}
.st-key-faq-controls [data-testid="stColumn"] {{
  padding: 0 !important; flex: 0 0 auto !important; width: auto !important;
}}
.st-key-faq-controls .stButton {{ width: auto; }}
.st-key-faq-controls div.stButton > button {{
  border-radius: 0; border: 1px solid {p['accent']}; background: {p['card_bg']};
  color: {p['accent_soft_text']}; font-weight: 600; font-size: 0.86rem;
  padding: 0.35rem 0.9rem; min-height: 0; line-height: 1.3; box-shadow: none;
  transform: none;
}}
.st-key-faq-controls [data-testid="stColumn"]:first-child button {{
  border-radius: 999px 0 0 999px; border-right-width: 0;
}}
.st-key-faq-controls [data-testid="stColumn"]:last-child button {{
  border-radius: 0 999px 999px 0;
}}
.st-key-faq-controls div.stButton > button:hover {{
  background: {p['accent_soft']} !important; color: {p['accent_soft_text']} !important;
  border-color: {p['accent']} !important; transform: none; box-shadow: none;
}}
/* the active half (primary) is highlighted */
.st-key-faq-controls div.stButton > button[kind="primary"] {{
  background: {p['accent_soft']} !important; color: {p['accent_soft_text']} !important;
  border-color: {p['accent']} !important; font-weight: 700;
}}
.st-key-faq-controls div.stButton > button[kind="primary"] p {{
  color: {p['accent_soft_text']} !important; font-weight: 700;
}}
.sc-footer {{
  margin-top: 2.5rem; padding-top: 1.2rem; border-top: 1px solid {p['border']};
  text-align: center; color: {p['muted']}; font-size: 0.85rem;
}}
@media (prefers-reduced-motion: reduce) {{
  .stApp, [class*="st-key-step-content"], .sc-number-card, .sc-file-card,
  div.stButton > button, .st-key-upload-card, .sc-table tbody tr, .sc-pill-current {{
    animation: none !important; transition: none !important;
  }}
}}
"""


def page_css(theme_type=None) -> str:
    """The page's CSS for the chosen theme.

    theme_type is "light", "dark", or None when the theme is unknown; then
    the light colours are used and a dark-screen media query switches them.
    """
    if theme_type == "dark":
        return _css(PALETTES["dark"])
    if theme_type == "light":
        return _css(PALETTES["light"])
    return (
        _css(PALETTES["light"])
        + "@media (prefers-color-scheme: dark) {\n"
        + _css(PALETTES["dark"])
        + "}\n"
    )


# --- the top bar ---------------------------------------------------------------

STEP_NAMES = [
    "Load form",
    "Check meaning",
    "Run households",
    "Yes/No labels",
    "Fix wording",
]

_LOCK_ICON = (
    '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'
    '<rect x="4" y="11" width="16" height="10" rx="2"/>'
    '<path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>'
)

_LOGO_ICON = (
    '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="3" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="m5 12 5 5 9-10"/></svg>'
)


def top_bar_html(current: int, readiness) -> str:
    """The inside of the white top bar: blue logo and "SkipCheck" on the
    left, step pills next to it (blue = current, green = done, grey = not
    yet with its short reason).  The page places the light/dark switch on
    the right in the same bar.

    "readiness" has one item per step: None when the step is ready, or a
    short plain reason (e.g. "Load a form first") when it is locked.
    """
    pills = []
    for number, name in enumerate(STEP_NAMES, 1):
        reason = readiness[number - 1] if number - 1 < len(readiness) else None
        if number == current:
            css = "sc-pill sc-pill-current"
            icon = str(number)
        elif reason is not None:
            css = "sc-pill sc-pill-locked"
            icon = _LOCK_ICON
        elif number < current:
            css = "sc-pill sc-pill-done"
            icon = "✓"
        else:
            css = "sc-pill sc-pill-next"
            icon = str(number)
        title = f' title="{html.escape(reason)}"' if reason else ""
        if number > 1:
            pills.append('<span class="sc-pill-link"></span>')
        pills.append(
            f'<span class="{css}"{title}>'
            f'<span class="sc-pill-icon">{icon}</span>'
            f'<span class="sc-pill-label">{html.escape(name)}</span></span>'
        )
    return (
        '<div class="sc-topbar-inner">'
        '<div class="sc-brand-wrap">'
        f'<span class="sc-logo">{_LOGO_ICON}</span>'
        '<span class="sc-brand">SkipCheck</span></div>'
        f'<div class="sc-pills">{"".join(pills)}</div>'
        "</div>"
    )


_UPLOAD_ICON = (
    '<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 16V4"/><path d="m6 10 6-6 6 6"/><path d="M4 20h16"/></svg>'
)


def upload_box_html() -> str:
    """What is shown inside the dashed upload box: icon, title, the short
    line and an upload button, stacked and centred.  The real file input
    is laid invisibly over the whole box by the page."""
    return (
        '<div class="sc-drop-stack">'
        f'<div class="sc-drop-icon">{_UPLOAD_ICON}</div>'
        '<div class="sc-drop-title">Drop your XLSForm here</div>'
        '<div class="sc-drop-sub">.xlsx · stays on your computer</div>'
        '<div class="sc-upload-btn">Upload a file</div>'
        "</div>"
    )


# Tells the upload box when a file is dragged over it (adds a class so the
# box glows and its border turns the accent colour).
DRAG_SCRIPT = """<script>
(function () {
  var doc = window.parent && window.parent.document;
  if (!doc) return;
  var card = doc.querySelector('.st-key-upload-card');
  if (!card || card.dataset.scDrag) return;
  card.dataset.scDrag = '1';
  ['dragenter', 'dragover'].forEach(function (name) {
    card.addEventListener(name, function (e) {
      e.preventDefault();
      card.classList.add('sc-dragover');
    });
  });
  ['dragleave', 'drop'].forEach(function (name) {
    card.addEventListener(name, function () {
      card.classList.remove('sc-dragover');
    });
  });
})();
</script>"""


# --- the upload step -----------------------------------------------------------

def file_card_html(name: str, subtitle: str) -> str:
    """The loaded-file card: green XLSX icon, file name and "Loaded" badge."""
    return (
        '<div class="sc-file-card">'
        '<span class="sc-xlsx-icon">XLSX</span>'
        "<div>"
        f'<div class="sc-file-name">{html.escape(name)}</div>'
        f'<div class="sc-file-sub">{html.escape(subtitle)}</div>'
        "</div>"
        f'<span class="sc-loaded">✓ Loaded</span>'
        "</div>"
    )


def number_cards_html(cards) -> str:
    """A row of number cards: "cards" is a list of (number, label) pairs.
    The last card is highlighted in the accent colour."""
    parts = ['<div class="sc-numbers">']
    last = len(cards) - 1
    for index, (value, label) in enumerate(cards):
        css = "sc-number-card sc-number-accent" if index == last else "sc-number-card"
        parts.append(
            f'<div class="{css}">'
            f'<div class="sc-number-value">{html.escape(str(value))}</div>'
            f'<div class="sc-number-label">{html.escape(str(label))}</div></div>'
        )
    parts.append("</div>")
    return "".join(parts)


# --- the readings table (Check meaning step) -----------------------------------

# What the AI's verdicts are called on the readings table's badges.
TABLE_BADGES = {
    "MEANING CHANGED": ("sc-badge-flipped", "⚠ Flipped"),
    "NEEDS A PERSON TO DECIDE": ("sc-badge-changed", "⚠ Changed"),
    "SAME MEANING": ("sc-badge-same", "✓ Same"),
}


def table_badge(verdict: str) -> str:
    css, label = TABLE_BADGES.get(verdict, ("sc-badge-unknown", verdict))
    return f'<span class="sc-badge {css}">{html.escape(label)}</span>'


def readings_table_html(languages, rows) -> str:
    """One row per question: Question, "<language> says" for every language
    of the form, then Same meaning?.

    Each row is a dict with keys: question, cells (language -> {"reading":
    bold plain reading, "quote": grey italic quoted words or "", "note":
    plain note when there is no reading}), verdict and flipped (True puts
    the row on a light red background with a red border).
    """
    head = "".join(f"<th>{html.escape(language)} says</th>" for language in languages)
    body = []
    for row in rows:
        cells = []
        for language in languages:
            cell = row["cells"].get(language, {})
            if cell.get("reading"):
                quote = (
                    f'<div class="sc-quote">quote: {html.escape(cell["quote"])}</div>'
                    if cell.get("quote")
                    else ""
                )
                cells.append(
                    f'<td><div class="sc-reading">{html.escape(cell["reading"])}</div>'
                    f"{quote}</td>"
                )
            else:
                cells.append(
                    f'<td><div class="sc-quote">{html.escape(cell.get("note", "no reading"))}</div></td>'
                )
        row_css = "sc-row sc-row-flipped" if row.get("flipped") else "sc-row"
        body.append(
            f'<tr class="{row_css}">'
            f'<td class="sc-td-question">{html.escape(row["question"])}</td>'
            f'{"".join(cells)}'
            f"<td>{table_badge(row['verdict'])}</td></tr>"
        )
    return (
        '<div class="sc-table-wrap"><table class="sc-table">'
        f"<thead><tr><th>Question</th>{head}<th>Same meaning?</th></tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def confirmed_badge_html() -> str:
    """Shown in place of the Confirm button once everything is reviewed."""
    return '<span class="sc-confirmed">✓ Confirmed by you</span>'


# --- the households table (Run households step) --------------------------------

def households_table_html(languages, rows) -> str:
    """Rows: Household, Situation, then one column per language of the form.

    Each row is a dict with keys: household, situation, cells (language ->
    list of {"ok": bool, "text": "Asked follow_up" or "Skipped follow_up"}).
    Right answers show a green tick, wrong ones a red cross in red text.
    """
    head = "".join(f"<th>{html.escape(language)}</th>" for language in languages)
    body = []
    for row in rows:
        cells = []
        for language in languages:
            lines = "".join(
                f'<div class="sc-cell-line {"sc-cell-ok" if item["ok"] else "sc-cell-bad"}">'
                f'<span class="sc-mark">{"✓" if item["ok"] else "✗"}</span>'
                f'{html.escape(item["text"])}</div>'
                for item in row["cells"].get(language, [])
            )
            cells.append(f"<td>{lines}</td>")
        body.append(
            "<tr>"
            f'<td class="sc-td-question">{html.escape(row["household"])}</td>'
            f"<td>{html.escape(row['situation'])}</td>"
            f'{"".join(cells)}</tr>'
        )
    return (
        '<div class="sc-table-wrap"><table class="sc-table">'
        f"<thead><tr><th>Household</th><th>Situation</th>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


def banner_html(kind: str, text: str) -> str:
    """A red, yellow or green banner with one plain sentence."""
    return f'<div class="sc-banner sc-banner-{kind}">{html.escape(text)}</div>'


def _joined_names(names) -> str:
    names = [name for name in names if name]
    if len(names) <= 1:
        return "".join(names)
    if len(names) == 2:
        return f"{names[0]} and {names[1]}"
    return ", ".join(names[:-1]) + " and " + names[-1]


def before_after_text(before: int, after: int) -> str:
    """The plain before-and-after sentence, e.g. "Before: 12 households
    skipped. After: 0 skipped."."""
    word = "household" if before == 1 else "households"
    return f"Before: {before} {word} skipped. After: {after} skipped."


def fix_result_html(
    kind: str,
    before: int,
    after: int,
    verdict: str = "",
    source_language: str = "",
    languages=(),
    note: str = "",
) -> str:
    """The before-and-after banner shown after "Run again" on the fix step.

    "kind" is "meaning" or "label".  For a meaning fix the heading names
    the languages that now agree; for a label fix it names the language.
    """
    if kind == "label":
        language = languages[0] if languages else ""
        if after == 0 and not note:
            banner = "green"
            title = f"{language}: the Yes/No labels now sit on the right codes"
        else:
            banner = "red"
            title = f"{language}: the Yes/No labels still sit on the wrong codes"
    elif verdict == "SAME MEANING":
        banner = "green"
        title = f"{_joined_names([source_language, *languages])} now ask the same question"
    elif verdict == "NEEDS A PERSON TO DECIDE":
        banner = "yellow"
        title = "Gemini now says: needs a person to decide"
    elif after == 0:
        banner = "yellow"
        title = "Still meaning changed, but no household is skipped"
    else:
        banner = "red"
        title = "Still meaning changed"
    parts = [
        f'<div class="sc-banner sc-banner-{banner}">',
        f'<div class="sc-banner-title">{html.escape(title)}</div>',
        f'<div class="sc-banner-line">{html.escape(before_after_text(before, after))}</div>',
    ]
    if note:
        parts.append(f'<div class="sc-banner-note">{html.escape(note)}</div>')
    parts.append("</div>")
    return "".join(parts)


def misrouted_banner_text(language, misrouted, total, lost, extra) -> str:
    """The red banner for one language: how many households are misrouted
    in that language's version, how many lose a follow-up and how many are
    asked one for no reason."""
    households_word = "household" if total == 1 else "households"
    if misrouted == total:
        start = f"All {total} {households_word} misrouted"
    elif misrouted == 1:
        start = f"1 of {total} {households_word} misrouted"
    else:
        start = f"{misrouted} of {total} {households_word} misrouted"
    lose_word = "loses" if lost == 1 else "lose"
    extra_word = "is" if extra == 1 else "are"
    return (
        f"{start} in the {language} version — {lost} {lose_word} a follow-up, "
        f"{extra} {extra_word} asked one for no reason."
    )


# --- the Yes/No labels table ---------------------------------------------------

def labels_table_html(rows) -> str:
    """Rows: Question, Saved as "yes", Saved as "no", Check.

    Each row is a dict with keys: question, language, saved_yes, saved_no,
    wrong_yes, wrong_no and status ("ok", "swapped" or "unknown").  Wrong
    labels are shown in red and swapped rows are outlined in red.
    """
    body = []
    for row in rows:
        status = row.get("status", "ok")
        row_css = "sc-row sc-row-swapped" if status == "swapped" else "sc-row"
        yes_css = "sc-label-wrong" if row.get("wrong_yes") else "sc-label-ok"
        no_css = "sc-label-wrong" if row.get("wrong_no") else "sc-label-ok"
        if status == "swapped":
            badge = '<span class="sc-badge sc-badge-flipped">✗ Swapped</span>'
        elif status == "unknown":
            badge = '<span class="sc-badge sc-badge-unknown">Can\'t tell</span>'
        else:
            badge = '<span class="sc-badge sc-badge-same">✓ OK</span>'
        body.append(
            f'<tr class="{row_css}">'
            f'<td class="sc-td-question">{html.escape(row["question"])}'
            f'<div class="sc-quote">{html.escape(row.get("language", ""))}</div></td>'
            f'<td class="{yes_css}">{html.escape(row["saved_yes"])}</td>'
            f'<td class="{no_css}">{html.escape(row["saved_no"])}</td>'
            f"<td>{badge}</td></tr>"
        )
    return (
        '<div class="sc-table-wrap"><table class="sc-table">'
        '<thead><tr><th>Question</th><th>Saved as "yes"</th>'
        '<th>Saved as "no"</th><th>Check</th></tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


# --- the Gemini request counter line -------------------------------------------

def requests_left_text(left: int) -> str:
    """The small line near the top of the page.  "about", because Google
    does not report the real number."""
    return f"Gemini requests left today: about {left} of 20"


def low_requests_text(left: int) -> str:
    """A gentle warning shown when 3 or fewer requests are left today."""
    if left <= 0:
        return (
            "No Gemini requests left today. The free daily limit resets at "
            "midnight Pacific time (9 AM Lagos)."
        )
    word = "request" if left == 1 else "requests"
    return (
        f"Only about {left} Gemini {word} left today. The free daily limit "
        "resets at midnight Pacific time (9 AM Lagos)."
    )


# --- the summary line ----------------------------------------------------------

def _counted(count: int, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def summary_line_html(flipped: int, swapped: int, no_effect: int) -> str:
    """The one summary line at the end of the flow, e.g. "1 flipped question
    · 1 swapped Yes/No label · 1 change with no routing effect"."""
    parts = [
        _counted(flipped, "flipped question", "flipped questions"),
        _counted(swapped, "swapped Yes/No label", "swapped Yes/No labels"),
        _counted(no_effect, "change with no routing effect", "changes with no routing effect"),
    ]
    return f'<div class="sc-summary-line">{" · ".join(parts)}</div>'


# --- review badges (per-question verdict controls) -----------------------------

VERDICT_BADGES = {
    "MEANING CHANGED": ("sc-badge-flipped", "Meaning changed"),
    "SAME MEANING": ("sc-badge-same", "Same meaning"),
    "NEEDS A PERSON TO DECIDE": ("sc-badge-changed", "Needs a person"),
}


def verdict_words(verdict: str) -> str:
    """The plain words for a verdict, e.g. "Meaning changed"."""
    return VERDICT_BADGES.get(verdict, ("sc-badge-unknown", verdict))[1]


def verdict_badge(verdict: str, prefix: str = "") -> str:
    """A coloured pill for a verdict; "prefix" says whose it is, e.g.
    "AI said: " or "You said: "."""
    css, label = VERDICT_BADGES.get(verdict, ("sc-badge-unknown", verdict))
    return f'<span class="sc-badge {css}">{html.escape(prefix + label)}</span>'


# --- the FAQ and footer --------------------------------------------------------

FAQ = [
    (
        "What does SkipCheck check?",
        "It reads a translated survey form and looks for yes/no questions whose "
        "translation changes which households are asked what. For each language "
        "it reads who is asked about, what is asked, how many, whether it is "
        "positive or negative, and the time frame. Then it runs made-up example "
        "households through the form's real skip rules to see who loses a "
        "follow-up question. It also checks whether the Yes/No answer labels "
        "sit on the wrong answer codes.",
    ),
    (
        "Which forms work?",
        "XLSForm spreadsheets (.xlsx) from ODK or KoboToolbox: a survey sheet "
        "with question types, names, labels in each language and skip rules "
        "(the relevant column), and a choices sheet with the answer labels in "
        "each language.",
    ),
    (
        "Does SkipCheck change my form?",
        "No. It only reads the uploaded file. Your review decisions are saved "
        "in a separate review file, and Gemini's answers in a separate "
        "saved-answers file. The form itself is never edited.",
    ),
    (
        "What is sent to Gemini?",
        "Only the question text: each yes/no question's name, its label in "
        "every language, and its Yes/No answer labels. No answers and no "
        "household data are sent. It goes to Google's Gemini service, so use "
        "SkipCheck only on forms that are not sensitive.",
    ),
    (
        "Why does a person review the AI's verdicts?",
        "Gemini can misread a translation; it has called a correct translation "
        "meaning changed before. SkipCheck never treats the AI as final: you "
        "agree with each verdict or set it yourself, and the household test "
        "only runs on the verdicts you confirmed.",
    ),
    (
        "What does \"meaning changed, nobody skipped\" mean?",
        "The translation changed the meaning, but no household ends up getting "
        "a different follow-up question because of it, for example when no "
        "skip rule depends on that question. It is listed for information and "
        "not counted as a problem.",
    ),
    (
        "What does \"check by hand\" mean?",
        "The meaning changed, but SkipCheck could not build an example "
        "household that shows a difference, for example when only the time "
        "frame differs or the example household's answers are missing. It is "
        "not counted as a problem; a person should read that question by hand.",
    ),
    (
        "What are the limits?",
        "Only yes/no questions are checked; text, number and multiple-choice "
        "questions are ignored. Skip rules are read from the relevant column "
        "only. For the Yes/No label check, languages whose words for yes and "
        "no are not in SkipCheck's word list are reported as \"can't tell\" "
        "rather than guessed.",
    ),
]


def footer_html() -> str:
    """The simple footer under the FAQ."""
    return (
        '<div class="sc-footer">SkipCheck — checks translated yes/no questions '
        "in XLSForm surveys. Your form is never changed.</div>"
    )
