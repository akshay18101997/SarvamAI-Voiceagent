"""Whether the details to save are the ones the customer can see."""

from collections.abc import Mapping


def tidy(text: str | None) -> str:
    """Return a detail without the differences nobody would notice."""
    return " ".join((text or "").split()).casefold()


def same_details(
    ones: Mapping[str, str | None], others: Mapping[str, str | None]
) -> bool:
    """Return whether each of these details is the same as the other one."""
    return all(tidy(text) == tidy(others[name]) for name, text in ones.items())


def shown_details_refusal(
    asked: Mapping[str, str | None], shown: Mapping[str, str | None]
) -> str | None:
    """Refuse a name, a mobile or an email that isn't the one on the screen.

    The customer may have typed a correction that Lakshmi hasn't heard about.
    """
    if same_details(asked, shown):
        return None
    if same_details({name: asked[name] for name in asked if shown[name]}, shown):
        return (
            "Your email isn't on your screen yet. "
            "I'll put it there now, so please check it."
        )
    return (
        "The details on your screen are different: "
        f"{', '.join(text for text in shown.values() if text)}. "
        "Please tell me whether those are right before I save anything."
    )
