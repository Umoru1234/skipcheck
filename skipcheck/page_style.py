"""Look and feel of the SkipCheck page: colours, badges and cards.

Pure text and HTML helpers, no checks and no Streamlit calls, so the page
only has to place them and tests can read them directly.  Every colour is
chosen for both light and dark mode.
"""

import html

# Colours for the two themes.  Light colours are dark ink on pale tints;
# dark colours are light ink on soft translucent tints over the dark page.
PALETTES = {
    "light": {
        "text": "#1f2430",
        "muted": "#5c6470",
        "card_bg": "#ffffff",
        "card_border": "#dfe3ec",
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
        "text": "#e8ebf2",
        "muted": "#a4acba",
        "card_bg": "#1e2230",
        "card_border": "#343b4e",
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
.sc-tagline {{ font-size: 1.15rem; color: {p['muted']}; margin: -0.3rem 0 0.6rem 0; }}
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
.sc-total {{ display: flex; align-items: baseline; gap: 0.6rem; margin: 0.2rem 0 0.4rem 0; }}
.sc-total-number {{ font-size: 3.4rem; font-weight: 800; line-height: 1; }}
.sc-total-label {{ font-size: 1.35rem; font-weight: 600; color: {p['text']}; }}
.sc-total-bad .sc-total-number {{ color: {p['total_bad']}; }}
.sc-total-good .sc-total-number {{ color: {p['total_good']}; }}
.sc-card {{
  background: {p['card_bg']}; border: 1px solid {p['card_border']};
  border-radius: 0.75rem; padding: 0.85rem 1rem; margin: 0.55rem 0;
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


def total_html(total: int) -> str:
    """The problem count shown large at the top of Results."""
    word = "problem found" if total == 1 else "problems found"
    mood = "sc-total-bad" if total else "sc-total-good"
    return (
        f'<div class="sc-total {mood}">'
        f'<span class="sc-total-number">{total}</span>'
        f'<span class="sc-total-label">{word}</span></div>'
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
