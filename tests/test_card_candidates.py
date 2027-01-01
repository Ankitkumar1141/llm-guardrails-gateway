from app.guardrails.output import check_output


def test_order_number_before_test_card():
    order = "Order 1234567890123"
    assert check_output(order)["allowed"]
    result = check_output(order + ", card 4111 1111 1111 1111")
    assert result["category"] == "PII_CREDIT_CARD"
