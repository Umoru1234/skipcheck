"""Tests for the page's look: top bar, tables, banners, FAQ and colours."""

import html
from pathlib import Path

from skipcheck.page_style import (
    DRAG_SCRIPT,
    FAQ,
    PALETTES,
    banner_html,
    confirmed_badge_html,
    before_after_text,
    file_card_html,
    fix_result_html,
    footer_html,
    households_table_html,
    labels_table_html,
    low_requests_text,
    misrouted_banner_text,
    number_cards_html,
    page_css,
    readings_table_html,
    requests_left_text,
    summary_line_html,
    table_badge,
    top_bar_html,
    upload_box_html,
    verdict_badge,
)

DE, PT = "Deutsch (de)", "Português (pt)"


def test_top_bar_has_wordmark_and_step_links():
    readiness = [
        None, None, "Check the meaning first", "Load a form first", "Load a form first"
    ]
    bar = top_bar_html(2, readiness)
    assert 'class="sc-topbar-inner"' in bar
    assert 'class="sc-brand">SkipCheck<' in bar
    # the old blue check logo is gone: no icon beside the wordmark
    assert "sc-logo" not in bar and "<svg" not in bar.split('class="sc-brand"')[0]
    assert 'class="sc-steps"' in bar
    for label in (
        "Load form", "Check meaning", "Run households", "Yes/No labels", "Fix wording"
    ):
        assert label in bar
    assert "sc-step-done" in bar  # step 1 finished, with a small check
    assert "✓" in bar
    assert "sc-step-current" in bar  # step 2 is where we are
    assert bar.count("sc-step-locked") == 3  # steps 3, 4, 5 carry the lock icon
    assert "Check the meaning first" in bar
    assert "Load a form first" in bar
    assert "sc-pill" not in bar  # no pill shapes any more
    assert "English" not in bar and "French" not in bar


def test_file_card_shows_xlsx_icon_name_and_loaded_badge():
    card = file_card_html("household_survey.xlsx", "Sample form · fictional")
    assert "XLSX" in card
    assert "household_survey.xlsx" in card
    assert "Sample form · fictional" in card
    assert "Loaded" in card
    assert "sc-xlsx-icon" in card and "sc-loaded" in card


def test_number_cards_show_three_numbers_with_the_last_in_accent():
    cards = number_cards_html(
        [(14, "questions"), (2, "languages: " + DE + ", " + PT), (5, "yes/no questions decide a skip")]
    )
    assert cards.count('class="sc-number-card') == 3
    assert 'sc-number-value">14<' in cards
    assert 'sc-number-value">2<' in cards
    assert 'sc-number-value">5<' in cards
    assert "yes/no questions decide a skip" in cards
    assert "sc-number-accent" in cards


def test_readings_table_uses_the_forms_languages_and_badges():
    rows = [
        {
            "question": "internet_home",
            "cells": {
                DE: {"reading": "household: internet — all, positive, time frame: now", "quote": "who='household'; polarity='positive'"},
                PT: {"reading": "household: internet — any, negative, time frame: now", "quote": "who='casa'; polarity='negative'"},
            },
            "verdict": "MEANING CHANGED",
            "flipped": True,
        },
        {
            "question": "piped_water",
            "cells": {
                DE: {"reading": "household: water — any, positive, time frame: now", "quote": "what='Wasser'"},
                PT: {"reading": "household: water — any, positive, time frame: now", "quote": "what='água'"},
            },
            "verdict": "SAME MEANING",
            "flipped": False,
        },
        {
            "question": "owns_radio",
            "cells": {DE: {"note": "no reading"}, PT: {"note": "no reading"}},
            "verdict": "NEEDS A PERSON TO DECIDE",
            "flipped": False,
        },
    ]
    table = html.unescape(readings_table_html([DE, PT], rows))
    assert f"<th>{DE} says</th><th>{PT} says</th>" in table
    assert "<th>Question</th>" in table and "<th>Same meaning?</th>" in table
    assert "sc-reading" in table and "sc-quote" in table
    assert "quote: who='household'; polarity='positive'" in table
    assert "⚠ Flipped" in table and "✓ Same" in table and "⚠ Changed" in table
    assert 'class="sc-row sc-row-flipped"' in table
    assert "English" not in table and "French" not in table


def test_table_badge_words_and_colours():
    assert "sc-badge-flipped" in table_badge("MEANING CHANGED") and "Flipped" in table_badge("MEANING CHANGED")
    assert "sc-badge-changed" in table_badge("NEEDS A PERSON TO DECIDE") and "Changed" in table_badge("NEEDS A PERSON TO DECIDE")
    assert "sc-badge-same" in table_badge("SAME MEANING") and "Same" in table_badge("SAME MEANING")


def test_confirmed_badge_says_confirmed_by_you():
    badge = confirmed_badge_html()
    assert "Confirmed by you" in badge and "sc-confirmed" in badge


def test_households_table_shows_ticks_and_crosses_per_language():
    rows = [
        {
            "household": "all_children_online",
            "situation": "A household where some would answer Yes and others No.",
            "cells": {
                DE: [{"ok": True, "text": "Asked online_barriers"}],
                PT: [{"ok": False, "text": "Skipped online_barriers"}],
            },
        }
    ]
    table = households_table_html([DE, PT], rows)
    assert "<th>Household</th><th>Situation</th>" in table
    assert f"<th>{DE}</th><th>{PT}</th>" in table
    assert 'sc-cell-ok' in table and "✓" in table and "Asked online_barriers" in table
    assert 'sc-cell-bad' in table and "✗" in table and "Skipped online_barriers" in table


def test_misrouted_banner_uses_the_forms_language_and_counts():
    text = misrouted_banner_text(PT, 4, 4, 3, 1)
    assert text == (
        f"All 4 households misrouted in the {PT} version — 3 lose a follow-up, "
        "1 is asked one for no reason."
    )
    text = misrouted_banner_text(PT, 1, 3, 1, 2)
    assert text == (
        f"1 of 3 households misrouted in the {PT} version — 1 loses a follow-up, "
        "2 are asked one for no reason."
    )
    banner = banner_html("red", text)
    assert 'class="sc-banner sc-banner-red"' in banner
    yellow = banner_html("yellow", "owns_bicycle: meaning changed, nobody skipped")
    assert 'class="sc-banner sc-banner-yellow"' in yellow


def test_labels_table_ok_swapped_and_wrong_label_in_red():
    rows = [
        {
            "question": "has_electricity",
            "language": DE,
            "saved_yes": "Ja",
            "saved_no": "Nein",
            "wrong_yes": False,
            "wrong_no": False,
            "status": "ok",
        },
        {
            "question": "has_electricity",
            "language": PT,
            "saved_yes": "Não",
            "saved_no": "Sim",
            "wrong_yes": True,
            "wrong_no": True,
            "status": "swapped",
        },
    ]
    table = labels_table_html(rows)
    assert '<th>Saved as "yes"</th><th>Saved as "no"</th><th>Check</th>' in table
    assert "✓ OK" in table and "✗ Swapped" in table
    assert 'class="sc-row sc-row-swapped"' in table
    assert 'class="sc-label-wrong">Não<' in table
    assert 'class="sc-label-wrong">Sim<' in table
    assert 'class="sc-label-ok">Ja<' in table


def test_summary_line_uses_dots_and_plurals():
    line = summary_line_html(1, 1, 1)
    assert "1 flipped question · 1 swapped Yes/No label · 1 change with no routing effect" in line
    many = summary_line_html(2, 3, 0)
    assert "2 flipped questions · 3 swapped Yes/No labels · 0 changes with no routing effect" in many


def test_fix_result_banner_shows_before_and_after_in_green_red_or_amber():
    green = fix_result_html(
        "meaning", 1, 0, verdict="SAME MEANING", source_language=DE, languages=[PT]
    )
    assert "sc-banner-green" in green
    assert f"{DE} and {PT} now ask the same question" in green
    assert "Before: 1 household skipped. After: 0 skipped." in green
    red = fix_result_html(
        "meaning", 12, 12, verdict="MEANING CHANGED", source_language=DE, languages=[PT]
    )
    assert "sc-banner-red" in red and "Still meaning changed" in red
    assert "Before: 12 households skipped. After: 12 skipped." in red
    amber = fix_result_html(
        "meaning", 1, 0, verdict="NEEDS A PERSON TO DECIDE", source_language=DE, languages=[PT]
    )
    assert "sc-banner-yellow" in amber and "needs a person to decide" in amber
    label = fix_result_html("label", 1, 0, languages=[PT])
    assert "sc-banner-green" in label
    assert f"{PT}: the Yes/No labels now sit on the right codes" in label
    still = fix_result_html("label", 1, 1, languages=[PT], note="still wrong")
    assert "sc-banner-red" in still
    assert "still sit on the wrong codes" in still and "still wrong" in still
    assert before_after_text(2, 0) == "Before: 2 households skipped. After: 0 skipped."


def test_fix_banners_and_cards_have_their_own_colours_in_both_themes():
    for theme in ("light", "dark"):
        css = page_css(theme)
        assert ".sc-banner-green" in css
        assert '[class*="st-key-fix-card"]' in css
        palette = PALETTES[theme]
        assert palette["green_bg"] in css and palette["green_text"] in css


def test_faq_has_the_same_plain_words_questions_and_answers():
    assert len(FAQ) == 8
    text = html.unescape(" ".join(q + " " + a for q, a in FAQ))
    for phrase in (
        "What does SkipCheck check?",
        "ODK or KoboToolbox",
        "Does SkipCheck change my form?",
        "never edited",
        "What is sent to Gemini?",
        "Only the question text",
        "No answers and no household data are sent",
        "not sensitive",
        "Why does a person review the AI's verdicts?",
        "meaning changed, nobody skipped",
        "check by hand",
        "Only yes/no questions are checked",
    ):
        assert phrase in text, phrase


def test_footer_is_simple_and_mentions_the_form_is_never_changed():
    footer = footer_html()
    assert "sc-footer" in footer
    assert "never changed" in footer


def test_no_language_is_hard_coded_in_the_look():
    source = (
        Path(__file__).resolve().parents[1] / "skipcheck" / "page_style.py"
    ).read_text(encoding="utf-8")
    assert "English" not in source
    assert "French" not in source
    css = page_css("light")
    assert "English" not in css and "French" not in css


def test_look_hides_streamlit_chrome_uses_inter_and_white_top_bar():
    css = page_css("light")
    assert "#MainMenu" in css and "footer" in css and 'header[data-testid="stHeader"]' in css
    assert "fonts.googleapis.com/css2?family=Inter" in css
    assert "max-width: 1100px" in css
    assert "border: 2px dashed" in css  # drop box
    assert ".st-key-topbar" in css and ".sc-step-current" in css
    assert ".sc-banner-red" in css and ".sc-banner-yellow" in css
    assert ".sc-row-flipped" in css and ".sc-row-swapped" in css
    assert "transition:" in css and ".sc-number-card:hover" in css


def test_upload_box_html_stacks_icon_title_sub_and_button():
    box = upload_box_html()
    assert "sc-drop-icon" in box and "<svg" in box
    assert "Drop your XLSForm here" in box
    assert ".xlsx · stays on your computer" in box
    assert "sc-upload-btn" in box and "Upload a file" in box
    # stacked in that order, one under another
    order = [box.index(part) for part in ("sc-drop-icon", "sc-drop-title", "sc-drop-sub", "sc-upload-btn")]
    assert order == sorted(order)
    assert "Try the sample form" not in box  # the sample button sits outside


def test_whole_upload_box_is_the_drop_area():
    css = page_css("light")
    assert '.st-key-upload-card .st-key-form-upload [data-testid="stFileUploader"]' in css
    assert "position: absolute; inset: 0" in css
    assert "opacity: 0" in css  # Streamlit's own widget look is hidden
    assert ".sc-dragover" in css and "border-color:" in css  # glows on drag/hover
    assert "dragenter" in DRAG_SCRIPT and "dragover" in DRAG_SCRIPT
    assert "sc-dragover" in DRAG_SCRIPT


def test_motion_colour_and_highlighting_rules():
    css = page_css("light")
    assert "animation: sc-bg" in css and "@keyframes sc-bg" in css  # slow gradient shift
    assert "@keyframes sc-fade-in" in css  # fade-in when a step opens
    assert '[class*="st-key-step-content"]' in css
    assert "border-left: 3px solid" in css  # accent edge on the current section
    assert "sc-table tbody tr:hover td" in css  # rows light up on hover
    assert "border-left: 3px solid" in css.split(".sc-table-wrap")[1].split("}")[0]
    underline = css.split(".sc-step-current::after {")[1].split("}")[0]
    assert "height: 2px" in underline and "background:" in underline and "width:" in underline
    assert "prefers-reduced-motion: reduce" in css
    dark = page_css("dark")
    assert "animation: sc-bg" in dark and "prefers-reduced-motion: reduce" in dark
    # both themes carry their own colours for every part
    for key in ("page_bg", "topbar_bg", "card_bg", "text", "accent", "red_text", "orange", "banner_red_bg", "banner_yellow_bg"):
        assert key in PALETTES["light"] and key in PALETTES["dark"]


def test_known_theme_uses_only_that_theme_and_unknown_follows_the_screen():
    dark = page_css("dark")
    assert "#0b0f17" in dark and "#f5f6fa" not in dark
    assert "prefers-color-scheme" not in dark
    light = page_css("light")
    assert "#f5f6fa" in light and "#0b0f17" not in light
    unknown = page_css(None)
    assert "prefers-color-scheme: dark" in unknown
    assert "#f5f6fa" in unknown and "#0b0f17" in unknown


def test_step_links_have_marks_tooltips_and_current_underline():
    bar = top_bar_html(
        2, [None, None, "Check the meaning first", "Load a form first", "Load a form first"]
    )
    assert "✓" in bar  # done step shows a small check
    assert "<svg" in bar  # locked steps show a lock icon
    assert 'title="Check the meaning first"' in bar
    assert 'title="Load a form first"' in bar
    css = page_css("light")
    current = css.split(".sc-step-current {")[1].split("}")[0]
    assert "color:" in current and "font-weight: 700" in current
    underline = css.split(".sc-step-current::after {")[1].split("}")[0]
    assert "height: 2px" in underline and "background:" in underline  # short underline
    assert ".sc-step-done" in css and ".sc-step-locked" in css and ".sc-step-next" in css
    assert "border-radius: 999px" not in css.split(".sc-step {")[1].split("}")[0]  # no pills


def test_top_bar_is_full_width_fixed_64px_with_thin_border():
    css = page_css("light")
    block = css.split(".st-key-topbar {")[1].split("}")[0]
    assert "position: fixed" in block and "left: 0" in block and "right: 0" in block
    assert "height: 64px" in block
    assert "border-bottom: 1px solid" in block
    assert "box-shadow" not in block
    inner = css.split('.st-key-topbar [data-testid="stHorizontalBlock"] {')[1].split("}")[0]
    assert "max-width: 1100px" in inner  # lines up with the page content below
    assert "padding-left: 5rem" in inner and "padding-right: 5rem" in inner
    row = css.split(".sc-topbar-inner {")[1].split("}")[0]
    assert "display: flex" in row and "height: 64px" in row  # one single row
    steps = css.split(".sc-steps {")[1].split("}")[0]
    assert "justify-content: center" in steps  # steps sit in the middle
    for theme in ("light", "dark"):
        topbar = page_css(theme).split(".st-key-topbar {")[1].split("}")[0]
        assert PALETTES[theme]["topbar_bg"] in topbar
        assert PALETTES[theme]["border"] in topbar


def test_upload_box_centres_its_stack_and_sample_button_style():
    css = page_css("light")
    block = css.split(".st-key-upload-card {")[1].split("}")[0]
    assert "align-items: center" in block and "justify-content: center" in block
    assert ".sc-drop-stack" in css
    assert 'class="sc-drop-stack"' in upload_box_html()
    sample = css.split(".st-key-try-sample div.stButton > button {")[1].split("}")[0]
    assert "border: 1.5px solid" in sample and "border-radius: 999px" in sample
    hover = css.split(".st-key-try-sample div.stButton > button:hover {")[1].split("}")[0]
    assert "background:" in hover and "translateY" in hover


def test_faq_cards_have_shadow_rounded_corners_and_accent_hover():
    css = page_css("light")
    block = css.split('.st-key-faq-section [data-testid="stExpander"] details {')[1].split("}")[0]
    assert "box-shadow" in block and "border-radius" in block
    assert "border-left: 3px solid" in block
    hover = css.split('.st-key-faq-section [data-testid="stExpander"] details:hover {')[1].split("}")[0]
    assert "border-left-color" in hover
    hover_bg = css.split('.st-key-faq-section [data-testid="stExpander"] details:hover,')[1].split("}")[0]
    assert "background:" in hover_bg


def test_whole_upload_box_is_covered_by_the_invisible_file_uploader():
    """Regression: the overlay must sit on the uploader's keyed wrapper
    (which stretches over the card), not on the inner uploader that has no
    height of its own — otherwise clicks and drops never reach it."""
    css = page_css("light")
    wrapper = css.split(".st-key-upload-card .st-key-form-upload {")[1].split("}")[0]
    assert "position: absolute" in wrapper and "inset: 0" in wrapper
    assert "z-index: 5" in wrapper and "opacity: 0" in wrapper
    inner = css.split('.st-key-upload-card .st-key-form-upload [data-testid="stFileUploader"] {')[1].split("}")[0]
    assert "width: 100%" in inner and "height: 100%" in inner
    dropzone = css.split('.st-key-upload-card [data-testid="stFileUploaderDropzone"] {')[1].split("}")[0]
    assert "width: 100%" in dropzone and "height: 100%" in dropzone
    button = css.split('.st-key-upload-card [data-testid="stFileUploaderDropzone"] button {')[1].split("}")[0]
    assert "position: absolute" in button and "inset: 0" in button
    assert "width: 100%" in button and "height: 100%" in button


def test_verdict_badges_say_who_said_it():
    from skipcheck.page_style import verdict_badge, verdict_words

    assert verdict_badge("MEANING CHANGED", prefix="AI said: ") == (
        '<span class="sc-badge sc-badge-flipped">AI said: Meaning changed</span>'
    )
    assert "You said: Same meaning" in verdict_badge("SAME MEANING", prefix="You said: ")
    assert verdict_words("NEEDS A PERSON TO DECIDE") == "Needs a person"


def test_expanders_alerts_and_notes_use_our_colours_in_both_themes():
    for theme in ("light", "dark"):
        css = page_css(theme)
        summary = css.split('.stApp div[data-testid="stExpander"] details > summary,')[1].split("}")[0]
        assert "background:" in summary and "color:" in summary and "!important" in summary
        assert 'details[open] > summary' in css
        assert '[data-testid="stAlertContentSuccess"]' in css
        assert '[data-testid="stAlertContentError"]' in css
        assert "color: inherit !important" in css
        assert ".sc-note" in css
    light = page_css("light")
    assert "#dcfce7" in light.split('[data-testid="stAlertContentSuccess"]')[1].split("}")[0]
    assert "#15803d" in light.split('[data-testid="stAlertContentSuccess"]')[1].split("}")[0]
    assert "#4b5563" in light.split(".sc-note")[1].split("}")[0]
    dark = page_css("dark")
    assert "#86efac" in dark.split('[data-testid="stAlertContentSuccess"]')[1].split("}")[0]
    assert "#cbd5e1" in dark.split(".sc-note")[1].split("}")[0]


def test_primary_button_and_pill_icons_have_readable_contrast():
    for theme in ("light", "dark"):
        css = page_css(theme)
        primary = css.split('div.stButton > button[kind="primary"] {')[1].split("}")[0]
        assert "color:" in primary and "!important" in primary
        done_mark = css.split(".sc-step-done .sc-step-mark {")[1].split("}")[0]
        assert "color:" in done_mark
        locked = css.split(".sc-step-locked {")[1].split("}")[0]
        assert "color:" in locked
        quote = css.split(".sc-quote {")[1].split("}")[0]
        assert "color:" in quote
        table_th = css.split(".sc-table th {")[1].split("}")[0]
        assert "color:" in table_th


def test_faq_header_controls_are_a_joined_pill_and_heading_links_are_hidden():
    for theme in ("light", "dark"):
        css = page_css(theme)
        # Streamlit's little link icon next to every heading is hidden
        hide = css.split("#MainMenu")[1].split("}")[0]
        assert '[data-testid="stHeaderActionElements"]' in hide
        assert "display: none" in hide
        joined = "\n".join(css.split(".st-key-faq-controls")[1:])
        assert "justify-content: flex-end" in joined  # lined up with the FAQ cards' right edge
        assert "flex: 0 0 auto" in joined  # halves only as wide as their text
        assert "border-radius: 999px 0 0 999px" in joined
        assert "border-radius: 0 999px 999px 0" in joined
        active = joined.split('button[kind="primary"]')[1].split("}")[0]
        assert "background:" in active and "color:" in active and "font-weight: 700" in active


def test_requests_left_line_and_low_warning_words():
    assert requests_left_text(20) == "Gemini requests left today: about 20 of 20"
    assert requests_left_text(0) == "Gemini requests left today: about 0 of 20"
    assert "Only about 1 Gemini request left today" in low_requests_text(1)
    assert "Only about 3 Gemini requests left today" in low_requests_text(3)
    assert "midnight Pacific time (9 AM Lagos)" in low_requests_text(2)
    assert low_requests_text(0).startswith("No Gemini requests left today")
    for theme in ("light", "dark"):
        assert ".sc-requests-line" in page_css(theme)
