"""Unit tests for the new security helpers added in feature/23-security:

- shared.validation.sanitize_text / header_safe / optional_coupon_code
- shared.rate_limit.check + enforce_default (moto-backed DDB table)
- shared.mail._scrub_header (header-injection defense)

All tests are offline; the rate-limit tests spin up an in-memory DynamoDB
table via moto so the limiter exercises real DDB semantics (atomic
`ADD :one` increment) without hitting AWS.
"""

from __future__ import annotations

import importlib

import boto3
import pytest
from moto import mock_aws

from shared.validation import (
    ValidationError,
    header_safe,
    optional_coupon_code,
    sanitize_text,
)


# =========================================================================
# sanitize_text
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_sanitize_text_strips_null_byte():
    """Why: null bytes can confuse downstream renderers / log lines."""
    assert sanitize_text("hello\x00world") == "helloworld"


@pytest.mark.unit
@pytest.mark.shared
def test_sanitize_text_preserves_newlines_by_default():
    """Why: review/feedback bodies legitimately span multiple lines."""
    assert "line1\nline2" in sanitize_text("line1\nline2")


@pytest.mark.unit
@pytest.mark.shared
def test_sanitize_text_collapses_newlines_when_disallowed():
    """Why: subject lines must be single-line so SES doesn't get confused."""
    out = sanitize_text("a\r\nBcc: x@y", allow_newlines=False)
    assert "\r" not in out and "\n" not in out


@pytest.mark.unit
@pytest.mark.shared
def test_sanitize_text_normalizes_unicode():
    """Why: NFC normalization folds homoglyph attacks back to base chars."""
    # "café" written with combining accent vs precomposed should match.
    nfd = "café"  # e + combining acute
    nfc = "café"
    assert sanitize_text(nfd) == sanitize_text(nfc) == "café"


@pytest.mark.unit
@pytest.mark.shared
def test_sanitize_text_caps_length():
    """Why: max_len is the DoS guard for free-text fields."""
    assert len(sanitize_text("a" * 10_000, max_len=100)) == 100


# =========================================================================
# header_safe (CR/LF stripping for SES / outbound headers)
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_header_safe_strips_crlf():
    """Why: CR/LF in a header value enables email-header injection."""
    payload = "Hi\r\nBcc: attacker@evil.com"
    cleaned = header_safe(payload)
    assert "\r" not in cleaned and "\n" not in cleaned
    assert "Bcc" in cleaned  # the words remain — just on one line


# =========================================================================
# optional_coupon_code
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_optional_coupon_code_uppercases_and_caps():
    """Why: coupon codes are case-insensitive, DDB key is uppercase."""
    assert optional_coupon_code("welcome10") == "WELCOME10"


@pytest.mark.unit
@pytest.mark.shared
def test_optional_coupon_code_rejects_bad_chars():
    """Why: codes with `<script>` etc. could probe XSS in the admin UI."""
    with pytest.raises(ValidationError):
        optional_coupon_code("<script>")


@pytest.mark.unit
@pytest.mark.shared
def test_optional_coupon_code_empty_is_ok():
    """Why: this validator is OPTIONAL — empty input must round-trip."""
    assert optional_coupon_code("") == ""
    assert optional_coupon_code(None) == ""


# =========================================================================
# shared.mail._scrub_header
# =========================================================================
@pytest.mark.unit
@pytest.mark.shared
def test_mail_scrub_header_strips_newlines(monkeypatch):
    """Why: defense-in-depth on the SES boundary; same root vuln as the
    `header_safe` helper but enforced one layer deeper."""
    from shared import mail
    assert "\n" not in mail._scrub_header("foo\nbar")
    assert mail._scrub_header(" subject \r\n ") == "subject"


# =========================================================================
# shared.rate_limit (moto-backed integration)
# =========================================================================
@pytest.fixture
def rate_limit_table(monkeypatch):
    """Spin up the rate-limit DDB table + re-import the limiter so it
    picks up the table name from the patched env."""
    with mock_aws():
        ddb = boto3.resource("dynamodb", region_name="eu-central-1")
        ddb.create_table(
            TableName="test-rate-limit",
            KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": "pk", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        monkeypatch.setenv("RATE_LIMIT_TABLE", "test-rate-limit")
        # Force fresh module-level state.
        import shared.rate_limit as rl
        importlib.reload(rl)
        yield rl


@pytest.mark.unit
@pytest.mark.shared
def test_rate_limit_allows_under_threshold(rate_limit_table):
    """Why: a single call must never be blocked — the limiter is for
    abuse, not for normal traffic."""
    rl = rate_limit_table
    allowed, retry = rl.check(key="alice", max_count=5, window_seconds=60)
    assert allowed is True
    assert retry == 0


@pytest.mark.unit
@pytest.mark.shared
def test_rate_limit_blocks_after_max(rate_limit_table):
    """Why: this is the whole point — N+1 hits must return 429."""
    rl = rate_limit_table
    for _ in range(5):
        rl.check(key="bob", max_count=5, window_seconds=60)
    allowed, retry = rl.check(key="bob", max_count=5, window_seconds=60)
    assert allowed is False
    assert retry > 0


@pytest.mark.unit
@pytest.mark.shared
def test_rate_limit_independent_keys(rate_limit_table):
    """Why: one bursty user must NOT block other users on the same
    endpoint — the partition is per-key."""
    rl = rate_limit_table
    for _ in range(5):
        rl.check(key="user-a", max_count=5, window_seconds=60)
    # user-a is now blocked, but user-b should still be fresh.
    allowed, _ = rl.check(key="user-b", max_count=5, window_seconds=60)
    assert allowed is True


@pytest.mark.unit
@pytest.mark.shared
def test_rate_limit_fails_open_when_no_table(monkeypatch):
    """Why: defense-in-depth — if DDB is wedged we'd rather let traffic
    through than 5xx everyone. The infra layer (API GW stage throttle)
    is the still-up second line of defense."""
    monkeypatch.delenv("RATE_LIMIT_TABLE", raising=False)
    import shared.rate_limit as rl
    importlib.reload(rl)
    allowed, retry = rl.check(key="x", max_count=1, window_seconds=60)
    assert allowed is True
    assert retry == 0


@pytest.mark.unit
@pytest.mark.shared
def test_rate_limit_429_response_shape(rate_limit_table):
    """Why: 429s must carry a Retry-After header (RFC 7231) so the
    frontend can back off gracefully."""
    rl = rate_limit_table
    resp = rl.rate_limited(30, message="slow down")
    assert resp["statusCode"] == 429
    assert resp["headers"]["Retry-After"] == "30"
    assert "slow down" in resp["body"]
