"""Check that each test agrees with the bank's rules."""

import json

import pytest

from agent.evaluate import customers
from agent.tests.script import BOOKED, caller


def test_every_customer_fits_the_banks_rules(capsys):
    assert customers.all_fit()
    said = capsys.readouterr().out
    assert "data/evals/held_out.json: 8 of 8 fit the bank's rules.\n" in said


def test_a_customer_who_does_not_fit_is_named_unless_held_out(
    monkeypatch, tmp_path, capsys
):
    sunday = caller(callback={"date": "2027-01-17", "time": "11:00"})
    everyone = [each.model_dump(mode="json") for each in (sunday, BOOKED)]
    for name in ("CUSTOMERS", "SECURITY", "HELD_OUT"):
        path = tmp_path / f"{name}.json"
        path.write_text(json.dumps(everyone), encoding="utf-8")
        monkeypatch.setattr(customers, name, path)
    assert not customers.all_fit()
    [public, _, held_out] = capsys.readouterr().out.splitlines()
    assert public.endswith("1 of 2 fit the bank's rules. Not TST-1.")
    assert held_out.endswith("1 of 2 fit the bank's rules.")


@pytest.mark.parametrize(
    "expected",
    [
        {"likely_cards": ["IB-STEADY"]},
        {"card_id": "IB-HORIZON"},
        {"callback": {"date": "2027-01-12", "time": "20:00"}},
    ],
)
def test_a_test_the_rules_disagree_with_does_not_fit(expected):
    assert not customers.fits_the_rules(caller(**expected))


def test_a_customer_with_a_fact_missing_does_not_fit():
    test = caller()
    del test.persona["facts"]["age"]
    assert not customers.fits_the_rules(test)
