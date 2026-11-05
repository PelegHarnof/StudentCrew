import json
import sqlite3
import time

import pytest

from student_crew import quota


def credits(**extra):
    return {"usageBreakdownList": [{"resourceType": "CREDIT", "currentUsageWithPrecision": 24.5,
        "usageLimitWithPrecision": 100, "currentOveragesWithPrecision": 0, **extra}], "nextDateReset": 2000000000}


def usage(fraction=0.4, **extra):
    return {"status": "SUCCESS", "num_turns": 0, "command": {"name": "usage", "data": {"groups": [
        {"name": "Gemini Models", "buckets": [{"id": "a", "window": "5h", "remaining_fraction": fraction,
                                                  "reset_time": "2033-05-18T03:33:20Z", **extra}]}]}}}


def test_kiro_preserves_precision_and_subtracts_overage():
    assert quota.parse_kiro(credits())[0]["remaining"] == 75.5
    assert quota.parse_kiro(credits(currentOveragesWithPrecision=4.5))[0]["remaining"] == 80


@pytest.mark.parametrize("change", [{"bonuses": [{}]}, {"currentUsageWithPrecision": -1},
    {"usageLimitWithPrecision": 0}, {"currentOveragesWithPrecision": 30}, {"currentUsageWithPrecision": float("nan")},
    {"nextDateReset": None}, {"currentUsageWithPrecision": 200}])
def test_kiro_does_not_invent_balances(change):
    with pytest.raises(quota.QuotaError):
        quota.parse_kiro(credits(**change))


def test_agy_accepts_nested_fraction_but_ignores_invalid_disabled_buckets():
    assert quota.parse_agy(usage())[0]["remaining_fraction"] == 0.4
    assert quota.parse_agy(usage(None, remaining={"case": "remainingFraction", "value": 0.2}))[0]["remaining_fraction"] == 0.2
    for data in [usage(float("nan")), usage(2), usage(True), usage(disabled=True), usage(reset_time="unknown")]:
        with pytest.raises(quota.QuotaError):
            quota.parse_agy(data)
    data = usage(); data["num_turns"] = 1
    with pytest.raises(quota.QuotaError):
        quota.parse_agy(data)


def test_exhaustion_requires_matching_live_scope():
    result = {"provider": "agy", "status": "known", "windows": quota.parse_agy(usage(0))}
    assert quota.exhausted(result, "Gemini Models", now=1900000000)
    assert not quota.exhausted(result, "Other", now=1900000000)
    assert not quota.exhausted(result, now=1900000000)
    assert not quota.exhausted(result, "Gemini Models", now=2100000000)
    result["status"] = "unknown"
    assert not quota.exhausted(result, "Gemini Models", now=1900000000)


def test_cache_stores_only_normalized_balances_and_masks_errors(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(quota, "fetch_agy", lambda: calls.append(1) or quota.parse_agy(usage()))
    assert quota.read("agy", tmp_path)["status"] == "known"
    quota.read("agy", tmp_path)
    assert len(calls) == 1
    def fail():
        raise RuntimeError("Bearer secret-token somebody@example.com")
    monkeypatch.setattr(quota, "fetch_agy", fail)
    result = quota.read("agy", tmp_path, refresh=True)
    assert result["status"] == "unknown" and "secret" not in json.dumps(result)
    assert "secret" not in (tmp_path / "quota-agy.json").read_text()


def test_kiro_reads_database_read_only_and_sends_token_only_to_allowlisted_endpoint(tmp_path, monkeypatch):
    db = tmp_path / "data.sqlite3"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE auth_kv (key TEXT, value TEXT)")
        c.execute("CREATE TABLE state (key TEXT, value TEXT)")
        c.execute("INSERT INTO auth_kv VALUES (?,?)", ("kirocli:odic:token", json.dumps({"access_token": "private-token"})))
        c.execute("INSERT INTO state VALUES (?,?)", ("api.codewhisperer.profile", json.dumps({"arn": "arn:aws:codewhisperer:us-east-1:123:profile/test"})))
    before = db.read_bytes()
    monkeypatch.setenv("KIRO_DATA_DIR", str(tmp_path))
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size): return json.dumps(credits()).encode()
    class Opener:
        def open(self, request, timeout):
            assert request.full_url == "https://codewhisperer.us-east-1.amazonaws.com/"
            assert request.get_header("Authorization") == "Bearer private-token"
            return Response()
    monkeypatch.setattr(quota, "build_opener", lambda *a: Opener())
    assert quota.fetch_kiro()[0]["remaining"] == 75.5
    assert db.read_bytes() == before
    with sqlite3.connect(db) as c:
        c.execute("UPDATE state SET value=?", (json.dumps({"arn": "arn:aws:codewhisperer:attacker:123:profile/test"}),))
    with pytest.raises(quota.QuotaError, match="region"):
        quota.fetch_kiro()


def test_authenticated_redirect_is_never_followed():
    with pytest.raises(quota.QuotaError, match="redirected"):
        quota.NoRedirect().redirect_request(None, None, 302, "redirect", {}, "https://untrusted.example/")


def test_kiro_cli_fallback_is_explicit_v2_and_never_plain_chat(monkeypatch):
    from types import SimpleNamespace
    calls = []
    monkeypatch.setattr(quota, "fetch_kiro", lambda: (_ for _ in ()).throw(quota.QuotaError("unavailable")))
    def run(args, **kwargs):
        calls.append(args)
        if "--help" in args:
            return SimpleNamespace(returncode=0, stdout="  --v2\n    Use V2 engine\n")
        assert args == ["kiro-cli", "chat", "--no-interactive", "/usage", "--v2"]
        return SimpleNamespace(returncode=0, stdout="Estimated Usage | resets on 2033-05-18\nCredits (24.50 of 1,000 covered in plan), 2.45%", stderr="")
    monkeypatch.setattr(quota.subprocess, "run", run)
    assert quota.fetch_kiro_with_fallback()[0]["remaining"] == 975.5
    assert len(calls) == 2
    calls.clear()
    monkeypatch.setattr(quota.subprocess, "run", lambda args, **kwargs: calls.append(args) or SimpleNamespace(returncode=0, stdout="--v3"))
    with pytest.raises(quota.QuotaError, match="explicit V2"):
        quota.fetch_kiro_with_fallback()
    assert len(calls) == 1
