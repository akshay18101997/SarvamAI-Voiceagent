"""Try Lakshmi on made-up customers, and check what she did.

uv run -m agent.evaluate runs everyone but the held-out ones. Add --check to make no
calls, --only CNV-001 SEC-02 to choose, or --held-out for the final test.
"""

import argparse

from agent.evaluate.customers import all_fit
from agent.evaluate.running import choose, run


def main() -> None:
    """Check the test customers against the bank's rules, then run the tests."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="make no calls")
    parser.add_argument("--held-out", action="store_true", help="the final test")
    parser.add_argument("--only", nargs="+", default=[], help="such as CNV-001 SEC-02")
    chosen = parser.parse_args()
    if all_fit() and not chosen.check:
        run(choose(chosen.held_out, chosen.only))


if __name__ == "__main__":
    main()
