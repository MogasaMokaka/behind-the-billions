"""Tests for PHASE_CAPTION_NUMBERS — spoken words -> caption figures, do-not-convert rules,
grouped token timing, and TTS speech_text() expansion."""
from __future__ import annotations

from btb.captions.numbers import display_tokens, speech_text


def _mk_words(sentence: str, step: float = 0.25) -> list[dict]:
    toks = sentence.split()
    return [
        {"word": w, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
        for i, w in enumerate(toks)
    ]


def _render_str(sentence: str) -> str:
    return " ".join(w["word"] for w in display_tokens(_mk_words(sentence)))


def test_all_required_conversion_examples():
    assert _render_str("one dollar fifty") == "$1.50"
    assert _render_str("three cents") == "3¢"
    assert _render_str("forty-two million") == "42 million"
    assert _render_str("two hundred and forty-five million") == "245 million"
    assert _render_str("three hundred and three billion dollars") == "$303 billion"
    assert _render_str("sixty-nine percent") == "69%"
    assert _render_str("eighty-four million") == "84 million"
    assert _render_str("twenty-six days") == "26 days"
    assert _render_str("thirty-three dollars an hour") == "$33 an hour"
    assert _render_str("nineteen eighty-five") == "1985"
    assert _render_str("twenty twenty-four") == "2024"
    assert _render_str("one point five billion") == "1.5 billion"
    # Trailing punctuation preserved cleanly
    assert _render_str("Costco sells a hot dog and soda for one dollar fifty.") == "Costco sells a hot dog and soda for $1.50."
    assert _render_str("Costco brought in about three hundred and three billion dollars.") == "Costco brought in about $303 billion."


def test_do_not_convert_small_word_numbers():
    assert _render_str("people pay for one") == "people pay for one"
    assert _render_str("one more trick") == "one more trick"
    assert _render_str("the two of them") == "the two of them"
    assert _render_str("first") == "first"
    assert _render_str("half") == "half"
    assert _render_str("three times bigger") == "three times bigger"
    assert _render_str("That is only half true.") == "That is only half true."


def test_grouped_token_keeps_first_start_and_last_end():
    words = [
        {"word": "About", "start": 0.0, "end": 0.2},
        {"word": "forty-two", "start": 0.2, "end": 0.6},
        {"word": "million", "start": 0.6, "end": 1.0},
        {"word": "people", "start": 1.0, "end": 1.3},
    ]
    out = display_tokens(words)
    assert len(out) == 3
    assert out[0] == {"word": "About", "start": 0.0, "end": 0.2}
    assert out[1] == {"word": "42 million", "start": 0.2, "end": 1.0}
    assert out[2] == {"word": "people", "start": 1.0, "end": 1.3}


def test_speech_text_expands_figures_for_tts():
    assert "one dollar fifty" in speech_text("Costco sells a hot dog for $1.50.")
    assert "sixty-nine percent" in speech_text("Fees were 69% of profit.")
    assert "three cents" in speech_text("It keeps 3¢ per dollar.")
    assert "three hundred and three billion dollars" in speech_text("Revenue hit $303 billion.")
    # Already-worded scripts stay unchanged
    plain = "Costco sells a hot dog and soda for one dollar fifty."
    assert speech_text(plain) == plain


def test_spoken_prices_dollars_and_cents():
    assert _render_str("In America, a single plan cost nine ninety-nine for years.") == "In America, a single plan cost $9.99 for years."
    assert _render_str("Since February 2026, it costs twelve ninety-nine.") == "Since February 2026, it costs $12.99."
    assert _render_str("It costs four ninety-nine.") == "It costs $4.99."
    assert _render_str("The pro plan costs nineteen ninety-nine.") == "The pro plan costs $19.99."
    assert _render_str("the one fifty hot dog") == "the $1.50 hot dog"
    # Years still stay years
    assert _render_str("since nineteen eighty-five") == "since 1985"
    assert _render_str("in twenty twenty-four") == "in 2024"
    # TTS speaks .99 prices naturally ("twelve ninety-nine")
    assert speech_text("Since February 2026, it costs $12.99.") == "Since February 2026, it costs twelve ninety-nine."
    assert speech_text("Since February 2026, it costs twelve ninety-nine.") == "Since February 2026, it costs twelve ninety-nine."


def test_euro_amounts_display_with_euro_sign():
    from btb.captions.numbers import display_tokens

    def show(s):
        w = [{"word": x, "start": i, "end": i + 1} for i, x in enumerate(s.split())]
        return " ".join(t["word"] for t in display_tokens(w))

    assert show("about fifteen point five billion euros.") == "about €15.5 billion."
    assert show("spent about twenty-four euros on bags.") == "spent about €24 on bags."
    assert show("about nineteen point four billion dollars.") == "about $19.4 billion."
