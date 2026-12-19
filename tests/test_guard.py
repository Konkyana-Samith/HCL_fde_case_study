from app.guard import RateLimiter, mask_pii


def test_mask_email_and_phone():
    masked = mask_pii("reset for ravi@acme.com, call +91 98765 43210")
    assert "ravi@acme.com" not in masked and "98765" not in masked
    assert "[email]" in masked and "[phone]" in masked


def test_plain_question_unchanged():
    assert mask_pii("How do I export 10,000 rows?") == "How do I export 10,000 rows?"


def test_rate_limiter_blocks_after_capacity():
    limiter = RateLimiter(per_minute=3)
    assert [limiter.check("1.2.3.4") for _ in range(3)] == [0.0, 0.0, 0.0]
    assert limiter.check("1.2.3.4") > 0
    assert limiter.check("5.6.7.8") == 0.0
