"""Load packaged profiles and apply local model selections."""
import json
import re
from pathlib import Path

EFFORTS = ("low", "medium", "high", "xhigh", "max")
MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]*")


def load_config(directory: Path, local: dict | None = None) -> dict:
    base = json.loads((directory / "agents.json").read_text(encoding="utf-8"))
    if local is None:
        try:
            local = json.loads((directory / "agents.local.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            local = {}

    if not isinstance(local, dict) or not isinstance(local.get("models", {}), dict):
        raise ValueError("agents.local.json and its models field must be JSON objects")
    agents = {**base.get("agents", {}), **local.get("agents", {})}
    for name, selection in local.get("models", {}).items():
        if not isinstance(selection, dict):
            raise ValueError(f"Model override for {name} must be a JSON object")
        if name in agents:
            agents[name] = apply_selection(agents[name], selection)
    return {**base, **local, "agents": agents}


def model_flags(args, selection):
    """Keep unrelated options and honor both CLI spellings of model flags."""
    options = {}
    retained = []
    args = iter(args)
    for arg in args:
        if arg == "--":
            retained.extend([arg, *args])
            break
        flag, equals, value = arg.partition("=")
        key = flag.removeprefix("--")
        if flag not in ("--model", "--effort"):
            retained.append(arg)
            continue
        if not equals:
            value = next(args, "")
            if not value or value.startswith("-"):
                raise ValueError(f"Missing value after {flag} in agent profile")
        options[key] = value
        if key not in selection:
            retained.extend([arg] if equals else [arg, value])

    for key in ("model", "effort"):
        if key not in selection:
            continue
        value = selection[key]
        if value is not None:
            index = retained.index("--") if "--" in retained else len(retained)
            retained[index:index] = [f"--{key}", value]
    return retained, options


def model_family(model):
    """AGY encodes effort in Gemini model IDs, such as gemini-4-hydrogen-high."""
    if model and model.startswith("gemini-"):
        family, _, suffix = model.rpartition("-")
        if suffix in EFFORTS:
            return family, suffix
    return model, None


def apply_selection(profile, selection):
    args, _ = model_flags(profile.get("args", []), selection)
    updated = {**profile, "args": args}
    if "quota_group" in selection:
        updated["quota_group"] = selection["quota_group"]
    return updated
