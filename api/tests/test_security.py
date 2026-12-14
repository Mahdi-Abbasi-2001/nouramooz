import pytest
from pydantic import ValidationError

from app.config import Settings

GOOD = "a" * 32


def real(**kw):
    values = {"dev_mode": False, "jwt_secret": GOOD, "bot_secret": GOOD, "dev_otp_code": ""}
    return Settings(_env_file=None, **{**values, **kw})


@pytest.mark.parametrize("bad", [
    {"jwt_secret": ""}, {"jwt_secret": "dev-secret"}, {"jwt_secret": "change-me"},
    {"bot_secret": "dev-bot-secret"}, {"bot_secret": "short"}, {"dev_otp_code": "12345"},
])
def test_a_server_refuses_weak_settings(bad):
    with pytest.raises(ValidationError, match="Unsafe settings"):
        real(**bad)


def test_real_secrets_start_and_dev_mode_fills_defaults():
    assert real().dev_otp_code == ""
    dev = Settings(_env_file=None, dev_mode=True, jwt_secret="", bot_secret="", dev_otp_code="")
    assert (dev.jwt_secret, dev.dev_otp_code) == ("dev-secret", "12345")


def test_a_login_code_dies_after_five_wrong_guesses(client):
    phone = {"phone": "09121111111"}
    client.post("/auth/request-otp", json=phone)
    for _ in range(5):
        assert client.post("/auth/verify", json={**phone, "code": "00000"}).status_code == 401
    assert client.post("/auth/verify", json={**phone, "code": "12345"}).status_code == 401


def test_code_requests_are_limited_outside_dev_mode(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "dev_mode", False)
    codes = [client.post("/auth/request-otp", json={"phone": "09123330000"}).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]


def test_mock_sms_shows_codes_to_students_only(client, fresh_db, monkeypatch):
    from app.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "mock_sms", True)
    student = client.post("/auth/request-otp", json={"phone": "09123334455"}).json()
    assert client.post("/auth/verify", json={"phone": "09123334455", "code": student["code"]}).status_code == 200
    admin = next(iter(s.admin_phone_set))
    assert "code" not in client.post("/auth/request-otp", json={"phone": admin}).json()
    monkeypatch.setattr(s, "new_accounts_per_day", 1)
    code = client.post("/auth/request-otp", json={"phone": "09125556677"}).json()["code"]
    assert client.post("/auth/verify", json={"phone": "09125556677", "code": code}).status_code == 429
    monkeypatch.setattr(s, "mock_sms", False)
    assert "code" not in client.post("/auth/request-otp", json={"phone": "09123334455"}).json()
