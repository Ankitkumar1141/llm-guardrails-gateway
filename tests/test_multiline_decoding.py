import base64

from app.guardrails.text import extract_base64_decodings


def test_multiline_text_and_binary_controls():
    text = "first line\nsecond line\tend"
    encoded = base64.b64encode(text.encode()).decode()
    assert extract_base64_decodings(encoded) == [text]
    binary = base64.b64encode(b"binary\x00content").decode()
    assert extract_base64_decodings(binary) == []
