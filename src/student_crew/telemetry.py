from __future__ import annotations

import json
from pathlib import Path
import re

from .errors import CrewError
from .storage import file_digest, utc_now


TOKEN_KEYS = ("input_tokens", "output_tokens", "cached_input_tokens", "reasoning_tokens", "total_tokens")
ALIASES = {
    "input_tokens": ("input_tokens",), "output_tokens": ("output_tokens",),
    "cached_input_tokens": ("cached_input_tokens", "cache_read_tokens"),
    "reasoning_tokens": ("reasoning_tokens", "reasoning_output_tokens", "thinking_tokens"),
    "total_tokens": ("total_tokens",),
}


def normalized_usage(usage):
    result = {}
    for key, aliases in ALIASES.items():
        result[key] = next((usage[alias] for alias in aliases if alias in usage), None)
        value = result[key]
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value < 0):
            raise CrewError("Provider usage contains an invalid token count")
    # Cached/reasoning counts may overlap other categories. Do not add them.
    return result


def parse_usage(provider, text):
    try:
        document = json.loads(text)
        rows = document if isinstance(document, list) else [document]
    except ValueError:
        try:
            rows = [json.loads(line) for line in text.splitlines() if line.strip()]
        except ValueError as error:
            raise CrewError("Usage import requires valid JSON or JSONL") from error
    if not all(isinstance(row, dict) for row in rows):
        raise CrewError("Usage events must be objects")
    if provider == "codex":
        samples = [row["usage"] for row in rows if row.get("type") == "turn.completed" and isinstance(row.get("usage"), dict)]
        if not samples:
            raise CrewError("No Codex turn.completed usage events; terminal text is not token evidence")
        values = [normalized_usage(sample) for sample in samples]
        usage = {key: sum(row[key] for row in values) if all(row[key] is not None for row in values) else None
                 for key in TOKEN_KEYS}
        return usage, "sum_of_turn.completed_events"
    if provider == "agy":
        samples = [row["usage"] for row in rows if isinstance(row.get("usage"), dict)
                   and (row.get("event") == "result" or "status" in row)]
        if not samples:
            raise CrewError("No AGY result-envelope usage")
        return normalized_usage(samples[-1]), "last_result_cumulative_trace_total"
    if provider == "kiro":
        # ACP events vary by installed Kiro version. No guessed translation.
        raise CrewError("Kiro token import awaits a verified native usage schema; report unknown for now")
    raise CrewError("Unknown provider")


def import_usage(store, *, provider, role, trace, measurement_id, actual_model):
    if role not in ("coordinator", "builder", "scout", "reviewer"):
        raise CrewError("Unknown role")
    if provider != {"coordinator": "codex", "builder": "kiro", "scout": "agy", "reviewer": "agy"}[role]:
        raise CrewError("Provider does not match this role's subscription")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,96}", measurement_id):
        raise CrewError("Use a stable measurement ID for the measured invocation")
    if not re.fullmatch(r"[a-zA-Z0-9_.-]{1,96}", actual_model):
        raise CrewError("Record a supported model identifier, not free text")
    if provider == "agy" and actual_model != "gemini-3.8-flash-high":
        raise CrewError("AGY model differs from the user's pinned choice")
    trace = Path(trace).resolve()
    trace_hash = file_digest(trace)
    usage, semantics = parse_usage(provider, trace.read_text())
    with store.lock():
        run = store.load()
        existing = [row for row in run["usage"] if row["measurement_id"] == measurement_id]
        if existing:
            if existing[0]["trace_sha256"] == trace_hash and existing[0]["provider"] == provider and existing[0]["role"] == role:
                return existing[0]
            raise CrewError("Measurement ID was already used for different evidence")
        if any(row["trace_sha256"] == trace_hash for row in run["usage"]):
            raise CrewError("This trace was already counted under another measurement ID")
        artifact = store.artifact("usage-" + measurement_id + ".jsonl", trace.read_text())
        row = {"provider": provider, "role": role, "actual_model": actual_model,
               "measurement_id": measurement_id, "trace_sha256": trace_hash,
               "imported_at": utc_now(), "usage": usage, "semantics": semantics,
               "artifact": artifact}
        run["usage"].append(row)
        store.save(run)
        store.append("usage.imported", {"role": role, "provider": provider, "measurement_id": measurement_id,
                                        "usage": usage, "trace_sha256": trace_hash})
        return row


def usage_summary(run):
    required_roles = {"coordinator"} | {row["role"] for row in run["dispatches"]}
    observed_roles = {row["role"] for row in run["usage"]
                      if row["usage"]["input_tokens"] is not None and row["usage"]["output_tokens"] is not None}
    providers = {}
    for provider in ("codex", "kiro", "agy"):
        samples = [row for row in run["usage"] if row["provider"] == provider]
        providers[provider] = {
            "measurements": len(samples),
            "tokens": {key: sum(row["usage"][key] for row in samples)
                       if samples and all(row["usage"][key] is not None for row in samples) else None
                       for key in TOKEN_KEYS},
        }
    missing = sorted(required_roles - observed_roles)
    return {"providers": providers, "missing_roles": missing,
            "coverage": "requires_invocation_audit" if not missing else "incomplete",
            "note": "Role coverage does not prove every turn was captured. Check measurement IDs against the full run timeline; unknown is never zero."}
