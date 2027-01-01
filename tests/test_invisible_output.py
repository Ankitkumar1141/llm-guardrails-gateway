from app.guardrails.output import check_output


def test_invisible_reply():
    assert check_output(" \u200b\ufeff\n")["category"] == "EMPTY_OUTPUT"
    assert check_output("Hi\u200b")["allowed"]
