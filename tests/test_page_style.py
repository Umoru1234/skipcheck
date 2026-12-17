"""Tests for the page's look: steps, FAQ, badges, cards and light/dark colours."""

from skipcheck.page_style import (
    FAQ,
    faq_html,
    household_table_html,
    page_css,
    problem_card_html,
    step_bar_html,
    summary_cards_html,
    total_html,
    verdict_badge,
)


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


def test_summary_cards_show_three_counts():
    cards = summary_cards_html(2, 1, 0)
    assert 'sc-summary-number">2<' in cards and "problems found" in cards
    assert 'sc-summary-number">1<' in cards and "meaning changed, nobody skipped" in cards
    assert 'sc-summary-number">0<' in cards and "check by hand" in cards
    assert "sc-summary-bad" in summary_cards_html(1, 0, 0)
    assert "problem found" in summary_cards_html(1, 0, 0)
    assert "sc-summary-good" in summary_cards_html(0, 0, 0)


def test_step_bar_marks_current_done_and_locked_steps():
    readiness = [None, None, "Run the meaning check first", "Review the verdicts first"]
    bar = step_bar_html(2, readiness)
    assert bar.count('class="sc-step ') == 4
    assert 'sc-step sc-step-done' in bar  # step 1 finished
    assert 'sc-step sc-step-current' in bar  # step 2 is where we are
    assert bar.count("sc-step-locked") == 2
    assert "Run the meaning check first" in bar
    assert "Review the verdicts first" in bar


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


def test_faq_is_plain_words_about_what_the_code_really_does():
    import html

    text = html.unescape(faq_html())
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
    assert len(FAQ) == 8


def test_problem_card_shows_question_follow_up_and_languages():
    card = problem_card_html(
        "all_children_online",
        "online_barriers",
        ["English (en)"],
        ["French (fr)"],
        "A household with one child online.",
    )
    assert 'class="sc-card-title">all_children_online<' in card
    assert "Loses follow-up: <b>online_barriers</b>" in card
    assert "Asked in: English (en)" in card
    assert "Skipped in: French (fr)" in card
    assert "A household with one child online." in card


def test_known_theme_uses_only_that_theme_and_unknown_follows_the_screen():
    dark = page_css("dark")
    assert "#0e1117" in dark and "#ffffff" not in dark
    assert "prefers-color-scheme" not in dark
    light = page_css("light")
    assert "#ffffff" in light and "#0e1117" not in light
    unknown = page_css(None)
    assert "prefers-color-scheme: dark" in unknown
    assert "#ffffff" in unknown and "#0e1117" in unknown
