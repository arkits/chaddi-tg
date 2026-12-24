from src.bot.handlers import jyotish


def test_encounter_does_not_change_the_word_lists():
    """Good and bad words used to be appended to the neutral list on every call."""
    before = list(jyotish.neutral_discussions)

    for mood in ("good", "bad"):
        jyotish.encounter_s(mood)

    assert jyotish.neutral_discussions == before
