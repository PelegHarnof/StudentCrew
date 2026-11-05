"""Narrow, read-only usage readers. No CodexBar executable or model calls.

Provider formats and Kiro discovery are adapted from CodexBar (MIT); see
third_party/README.md. Only normalized balances are cached, never auth material.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.request import Request, build_opener, HTTPRedirectHandler


class QuotaError(ValueError):
    pass


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise QuotaError("Invalid quota number")
    return float(value)


def iso_time(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool) and 1e9 < value < 4102444800:
        return datetime.fromtimestamp(value, timezone.utc).isoformat()
    if isinstance(value, str):
        try:
            stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if stamp.tzinfo is not None:
                return stamp.astimezone(timezone.utc).isoformat()
        except ValueError:
            pass
    return None


def parse_kiro(payload):
    credits = [row for row in payload.get("usageBreakdownList", []) if row.get("resourceType") == "CREDIT"]
    if len(credits) != 1:
        raise QuotaError("Expected one Kiro credit balance")
    row = credits[0]
    limit = number(row.get("usageLimitWithPrecision"))
    total = number(row.get("currentUsageWithPrecision"))
    overage = number(row.get("currentOveragesWithPrecision", 0))
    if total < overage or not limit:
        raise QuotaError("Inconsistent Kiro credit balance")
    # CodexBar notes that bonuses are folded into usage. Do not invent a split.
    if row.get("bonuses"):
        raise QuotaError("Kiro includes bonus credits; included-plan balance cannot be separated")
    used = total - overage
    reset = iso_time(row.get("nextDateReset", payload.get("nextDateReset")))
    if used > limit or reset is None:
        raise QuotaError("Incomplete Kiro credit balance or reset date")
    return [{"group": "Included credits", "window": "monthly", "remaining_fraction": (limit - used) / limit,
             "remaining": limit - used, "limit": limit, "reset_at": reset}]


def _field(row, camel, snake=None, default=None):
    return row.get(camel, row.get(snake, default))


def parse_agy(payload):
    command = payload.get("command", {})
    if payload.get("status") != "SUCCESS" or command.get("name") != "usage":
        raise QuotaError("AGY did not return a usage report")
    if payload.get("num_turns", payload.get("numTurns", 0)) != 0:
        raise QuotaError("AGY usage unexpectedly ran a model turn")
    windows = []
    for group in command.get("data", {}).get("groups", []):
        name = _field(group, "displayName", "display_name") or group.get("name")
        if not isinstance(name, str) or not name:
            continue
        for bucket in group.get("buckets", []):
            if bucket.get("disabled"):
                continue
            fraction = _field(bucket, "remainingFraction", "remaining_fraction")
            if fraction is None:
                nested = bucket.get("remaining") or {}
                fraction = _field(nested, "remainingFraction", "remaining_fraction")
                if fraction is None and nested.get("case") == "remainingFraction":
                    fraction = nested.get("value")
            try:
                fraction = number(fraction)
            except QuotaError:
                continue
            if fraction > 1:
                continue
            reset = iso_time(_field(bucket, "resetTime", "reset_time"))
            # An expired zero is not evidence that a new window is exhausted.
            if reset is None:
                continue
            windows.append({"group": name[:100], "window": str(bucket.get("window") or bucket.get("id") or "quota")[:60],
                            "remaining_fraction": fraction, "reset_at": reset})
    if not windows:
        raise QuotaError("AGY has no usable quota windows")
    return windows


def kiro_database():
    if os.environ.get("KIRO_DATA_DIR"):
        return Path(os.environ["KIRO_DATA_DIR"]) / "data.sqlite3"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/kiro-cli/data.sqlite3"
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "kiro-cli/data.sqlite3"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise QuotaError("Kiro usage endpoint redirected; request stopped")


def fetch_kiro():
    db = kiro_database()
    if not db.is_file():
        raise QuotaError("Kiro CLI login database unavailable")
    with sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True, timeout=2) as connection:
        token_row = connection.execute("SELECT value FROM auth_kv WHERE key = 'kirocli:odic:token'").fetchone()
        profile_row = connection.execute("SELECT value FROM state WHERE key = 'api.codewhisperer.profile'").fetchone()
    if not token_row or not profile_row:
        raise QuotaError("Kiro CLI login or profile unavailable")
    token = json.loads(token_row[0]).get("access_token")
    arn = json.loads(profile_row[0]).get("arn")
    parts = arn.split(":") if isinstance(arn, str) else []
    endpoints = {"us-east-1": "https://codewhisperer.us-east-1.amazonaws.com/",
                 "eu-central-1": "https://q.eu-central-1.amazonaws.com/"}
    if not isinstance(token, str) or not token or len(parts) < 6 or parts[0:3] != ["arn", "aws", "codewhisperer"] or parts[3] not in endpoints:
        raise QuotaError("Kiro CLI identity or region unsupported")
    request = Request(endpoints[parts[3]], data=json.dumps({"profileArn": arn}).encode(), method="POST",
                      headers={"Content-Type": "application/x-amz-json-1.0", "Authorization": "Bearer " + token,
                               "X-Amz-Target": "AmazonCodeWhispererService.GetUsageLimits"})
    with build_opener(NoRedirect).open(request, timeout=10) as response:
        body = response.read(1024 * 1024 + 1)
    if len(body) > 1024 * 1024:
        raise QuotaError("Kiro usage response too large")
    return parse_kiro(json.loads(body))


def fetch_agy():
    # /usage is a structured local command, not an ordinary prompt. No fallback
    # to /quota or Kiro /usage: unknown slash commands can spend model credits.
    result = subprocess.run(["agy", "-p", "/usage", "--output-format", "json", "--print-timeout", "15s"],
                            capture_output=True, text=True, encoding="utf-8", timeout=20)
    if result.returncode:
        raise QuotaError("AGY usage command unavailable; check CLI login/version")
    return parse_agy(json.loads(result.stdout))


def parse_kiro_cli(text):
    text = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", text)
    balance = re.search(r"Credits\s*\(\s*([\d,.]+)\s+of\s+([\d,.]+)\s+covered in plan\s*\)", text, re.I)
    reset = re.search(r"resets on\s+(\d{4}-\d{2}-\d{2})", text, re.I)
    if not balance or not reset:
        raise QuotaError("Kiro usage format unrecognized")
    used, limit = (float(value.replace(",", "")) for value in balance.groups())
    return parse_kiro({"usageBreakdownList": [{"resourceType": "CREDIT", "currentUsageWithPrecision": used,
        "usageLimitWithPrecision": limit}], "nextDateReset": datetime.fromisoformat(reset[1]).replace(tzinfo=timezone.utc).timestamp()})


def fetch_kiro_with_fallback():
    try:
        return fetch_kiro()
    except Exception:
        # Only invoke a slash command in an explicitly supported V2 engine.
        # V3 may treat /usage as an ordinary model prompt. Never retry there.
        help_result = subprocess.run(["kiro-cli", "chat", "--help"], capture_output=True, text=True, timeout=5)
        if help_result.returncode or not re.search(r"(?m)^\s+--v2\s*$", help_result.stdout):
            raise QuotaError("Kiro API unavailable and CLI has no explicit V2 usage mode") from None
        result = subprocess.run(["kiro-cli", "chat", "--no-interactive", "/usage", "--v2"],
                                capture_output=True, text=True, encoding="utf-8", timeout=20)
        if result.returncode:
            raise QuotaError("Kiro V2 usage command unavailable; check CLI login") from None
        return parse_kiro_cli(result.stdout + "\n" + result.stderr)


def read(provider, state, *, refresh=False, ttl=60):
    path = Path(state) / f"quota-{provider}.json"
    now = time.time()
    if not refresh:
        try:
            cached = json.loads(path.read_text(encoding="utf-8"))
            age = now - cached["checked_at"]
            if 0 <= age < max(0, min(ttl, 300)):
                return cached
        except (OSError, ValueError, KeyError, TypeError):
            pass
    result = {"provider": provider, "checked_at": now, "status": "unknown", "windows": []}
    try:
        if provider not in ("agy", "kiro"):
            raise QuotaError("Unsupported quota provider")
        result["windows"] = (fetch_agy if provider == "agy" else fetch_kiro_with_fallback)()
        result["status"] = "known"
    except QuotaError as error:
        result["reason"] = str(error)
    except Exception as error:
        # Provider exceptions can include credentials/identity/raw bodies. Keep
        # those out of logs, CLI output and the cache.
        result["reason"] = f"Usage unavailable ({type(error).__name__}); check CLI login/version"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=".quota-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(result, handle)
            handle.write("\n")
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return result


def exhausted(result, group=None, *, now=None):
    now = time.time() if now is None else now
    windows = result.get("windows", [])
    if result.get("status") != "known":
        return False
    if result["provider"] == "agy":
        # Never guess which model group a profile consumes.
        windows = [w for w in windows if group is not None and w["group"] == group]
    return any(w["remaining_fraction"] == 0 and datetime.fromisoformat(w["reset_at"]).timestamp() > now
               for w in windows)


def describe(result):
    if result["status"] != "known":
        return f"{result['provider']}: unknown — {result.get('reason', 'usage unavailable')}"
    lines = [f"{result['provider']} (checked {datetime.fromtimestamp(result['checked_at'], timezone.utc).isoformat()}):"]
    for window in result["windows"]:
        balance = f"{window['remaining']:.2f}/{window['limit']:.2f} credits" if "remaining" in window else f"{window['remaining_fraction']:.1%}"
        lines.append(f"  {window['group']} · {window['window']}: {balance} remaining · resets {window['reset_at']}")
    return "\n".join(lines)
