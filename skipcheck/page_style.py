"""Look and feel of the SkipCheck page: colours, steps, badges and cards.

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
        "panel_bg": "#f7f9fc",
        "text": "#1f2430",
        "muted": "#5c6470",
        "border": "#e3e6ee",
        "accent": "#2563eb",
        "accent_text": "#ffffff",
        "accent_soft": "#eaf1ff",
        "accent_soft_text": "#1d4ed8",
        "card_bg": "#ffffff",
        "card_border": "#dfe3ec",
        "table_head_bg": "#f3f5f9",
        "locked_bg": "#f1f3f6",
        "locked_text": "#8a92a0",
        "locked_border": "#e2e5eb",
        "done_bg": "#e4f6e9",
        "done_text": "#176c34",
        "red_bg": "#fde8e8",
        "red_text": "#b4231f",
        "red_border": "#f3b4b1",
        "green_bg": "#e4f6e9",
        "green_text": "#176c34",
        "green_border": "#a9dcb8",
        "amber_bg": "#fff1d6",
        "amber_text": "#8a5300",
        "amber_border": "#f0cc8a",
        "asks_bg": "#e4f6e9",
        "asks_text": "#176c34",
        "skips_bg": "#fde8e8",
        "skips_text": "#b4231f",
        "total_bad": "#c62828",
        "total_good": "#1b7f3b",
    },
    "dark": {
        "page_bg": "#0e1117",
        "panel_bg": "#161b26",
        "text": "#e8ebf2",
        "muted": "#a4acba",
        "border": "#2b3242",
        "accent": "#60a5fa",
        "accent_text": "#0b1220",
        "accent_soft": "rgba(96, 165, 250, 0.16)",
        "accent_soft_text": "#93c5fd",
        "card_bg": "#161b26",
        "card_border": "#2b3242",
        "table_head_bg": "#1a2030",
        "locked_bg": "#161a22",
        "locked_text": "#737b8a",
        "locked_border": "#262c3a",
        "done_bg": "rgba(74, 222, 128, 0.14)",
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
    },
}


def _css(p: dict) -> str:
    return f"""
.stApp {{ background-color: {p['page_bg']}; }}
.block-container {{ padding-top: 2.4rem; padding-bottom: 3.5rem; max-width: 1120px; }}
h1 {{ letter-spacing: -0.02em; }}
div.stButton > button {{ border-radius: 0.65rem; font-weight: 600; padding: 0.45rem 1.05rem; }}
div.stButton > button[kind="primary"] {{
  background: {p['accent']}; border-color: {p['accent']}; color: {p['accent_text']};
}}
div[data-testid="stExpander"] details {{
  border-radius: 0.75rem; border: 1px solid {p['border']}; background: {p['card_bg']};
}}
.sc-tagline {{ font-size: 1.15rem; color: {p['muted']}; margin: -0.3rem 0 0.8rem 0; }}
.sc-steps {{ display: flex; gap: 0.6rem; flex-wrap: wrap; margin: 0.6rem 0 0.9rem 0; }}
.sc-step {{
  flex: 1 1 160px; display: flex; align-items: center; gap: 0.55rem;
  padding: 0.65rem 0.85rem; border-radius: 0.8rem; border: 1px solid {p['border']};
  background: {p['panel_bg']}; color: {p['text']}; font-weight: 600; font-size: 0.95rem;
}}
.sc-step-num {{
  display: inline-flex; width: 1.6rem; height: 1.6rem; align-items: center;
  justify-content: center; border-radius: 999px; font-size: 0.85rem; font-weight: 700;
  background: {p['locked_bg']}; color: {p['locked_text']}; flex: none;
}}
.sc-step-text {{ display: flex; flex-direction: column; line-height: 1.2; }}
.sc-step-current {{ border-color: {p['accent']}; background: {p['accent_soft']}; color: {p['accent_soft_text']}; }}
.sc-step-current .sc-step-num {{ background: {p['accent']}; color: {p['accent_text']}; }}
.sc-step-done .sc-step-num {{ background: {p['done_bg']}; color: {p['done_text']}; }}
.sc-step-locked {{ color: {p['locked_text']}; opacity: 0.85; }}
.sc-step-reason {{ font-weight: 400; font-size: 0.78rem; color: {p['locked_text']}; }}
.sc-faq {{
  background: {p['panel_bg']}; border: 1px solid {p['border']}; border-radius: 0.9rem;
  padding: 1rem 1.25rem; margin: 0.4rem 0 1rem 0; color: {p['text']};
}}
.sc-faq-title {{ margin: 0 0 0.4rem 0; font-size: 1.15rem; color: {p['text']}; }}
.sc-faq-item {{ padding: 0.45rem 0; border-top: 1px solid {p['border']}; }}
.sc-faq-q {{ font-weight: 700; margin-top: 0.4rem; }}
.sc-faq-a {{ margin: 0.2rem 0 0 0; color: {p['muted']}; }}
.sc-badge {{
  display: inline-block; padding: 0.15rem 0.65rem; border-radius: 999px;
  font-size: 0.85rem; font-weight: 600; border: 1px solid; white-space: nowrap;
  color: {p['text']};
}}
.sc-badge-changed {{ background: {p['red_bg']}; color: {p['red_text']}; border-color: {p['red_border']}; }}
.sc-badge-same {{ background: {p['green_bg']}; color: {p['green_text']}; border-color: {p['green_border']}; }}
.sc-badge-person {{ background: {p['amber_bg']}; color: {p['amber_text']}; border-color: {p['amber_border']}; }}
.sc-review-head {{ display: flex; align-items: center; gap: 0.6rem; flex-wrap: wrap; margin: 0.1rem 0 0.5rem 0; }}
.sc-qname {{ font-weight: 700; font-size: 1.05rem; color: {p['text']}; }}
.sc-summary {{ display: flex; gap: 0.75rem; flex-wrap: wrap; margin: 0.4rem 0 0.9rem 0; }}
.sc-summary-card {{
  flex: 1 1 190px; background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-radius: 0.85rem; padding: 0.9rem 1.1rem; color: {p['text']};
}}
.sc-summary-number {{ font-size: 2.4rem; font-weight: 800; line-height: 1.1; }}
.sc-summary-label {{ color: {p['muted']}; font-size: 0.95rem; font-weight: 600; }}
.sc-summary-bad .sc-summary-number {{ color: {p['total_bad']}; }}
.sc-summary-good .sc-summary-number {{ color: {p['total_good']}; }}
.sc-total {{ display: flex; align-items: baseline; gap: 0.6rem; margin: 0.2rem 0 0.4rem 0; }}
.sc-total-number {{ font-size: 3.4rem; font-weight: 800; line-height: 1; }}
.sc-total-label {{ font-size: 1.35rem; font-weight: 600; color: {p['text']}; }}
.sc-total-bad .sc-total-number {{ color: {p['total_bad']}; }}
.sc-total-good .sc-total-number {{ color: {p['total_good']}; }}
.sc-table-wrap {{
  overflow-x: auto; border: 1px solid {p['border']}; border-radius: 0.8rem;
  margin: 0.5rem 0 1.1rem 0; background: {p['card_bg']};
}}
.sc-table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; color: {p['text']}; }}
.sc-table th {{
  background: {p['table_head_bg']}; text-align: left; padding: 0.6rem 0.75rem;
  border-bottom: 1px solid {p['border']}; font-weight: 700;
}}
.sc-table td {{ padding: 0.55rem 0.75rem; border-bottom: 1px solid {p['border']}; vertical-align: top; }}
.sc-table tr:last-child td {{ border-bottom: none; }}
.sc-td-q {{ font-weight: 700; }}
.sc-td-follow {{ font-weight: 600; }}
.sc-cell-asked {{ color: {p['green_text']}; font-weight: 600; }}
.sc-cell-skipped {{ color: {p['red_text']}; font-weight: 700; }}
.sc-cell-none {{ color: {p['muted']}; }}
.sc-card {{
  background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-radius: 0.85rem; padding: 0.9rem 1.05rem; margin: 0.55rem 0;
  color: {p['text']};
}}
.sc-card-title {{ font-weight: 700; font-size: 1.05rem; margin-bottom: 0.25rem; }}
.sc-card-row {{ margin: 0.15rem 0; }}
.sc-chip {{
  display: inline-block; padding: 0.1rem 0.55rem; border-radius: 0.5rem;
  font-size: 0.9rem; font-weight: 600; margin: 0.1rem 0.3rem 0.1rem 0;
}}
.sc-chip-asks {{ background: {p['asks_bg']}; color: {p['asks_text']}; }}
.sc-chip-skips {{ background: {p['skips_bg']}; color: {p['skips_text']}; }}
.sc-card-note {{ color: {p['muted']}; font-size: 0.9rem; margin-top: 0.35rem; }}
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


# --- the step bar --------------------------------------------------------------

STEP_NAMES = ["Upload", "Meaning check", "Review", "Results"]


def step_bar_html(current: int, readiness) -> str:
    """The four steps across the top.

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


def faq_html() -> str:
    """The FAQ in plain words, shown when the FAQ button at the top is used."""
    items = "".join(
        '<div class="sc-faq-item">'
        f'<div class="sc-faq-q">{html.escape(question)}</div>'
        f'<p class="sc-faq-a">{html.escape(answer)}</p></div>'
        for question, answer in FAQ
    )
    return f'<div class="sc-faq"><h3 class="sc-faq-title">FAQ</h3>{items}</div>'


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
    """The three summary cards at the top of Results."""
    cards = [
        (
            "sc-summary-bad" if problems else "sc-summary-good",
            problems,
            "problem found" if problems == 1 else "problems found",
        ),
        ("", nobody_skipped, "meaning changed, nobody skipped"),
        ("", check_by_hand, "check by hand"),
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


def problem_card_html(
    question_name: str,
    follow_up: str,
    asked_in,
    skipped_in,
    description: str = "",
) -> str:
    """One problem as a short card: the question in bold, the follow-up a
    household loses, and which language asks it and which skips it."""
    asked = ", ".join(html.escape(language) for language in asked_in)
    skipped = ", ".join(html.escape(language) for language in skipped_in)
    note = (
        f'<div class="sc-card-note">{html.escape(description)}</div>'
        if description
        else ""
    )
    return (
        '<div class="sc-card">'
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
