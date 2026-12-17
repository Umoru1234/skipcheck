"""Tests for the page's look: badges, cards and light/dark colours."""

from skipcheck.page_style import page_css, problem_card_html, total_html, verdict_badge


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
    assert "#1e2230" in dark and "#ffffff" not in dark
    assert "prefers-color-scheme" not in dark
    light = page_css("light")
    assert "#ffffff" in light and "#1e2230" not in light
    unknown = page_css(None)
    assert "prefers-color-scheme: dark" in unknown
    assert "#ffffff" in unknown and "#1e2230" in unknown
