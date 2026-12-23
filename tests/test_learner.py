"""Learning where a sender writes the value."""

from __future__ import annotations

from custom_components.vigimail import learner


def _phone_bill(line: str, amount: str, day: str) -> str:
    return (
        f"Your line\n{line}\nAll done.\nYour new bill for line {line} is here, Alex.\n"
        f"How much?\nThe amount is {amount}€. It will be taken on {day}.\nYour bill is online"
    )


def _statement(amount: str, number: str) -> str:
    return (
        f"Hi Alex,\nYour May statement\nInvoice #{number}\nSubtotal $10.00\nTax $1.00\n"
        f"Total due: ${amount}\nThanks"
    )


def test_two_emails_are_enough() -> None:
    first = _phone_bill("0100000001", "0,99", "21/12/2026")
    second = _phone_bill("0900000002", "23,99", "28/12/2026")
    rule = learner.learn(
        learner.make_sample(first, "0100000001", 0.99, "EUR"),
        learner.make_sample(second, "0900000002", 23.99, "EUR"),
        second,
        23.99,
    )
    assert rule
    assert "Alex" not in str(rule)

    found = learner.apply(rule, _phone_bill("0100000001", "19,99", "21/01/2027"))
    assert found == learner.Learned("0100000001", "19,99", 19.99, "EUR")
    assert learner.apply(rule, _phone_bill("0900000002", "1 023,99", "28/02/2027")).value == 1023.99

    # Another template, or two candidates: hand it back to the AI
    renamed = _phone_bill("0100000001", "5,00", "21/01/2027").replace("amount is", "bill comes to")
    assert learner.apply(rule, renamed) is None
    doubled = _phone_bill("0100000001", "5,00", "21/01/2027") + (
        "\nThe amount is 9,00€. It will be taken on 22/01/2027."
    )
    assert learner.apply(rule, doubled) is None


def test_english_amounts() -> None:
    first, second = _statement("84.12", "A-1001"), _statement("1,120.40", "A-1002")
    rule = learner.learn(
        learner.make_sample(first, "Total due", 84.12, "USD"),
        learner.make_sample(second, "Total due", 1120.4, "USD"),
        second,
        1120.4,
    )
    assert learner.apply(rule, _statement("99.00", "B-77")).value == 99


def test_a_number_that_shows_up_twice() -> None:
    first, second = (
        "Order 12 of 12/12/2026. Total 12 €",
        "Order 15 of 15/01/2027. Total 15 €",
    )
    rule = learner.learn(
        learner.make_sample(first, "", 12, "EUR"),
        learner.make_sample(second, "", 15, "EUR"),
        second,
        15,
    )
    assert learner.apply(rule, "Order 16 of 16/02/2027. Total 18 €").value == 18


def test_nothing_to_learn() -> None:
    assert learner.make_sample("No amount here", "Total", 12, "EUR") is None
    one = learner.make_sample("Total 12 €", "Total", 12, "EUR")
    other = learner.make_sample("Total $12", "Total", 12, "USD")
    assert learner.learn(one, other, "Total $12", 12) is None


def test_template() -> None:
    december = learner.template_key("a@b.example", "Your bill of 12 December 2026")
    assert december == learner.template_key("A@b.example", "Your bill of 3 January 2027")
    assert december != learner.template_key("a@b.example", "Your survey of 3 January 2027")


def test_another_currency_goes_back_to_the_ai() -> None:
    first, second = "Total due 12 €", "Total due 15€"
    rule = learner.learn(
        learner.make_sample(first, "Total", 12, "EUR"),
        learner.make_sample(second, "Total", 15, "EUR"),
        second,
        15,
    )
    assert learner.apply(rule, "Total due 18 €").value == 18
    assert learner.apply(rule, "Total due 18 USD") is None
