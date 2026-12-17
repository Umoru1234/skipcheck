"""Look and feel of the SkipCheck page: colours, hero, steps, badges and cards.

Pure text and HTML helpers, no checks and no Streamlit calls, so the page
only has to place them and tests can read them directly.  Every colour is
chosen for both light and dark mode.
"""

import html

# Colours for the two themes.  Light is white and pale tints with dark ink;
# dark is soft translucent tints and light ink over a dark page.
PALETTES = {
    "light": {
        "page_bg": "#ffffff",
        "panel_bg": "#f8fafc",
        "text": "#0f172a",
        "muted": "#64748b",
        "border": "#e2e8f0",
        "accent": "#4f46e5",
        "accent_text": "#ffffff",
        "accent_soft": "#eef2ff",
        "accent_soft_text": "#4338ca",
        "card_bg": "#ffffff",
        "card_border": "#e2e8f0",
        "table_head_bg": "#f8fafc",
        "locked_bg": "#f1f5f9",
        "locked_text": "#94a3b8",
        "locked_border": "#e2e8f0",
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
        "hero_from": "#eef2ff",
        "hero_to": "#fdf2f8",
        "shadow": "rgba(15, 23, 42, 0.08)",
        "shadow_strong": "rgba(15, 23, 42, 0.14)",
    },
    "dark": {
        "page_bg": "#0b0f17",
        "panel_bg": "#111827",
        "text": "#f1f5f9",
        "muted": "#94a3b8",
        "border": "#1f2937",
        "accent": "#818cf8",
        "accent_text": "#0b0f17",
        "accent_soft": "rgba(129, 140, 248, 0.16)",
        "accent_soft_text": "#c7d2fe",
        "card_bg": "#111827",
        "card_border": "#1f2937",
        "table_head_bg": "#131c2b",
        "locked_bg": "#111827",
        "locked_text": "#64748b",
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
        "hero_from": "rgba(129, 140, 248, 0.22)",
        "hero_to": "rgba(236, 72, 153, 0.12)",
        "shadow": "rgba(0, 0, 0, 0.35)",
        "shadow_strong": "rgba(0, 0, 0, 0.5)",
    },
}

_FONT = (
    "'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, "
    "Helvetica, Arial, sans-serif"
)


def _css(p: dict) -> str:
    return f"""
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
#MainMenu, footer, header[data-testid="stHeader"], [data-testid="stToolbar"] {{
  display: none !important;
}}
html, body, .stApp, .stApp p, .stApp h1, .stApp h2, .stApp h3, .stApp h4,
.stApp label, .stApp button, .stApp input, .stApp textarea, .stApp table {{
  font-family: {_FONT};
}}
.stApp, [data-testid="stAppViewContainer"] {{ background: {p['page_bg']}; color: {p['text']}; }}
.block-container {{
  padding-top: 1rem !important; padding-bottom: 2.5rem; max-width: 1100px;
  margin: 0 auto;
}}
h1, h2, h3, h4 {{ letter-spacing: -0.02em; color: {p['text']}; }}
.sc-hero {{
  background: linear-gradient(135deg, {p['hero_from']} 0%, {p['page_bg']} 55%, {p['hero_to']} 100%);
  border: 1px solid {p['border']}; border-radius: 1.4rem;
  padding: 2.6rem 1.5rem 1.8rem 1.5rem; text-align: center; margin: 0.2rem 0 1.4rem 0;
}}
.sc-hero-title {{
  font-size: 3.4rem; font-weight: 800; letter-spacing: -0.04em; line-height: 1.05;
  margin: 0; color: {p['text']};
}}
.sc-hero-tagline {{
  font-size: 1.35rem; font-weight: 700; color: {p['text']};
  margin: 0.8rem auto 0.4rem auto; max-width: 720px;
}}
.sc-hero-sub {{
  font-size: 1rem; color: {p['muted']}; margin: 0 auto; max-width: 680px;
}}
.sc-how {{ display: flex; gap: 0.9rem; flex-wrap: wrap; margin-top: 1.7rem; text-align: left; }}
.sc-how-card {{
  flex: 1 1 200px; background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-radius: 0.95rem; padding: 1rem 1.05rem;
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
  transition: transform 0.18s ease, box-shadow 0.18s ease, border-color 0.18s ease;
}}
.sc-how-card:hover {{
  transform: translateY(-3px); border-color: {p['accent']};
  box-shadow: 0 10px 26px {p['shadow_strong']};
}}
.sc-how-icon {{
  display: inline-flex; width: 2.2rem; height: 2.2rem; align-items: center;
  justify-content: center; border-radius: 0.65rem; background: {p['accent_soft']};
  color: {p['accent_soft_text']}; margin-bottom: 0.5rem;
}}
.sc-how-title {{ font-weight: 700; font-size: 0.98rem; color: {p['text']}; }}
.sc-how-text {{ font-size: 0.86rem; color: {p['muted']}; margin-top: 0.15rem; }}
div.stButton > button {{
  border-radius: 0.7rem; font-weight: 600; padding: 0.5rem 1.1rem;
  transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease,
    background 0.15s ease;
}}
div.stButton > button:hover {{
  transform: translateY(-1px); box-shadow: 0 6px 16px {p['shadow_strong']};
  border-color: {p['accent']};
}}
div.stButton > button[kind="primary"] {{
  background: {p['accent']}; border-color: {p['accent']}; color: {p['accent_text']};
}}
div.stButton > button[kind="primary"]:hover {{ filter: brightness(1.06); }}
div[data-testid="stExpander"] details {{
  border-radius: 0.85rem; border: 1px solid {p['card_border']}; background: {p['card_bg']};
  box-shadow: 0 1px 2px {p['shadow']};
}}
.sc-steps {{ display: flex; align-items: flex-start; margin: 0.2rem 0 1.1rem 0; }}
.sc-step {{
  flex: 1 1 0; position: relative; text-align: center; padding: 0 0.3rem;
  color: {p['muted']}; font-size: 0.9rem; font-weight: 600;
}}
.sc-step:not(:last-child)::after {{
  content: ""; position: absolute; top: 1.05rem; left: calc(50% + 1.45rem);
  right: calc(-50% + 1.45rem); height: 3px; border-radius: 2px;
  background: {p['locked_border']};
}}
.sc-step-done:not(:last-child)::after {{ background: {p['accent']}; }}
.sc-step-num {{
  display: inline-flex; width: 2.2rem; height: 2.2rem; align-items: center;
  justify-content: center; border-radius: 999px; font-size: 0.95rem; font-weight: 700;
  background: {p['locked_bg']}; color: {p['locked_text']};
  border: 2px solid {p['locked_border']}; position: relative; z-index: 1;
  transition: transform 0.15s ease, box-shadow 0.15s ease;
}}
.sc-step-text {{ display: flex; flex-direction: column; align-items: center; margin-top: 0.4rem; line-height: 1.25; }}
.sc-step-current {{ color: {p['accent_soft_text']}; }}
.sc-step-current .sc-step-num {{
  background: {p['accent']}; color: {p['accent_text']}; border-color: {p['accent']};
  box-shadow: 0 0 0 5px {p['accent_soft']};
}}
.sc-step-done .sc-step-num {{
  background: {p['done_bg']}; color: {p['done_text']}; border-color: {p['done_text']};
}}
.sc-step-locked {{ color: {p['locked_text']}; opacity: 0.9; }}
.sc-step-reason {{ font-weight: 400; font-size: 0.75rem; color: {p['locked_text']}; }}
.st-key-upload-card {{
  border: 2px dashed {p['locked_border']}; border-radius: 1.2rem;
  background: {p['panel_bg']}; padding: 2.2rem 1.5rem 1.6rem 1.5rem;
  max-width: 660px; margin: 0.4rem auto 1rem auto; text-align: center;
  transition: border-color 0.2s ease, box-shadow 0.2s ease, background 0.2s ease;
}}
.st-key-upload-card:hover {{
  border-color: {p['accent']}; box-shadow: 0 10px 30px {p['shadow']};
}}
.sc-upload-icon {{
  display: inline-flex; width: 3.4rem; height: 3.4rem; align-items: center;
  justify-content: center; border-radius: 1rem; background: {p['accent_soft']};
  color: {p['accent_soft_text']}; margin-bottom: 0.7rem;
}}
.sc-upload-title {{ font-size: 1.3rem; font-weight: 700; color: {p['text']}; }}
.sc-upload-types {{ font-size: 0.9rem; color: {p['muted']}; margin: 0.25rem 0 0.9rem 0; }}
.st-key-upload-card [data-testid="stFileUploaderDropzone"] {{
  background: transparent; border: none; padding: 0.2rem; justify-content: center;
}}
.st-key-upload-card [data-testid="stFileUploaderDropzoneInstructions"] {{ display: none; }}
.st-key-upload-card .stButton {{ display: flex; justify-content: center; margin-top: 0.4rem; }}
.sc-badge {{
  display: inline-block; padding: 0.15rem 0.65rem; border-radius: 999px;
  font-size: 0.82rem; font-weight: 600; border: 1px solid; white-space: nowrap;
  color: {p['text']};
}}
.sc-badge-changed {{ background: {p['red_bg']}; color: {p['red_text']}; border-color: {p['red_border']}; }}
.sc-badge-same {{ background: {p['green_bg']}; color: {p['green_text']}; border-color: {p['green_border']}; }}
.sc-badge-person {{ background: {p['amber_bg']}; color: {p['amber_text']}; border-color: {p['amber_border']}; }}
.sc-review-head {{ display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; margin: 0.1rem 0 0.5rem 0; }}
.sc-qname {{ font-weight: 700; font-size: 1.05rem; color: {p['text']}; }}
.sc-summary {{ display: flex; gap: 0.9rem; flex-wrap: wrap; margin: 0.4rem 0 0.9rem 0; }}
.sc-summary-card {{
  flex: 1 1 200px; background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-radius: 1rem; padding: 1.1rem 1.2rem; color: {p['text']};
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}}
.sc-summary-card:hover {{ transform: translateY(-3px); box-shadow: 0 10px 26px {p['shadow_strong']}; }}
.sc-summary-number {{ font-size: 2.9rem; font-weight: 800; line-height: 1.05; }}
.sc-summary-label {{ color: {p['muted']}; font-size: 0.92rem; font-weight: 600; margin-top: 0.2rem; }}
.sc-summary-bad .sc-summary-number {{ color: {p['total_bad']}; }}
.sc-summary-good .sc-summary-number {{ color: {p['total_good']}; }}
.sc-summary-warn .sc-summary-number {{ color: {p['amber_text']}; }}
.sc-summary-info .sc-summary-number {{ color: {p['accent_soft_text']}; }}
.sc-total {{ display: flex; align-items: baseline; gap: 0.6rem; margin: 0.2rem 0 0.4rem 0; }}
.sc-total-number {{ font-size: 3.4rem; font-weight: 800; line-height: 1; }}
.sc-total-label {{ font-size: 1.35rem; font-weight: 600; color: {p['text']}; }}
.sc-total-bad .sc-total-number {{ color: {p['total_bad']}; }}
.sc-total-good .sc-total-number {{ color: {p['total_good']}; }}
.sc-table-wrap {{
  overflow-x: auto; border: 1px solid {p['border']}; border-radius: 0.9rem;
  margin: 0.5rem 0 1.2rem 0; background: {p['card_bg']};
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
}}
.sc-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; color: {p['text']}; }}
.sc-table th {{
  background: {p['table_head_bg']}; text-align: left; padding: 0.65rem 0.8rem;
  border-bottom: 1px solid {p['border']}; font-weight: 700;
}}
.sc-table td {{ padding: 0.6rem 0.8rem; border-bottom: 1px solid {p['border']}; vertical-align: top; }}
.sc-table tr:last-child td {{ border-bottom: none; }}
.sc-td-q {{ font-weight: 700; }}
.sc-td-follow {{ font-weight: 600; }}
.sc-cell-asked {{ color: {p['green_text']}; font-weight: 600; }}
.sc-cell-skipped {{ color: {p['red_text']}; font-weight: 700; }}
.sc-cell-none {{ color: {p['muted']}; }}
.sc-card {{
  background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-left: 5px solid {p['card_border']};
  border-radius: 0.9rem; padding: 0.95rem 1.1rem; margin: 0.6rem 0;
  color: {p['text']};
  box-shadow: 0 1px 2px {p['shadow']}, 0 6px 18px {p['shadow']};
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}}
.sc-card:hover {{ transform: translateY(-2px); box-shadow: 0 10px 26px {p['shadow_strong']}; }}
.sc-card-flip {{ border-left-color: {p['total_bad']}; }}
.sc-card-label {{ border-left-color: {p['orange']}; }}
.sc-card-noskip {{ border-left-color: {p['grey_edge']}; }}
.sc-card-title {{ font-weight: 700; font-size: 1.05rem; margin-bottom: 0.25rem; }}
.sc-card-row {{ margin: 0.15rem 0; }}
.sc-chip {{
  display: inline-block; padding: 0.12rem 0.6rem; border-radius: 0.55rem;
  font-size: 0.88rem; font-weight: 600; margin: 0.15rem 0.3rem 0.1rem 0;
}}
.sc-chip-asks {{ background: {p['asks_bg']}; color: {p['asks_text']}; }}
.sc-chip-skips {{ background: {p['skips_bg']}; color: {p['skips_text']}; }}
.sc-card-note {{ color: {p['muted']}; font-size: 0.9rem; margin-top: 0.35rem; }}
.sc-faq-a {{ color: {p['muted']}; margin: 0; }}
.sc-footer {{
  margin-top: 2.5rem; padding-top: 1.2rem; border-top: 1px solid {p['border']};
  text-align: center; color: {p['muted']}; font-size: 0.85rem;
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


# --- the hero ------------------------------------------------------------------

_UPLOAD_ICON = (
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M12 16V4"/><path d="m6 10 6-6 6 6"/><path d="M4 20h16"/></svg>'
)
_COMPARE_ICON = (
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/>'
    '<path d="M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9S9.5 5.6 12 3Z"/></svg>'
)
_SKIP_ICON = (
    '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/>'
    '<circle cx="9" cy="7" r="4"/><path d="M17 11h6"/><path d="M20 8v6"/></svg>'
)
_DROP_ICON = (
    '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">'
    '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/>'
    '<path d="M14 2v6h6"/><path d="M12 18v-6"/><path d="m9 15 3-3 3 3"/></svg>'
)


def hero_html() -> str:
    """The hero at the top: big title, bold tagline, short line and the
    three "how it works" cards."""
    cards = [
        (
            _UPLOAD_ICON,
            "Upload your form",
            "An XLSForm from ODK or KoboToolbox, in any number of languages.",
        ),
        (
            _COMPARE_ICON,
            "AI compares each language",
            "Gemini reads every language's wording side by side, question by question.",
        ),
        (
            _SKIP_ICON,
            "See who gets skipped",
            "Example households run through the real skip rules show who loses a follow-up.",
        ),
    ]
    card_html = "".join(
        '<div class="sc-how-card">'
        f'<div class="sc-how-icon">{icon}</div>'
        f'<div class="sc-how-title">{html.escape(title)}</div>'
        f'<div class="sc-how-text">{html.escape(text)}</div></div>'
        for icon, title, text in cards
    )
    return (
        '<section class="sc-hero">'
        '<h1 class="sc-hero-title">SkipCheck</h1>'
        '<p class="sc-hero-tagline">Catch translated yes/no questions that send '
        "households down the wrong path.</p>"
        '<p class="sc-hero-sub">Upload a translated survey form, let AI compare '
        "each language, and see which households would lose a follow-up question "
        "— before your survey goes to the field.</p>"
        f'<div class="sc-how">{card_html}</div>'
        "</section>"
    )


def upload_card_html() -> str:
    """The heading inside the upload card (the uploader and sample button
    are placed inside the same card by the page)."""
    return (
        f'<div class="sc-upload-icon">{_DROP_ICON}</div>'
        '<div class="sc-upload-title">Drop your XLSForm here</div>'
        '<div class="sc-upload-types">Accepted file types: .xlsx — an XLSForm '
        "from ODK or KoboToolbox</div>"
    )


# --- the step bar --------------------------------------------------------------

STEP_NAMES = ["Upload", "Meaning check", "Review", "Results"]


def step_bar_html(current: int, readiness) -> str:
    """The four steps across the top as a progress bar of circles joined by
    lines.

    "readiness" has one item per step: None when the step is ready, or a
    short plain reason (e.g. "Upload a form first") when it is locked.
    """
    parts = ['<div class="sc-steps">']
    for number, name in enumerate(STEP_NAMES, 1):
        reason = readiness[number - 1]
        classes = ["sc-step"]
        if number == current:
            classes.append("sc-step-current")
        elif reason is not None:
            classes.append("sc-step-locked")
        elif number < current:
            classes.append("sc-step-done")
        badge = "✓" if "sc-step-done" in classes else str(number)
        reason_html = (
            f'<span class="sc-step-reason">{html.escape(reason)}</span>'
            if reason
            else ""
        )
        parts.append(
            f'<div class="{" ".join(classes)}">'
            f'<span class="sc-step-num">{badge}</span>'
            f'<span class="sc-step-text">{number} {html.escape(name)}'
            f"{reason_html}</span></div>"
        )
    parts.append("</div>")
    return "".join(parts)


# --- the FAQ -------------------------------------------------------------------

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


# --- badges, summary, table and cards ------------------------------------------

# What the AI's verdicts are called on a badge, and their colour.
VERDICT_BADGES = {
    "MEANING CHANGED": ("sc-badge-changed", "Meaning changed"),
    "SAME MEANING": ("sc-badge-same", "Same meaning"),
    "NEEDS A PERSON TO DECIDE": ("sc-badge-person", "Needs a person"),
}


def verdict_badge(verdict: str) -> str:
    """A coloured pill for one of the AI's verdicts."""
    css, label = VERDICT_BADGES.get(verdict, ("sc-badge-person", verdict))
    return f'<span class="sc-badge {css}">{html.escape(label)}</span>'


def summary_cards_html(problems: int, nobody_skipped: int, check_by_hand: int) -> str:
    """The three big coloured number cards at the top of Results."""
    cards = [
        (
            "sc-summary-bad" if problems else "sc-summary-good",
            problems,
            "problem found" if problems == 1 else "problems found",
        ),
        ("sc-summary-warn", nobody_skipped, "meaning changed, nobody skipped"),
        ("sc-summary-info", check_by_hand, "check by hand"),
    ]
    parts = ['<div class="sc-summary">']
    for mood, value, label in cards:
        parts.append(
            f'<div class="sc-summary-card {mood}">'
            f'<div class="sc-summary-number">{value}</div>'
            f'<div class="sc-summary-label">{label}</div></div>'
        )
    parts.append("</div>")
    return "".join(parts)


def total_html(total: int) -> str:
    """The problem count shown large (kept for simple one-number use)."""
    word = "problem found" if total == 1 else "problems found"
    mood = "sc-total-bad" if total else "sc-total-good"
    return (
        f'<div class="sc-total {mood}">'
        f'<span class="sc-total-number">{total}</span>'
        f'<span class="sc-total-label">{word}</span></div>'
    )


def household_table_html(languages, rows) -> str:
    """A table of example households: one column per language showing
    "asked" or "skipped" for each follow-up (skipped is marked in red).

    "rows" is a list of dicts with keys question, household, follow_up and
    status (language -> "asked", "skipped" or another word).
    """
    head = "".join(f"<th>{html.escape(language)}</th>" for language in languages)
    body = []
    for row in rows:
        cells = "".join(
            f'<td class="sc-cell-{html.escape(str(row["status"].get(language, "none")))}">'
            f'{html.escape(str(row["status"].get(language, "—")))}</td>'
            for language in languages
        )
        body.append(
            "<tr>"
            f'<td class="sc-td-q">{html.escape(row["question"])}</td>'
            f'<td>{html.escape(row["household"])}</td>'
            f'<td class="sc-td-follow">{html.escape(row["follow_up"])}</td>'
            f"{cells}</tr>"
        )
    return (
        '<div class="sc-table-wrap"><table class="sc-table">'
        "<thead><tr><th>Question</th><th>Example household</th>"
        f"<th>Follow-up</th>{head}</tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


# Left-edge colour of a problem card: red flip, orange label, grey nobody skipped.
CARD_KINDS = {"flip": "sc-card-flip", "label": "sc-card-label", "noskip": "sc-card-noskip"}


def problem_card_html(
    question_name: str,
    follow_up: str,
    asked_in,
    skipped_in,
    description: str = "",
    kind: str = "flip",
) -> str:
    """One problem as a card with a coloured left edge: the question in bold,
    the follow-up a household loses, and which language asks it and skips it."""
    asked = ", ".join(html.escape(language) for language in asked_in)
    skipped = ", ".join(html.escape(language) for language in skipped_in)
    note = (
        f'<div class="sc-card-note">{html.escape(description)}</div>'
        if description
        else ""
    )
    return (
        f'<div class="sc-card {CARD_KINDS.get(kind, "sc-card-flip")}">'
        f'<div class="sc-card-title">{html.escape(question_name)}</div>'
        f'<div class="sc-card-row">Loses follow-up: '
        f"<b>{html.escape(follow_up)}</b></div>"
        '<div class="sc-card-row">'
        f'<span class="sc-chip sc-chip-asks">Asked in: {asked}</span>'
        f'<span class="sc-chip sc-chip-skips">Skipped in: {skipped}</span>'
        "</div>"
        f"{note}"
        "</div>"
    )


def nobody_skipped_card_html(question_name: str) -> str:
    """A grey-edged card for a question whose meaning changed without any
    household losing a follow-up question."""
    return (
        '<div class="sc-card sc-card-noskip">'
        f'<div class="sc-card-title">{html.escape(question_name)}</div>'
        '<div class="sc-card-row">Meaning changed, but no household is skipped '
        "— no follow-up question depends on this question.</div>"
        "</div>"
    )
