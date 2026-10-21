from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import uuid

from .errors import CrewError
from .herdr import Herdr
from .storage import utc_now, write_json


CONTINUE_PROMPT = (
    "Continue StudentCrew from docs/NEXT_SESSION.md. Verify inherited Herdr context first, "
    "read herdr --skill, then carry out the disposable live smoke test and record the evidence. "
    "Preserve normal permissions. The user's feature benchmark and publication remain deferred."
)


def resume_in_herdr(session=None, *, project_root=None):
    """Resume an existing conversation from a real managed terminal; never create context."""
    Herdr().require_context()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise CrewError("Run resume-in-herdr directly in a Herdr terminal shell")
    project_root = Path(project_root or Path(__file__).resolve().parents[2]).resolve()
    if not session:
        config = project_root / "private" / "development" / "herdr-resume.json"
        if not config.is_file():
            raise CrewError("Supply --session with the existing Codex conversation ID")
        session = json.loads(config.read_text()).get("session_id")
    try:
        session = str(uuid.UUID(session))
    except (ValueError, TypeError, AttributeError) as error:
        raise CrewError("Use the UUID of an existing Codex conversation") from error
    argv = ["codex", "resume", session, "--no-daemon", "-C", str(project_root), CONTINUE_PROMPT]
    evidence = project_root / "private" / "development" / "handoffs" / (uuid.uuid4().hex + ".json")
    record = {"at": utc_now(), "status": "launch_requested", "argv": argv,
              "inherited_pane_id": os.environ["HERDR_PANE_ID"],
              "live_readiness": "not_yet_verified", "provider_usage": None}
    write_json(evidence, record)
    try:
        os.execvp(argv[0], argv)
    except OSError as error:
        write_json(evidence, {**record, "status": "launch_failed", "error": str(error)})
        raise
