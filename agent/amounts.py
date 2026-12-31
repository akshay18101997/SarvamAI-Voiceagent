"""Say an amount the way people in India do, so that Claude doesn't have to."""

THOUSAND = 1000
LAKH = 100 * THOUSAND
CRORE = 100 * LAKH


def in_words(amount: float) -> str:
    """Return an amount to three figures, such as "12 lakh 50 thousand"."""
    rounded = round(float(f"{amount:.3g}"))
    if rounded < LAKH:
        return f"{rounded:,}"
    crore, rest = divmod(rounded, CRORE)
    lakh, rest = divmod(rest, LAKH)
    parts = {"crore": crore, "lakh": lakh, "thousand": rest // THOUSAND}
    return " ".join(f"{count} {name}" for name, count in parts.items() if count)
