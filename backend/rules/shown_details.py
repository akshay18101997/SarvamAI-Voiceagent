"""Whether the details to save are the ones the customer can see."""

from collections.abc import Mapping


def tidy(text: str | None) -> str:
    """Return a detail without the differences nobody would notice."""
    return " ".join((text or "").split()).casefold()


def shown_details_refusal(
    asked: Mapping[str, str | None], shown: Mapping[str, str | None]
) -> str | None:
    """Refuse a name, a mobile or an email that isn't the one on the screen.

    The customer may have typed a correction that Lakshmi hasn't heard about.
    """
    if all(tidy(text) == tidy(shown[name]) for name, text in asked.items()):
        return None
    return (
        "The details on your screen are different: "
        f"{', '.join(text for text in shown.values() if text)}. "
        "Please tell me whether those are right before I save anything."
    )
