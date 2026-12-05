import pytest

from app.redaction import Redactor, find_sensitive, placeholder


@pytest.mark.ac("AC-3.1")
@pytest.mark.parametrize(
    ("text", "secret", "kind"),
    [
        ("contact it.ops@harborview-dental.example today", "it.ops@harborview-dental.example", "EMAIL"),
        ("gateway at 203.0.113.24 on 443", "203.0.113.24", "IP"),
        ("rdg-admin password: Tide!Pool-2291 (rotate)", "Tide!Pool-2291", "SECRET"),
        ("login frontdesk4 password=Molar#Clinic4", "Molar#Clinic4", "SECRET"),
        ("API token=kf_live_8Hq2Lw9Zr4Tx. Partner", "kf_live_8Hq2Lw9Zr4Tx", "SECRET"),
        ("api_key: sk-test-123456", "sk-test-123456", "SECRET"),
        ("key AKIAABCDEFGHIJKLMNOP in a script", "AKIAABCDEFGHIJKLMNOP", "SECRET"),
        ("Authorization: Bearer abcdefghijklmnop1234", "abcdefghijklmnop1234", "SECRET"),
    ],
)
def test_sensitive_values_are_replaced(text, secret, kind):
    redactor = Redactor()
    out = redactor.text(text)
    assert secret not in out
    assert placeholder(kind, secret) in out
    assert redactor.count == 1
    assert find_sensitive(out) == []


@pytest.mark.ac("AC-3.1")
def test_private_keys_and_nested_data_are_redacted():
    key = "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----"
    data = {"notes": [f"key: {key}", "owner a@b.example"], "count": 3}
    out = Redactor().data(data)
    assert "BEGIN" not in str(out) and "a@b.example" not in str(out)
    assert out["count"] == 3


@pytest.mark.ac("AC-3.2")
def test_placeholders_are_stable_and_redaction_is_idempotent():
    text = "owner it@kestrel-freight.example, backup it@kestrel-freight.example, token=abc123"
    first = Redactor().text(text)
    assert first == Redactor().text(text)
    assert first.count(placeholder("EMAIL", "it@kestrel-freight.example")) == 2
    again = Redactor()
    assert again.text(first) == first
    assert again.count == 0


@pytest.mark.ac("AC-3.3")
@pytest.mark.parametrize(
    "text", ["Chrome 156.0.7778.140", "SQL Server 15.0.4455.2", "nginx 1.24.0-2ubuntu7.6", "build 20348.4529"]
)
def test_version_numbers_are_not_ip_addresses(text):
    assert Redactor().text(text) == text
    assert find_sensitive(text) == []


def test_plain_words_are_not_secrets():
    text = "Keep the Print Spooler disabled; rotate passwords monthly; the token service restarts."
    assert Redactor().text(text) == text
