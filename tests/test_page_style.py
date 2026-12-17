"""Tests for the page's look: hero, steps, FAQ, badges, cards and colours."""

import html

from skipcheck.page_style import (
    FAQ,
    footer_html,
    hero_html,
    household_table_html,
    nobody_skipped_card_html,
    page_css,
    problem_card_html,
    step_bar_html,
    summary_cards_html,
    total_html,
    upload_card_html,
    verdict_badge,
)


def test_hero_has_title_tagline_short_line_and_three_how_cards():
    hero = hero_html()
    assert 'class="sc-hero"' in hero
    assert '<h1 class="sc-hero-title">SkipCheck</h1>' in hero
    assert "Catch translated yes/no questions that send households down the wrong path." in hero
    assert "sc-hero-sub" in hero
    assert hero.count('class="sc-how-card"') == 3
    for title in ("Upload your form", "AI compares each language", "See who gets skipped"):
        assert title in hero
    assert "<svg" in hero  # simple icons


def test_upload_card_has_heading_and_accepted_types():
    card = upload_card_html()
    assert "Drop your XLSForm here" in card
    assert ".xlsx" in card
    assert "ODK or KoboToolbox" in card
    assert "<svg" in card


def test_badges_use_the_right_colour_and_words():
    assert 'sc-badge-changed">Meaning changed<' in verdict_badge("MEANING CHANGED")
    assert 'sc-badge-same">Same meaning<' in verdict_badge("SAME MEANING")
    assert 'sc-badge-person">Needs a person<' in verdict_badge("NEEDS A PERSON TO DECIDE")


def test_total_is_a_big_number_with_singular_and_plural():
    one = total_html(1)
    assert 'sc-total-number">1<' in one
    assert "problem found<" in one and "problems found" not in one
    three = total_html(3)
    assert 'sc-total-number">3<' in three and "problems found" in three
    assert "sc-total-good" in total_html(0)


def test_summary_cards_are_big_coloured_numbers():
    cards = summary_cards_html(2, 1, 0)
    assert 'sc-summary-number">2<' in cards and "problems found" in cards
    assert 'sc-summary-number">1<' in cards and "meaning changed, nobody skipped" in cards
    assert 'sc-summary-number">0<' in cards and "check by hand" in cards
    assert "sc-summary-bad" in summary_cards_html(1, 0, 0)
    assert "problem found" in summary_cards_html(1, 0, 0)
    assert "sc-summary-good" in summary_cards_html(0, 0, 0)
    assert "sc-summary-warn" in summary_cards_html(0, 1, 0)
    assert "sc-summary-info" in summary_cards_html(0, 0, 1)


def test_step_bar_is_circles_with_connecting_lines_marking_done_current_locked():
    readiness = [None, None, "Run the meaning check first", "Review the verdicts first"]
    bar = step_bar_html(2, readiness)
    assert 'class="sc-steps"' in bar
    assert bar.count('class="sc-step ') == 4
    assert "sc-step-done" in bar  # step 1 finished
    assert "sc-step-current" in bar  # step 2 is where we are
    assert bar.count("sc-step-locked") == 2
    assert "Run the meaning check first" in bar
    assert "Review the verdicts first" in bar
    assert "✓" in bar
    css = page_css("light")
    assert ".sc-step:not(:last-child)::after" in css  # connecting lines


def test_household_table_has_one_column_per_language_and_red_skipped():
    rows = [
        {
            "question": "all_children_online",
            "household": "A household with one child online.",
            "follow_up": "online_barriers",
            "status": {"English (en)": "asked", "French (fr)": "skipped"},
        }
    ]
    table = household_table_html(["English (en)", "French (fr)"], rows)
    assert "<th>English (en)</th><th>French (fr)</th>" in table
    assert 'class="sc-cell-asked">asked<' in table
    assert 'class="sc-cell-skipped">skipped<' in table
    assert "online_barriers" in table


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


def test_problem_cards_have_coloured_left_edges_by_kind():
    flip = problem_card_html(
        "all_children_online", "online_barriers", ["English (en)"], ["French (fr)"],
        "A household with one child online.", kind="flip",
    )
    assert 'class="sc-card sc-card-flip"' in flip
    assert 'class="sc-card-title">all_children_online<' in flip
    assert "Loses follow-up: <b>online_barriers</b>" in flip
    assert "Asked in: English (en)" in flip
    assert "Skipped in: French (fr)" in flip
    label = problem_card_html("has_electricity", "light_source", ["English (en)"], ["French (fr)"], kind="label")
    assert 'class="sc-card sc-card-label"' in label
    noskip = nobody_skipped_card_html("owns_bicycle")
    assert 'class="sc-card sc-card-noskip"' in noskip
    assert "owns_bicycle" in noskip
    assert "no household is skipped" in noskip
    css = page_css("light")
    assert ".sc-card-flip" in css and ".sc-card-label" in css and ".sc-card-noskip" in css


def test_footer_is_simple_and_mentions_the_form_is_never_changed():
    footer = footer_html()
    assert "sc-footer" in footer
    assert "never changed" in footer


def test_look_hides_streamlit_chrome_uses_inter_and_one_accent():
    css = page_css("light")
    assert "#MainMenu" in css and "footer" in css and 'header[data-testid="stHeader"]' in css
    assert "fonts.googleapis.com/css2?family=Inter" in css
    assert "max-width: 1100px" in css
    assert "linear-gradient" in css  # soft hero gradient
    assert "border: 2px dashed" in css  # upload card
    assert "transition:" in css  # hover effects
    assert ".sc-card:hover" in css and "div.stButton > button:hover" in css


def test_known_theme_uses_only_that_theme_and_unknown_follows_the_screen():
    dark = page_css("dark")
    assert "#0b0f17" in dark and "#ffffff" not in dark
    assert "prefers-color-scheme" not in dark
    light = page_css("light")
    assert "#ffffff" in light and "#0b0f17" not in light
    unknown = page_css(None)
    assert "prefers-color-scheme: dark" in unknown
    assert "#ffffff" in unknown and "#0b0f17" in unknown
