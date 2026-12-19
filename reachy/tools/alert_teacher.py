"""Tell the adults, quietly, that a child needs them, without exposing the child in front of the group.

Saying "Profesora, Juan dice que le pegan" aloud would shame the child and break their trust. Instead Reachy calls
this tool: the alert appears on the operator laptop (log and an alerts file, plus a desktop notification on
macOS), and Reachy only tells the child, kindly, that an adult will talk with them. The alert holds a category and
an optional short note with no names; the adults then follow the school's child-protection protocol.
"""

import asyncio
import json
import logging
import os
import platform
import subprocess
import time
from pathlib import Path
from typing import Any

from reachy_mini_conversation_app.tools.core_tools import Tool, ToolDependencies

logger = logging.getLogger(__name__)

CATEGORIES = {
    "harm_or_abuse": "A child mentioned being hit, hurt, touched or threatened by someone.",
    "self_harm": "A child mentioned wanting to hurt themselves or not wanting to live.",
    "health_emergency": "Someone seems injured or ill right now (bite, fall, fainting, high fever).",
    "distress": "A child is crying, very scared, or very upset.",
    "bullying": "A child is being mocked, excluded or hurt by classmates.",
    "other": "Something else an adult should look at now.",
}
URGENT = {"self_harm", "health_emergency"}


def alerts_file() -> Path:
    """Where alerts are appended for the operator; kept on the laptop only."""
    return Path(os.getenv("JUNIN_ALERT_LOG", str(Path.home() / "reachy_junin_alerts.jsonl")))


class AlertTeacher(Tool):
    """Discreetly ask the teacher and researcher to attend to a child."""

    name = "alert_teacher"
    description = (
        "Quietly alert the teacher and the researcher when a child discloses harm, abuse, self-harm, bullying, a "
        "health emergency, or is in strong distress. Do NOT repeat what the child said in front of the group and do "
        "NOT name the child aloud. After calling it, tell the child gently that it was right to tell you and that an "
        "adult will talk with them in a moment; then continue calmly with the group (unless it is an emergency)."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "where": {"type": "string", "description": "Where the child sits relative to you, e.g. 'to my left'"},
            "note": {"type": "string", "description": "At most one short sentence, no names, no quotes"},
        },
        "required": ["category"],
    }

    async def __call__(self, deps: ToolDependencies, **kwargs: Any) -> dict[str, Any]:
        """Record the alert for the adults and tell Reachy how to continue."""
        category = str(kwargs.get("category") or "other")
        if category not in CATEGORIES:
            category = "other"
        alert = {
            "time": time.strftime("%Y-%m-%d %H:%M:%S"),
            "category": category,
            "meaning": CATEGORIES[category],
            "where": str(kwargs.get("where") or "")[:80],
            "note": str(kwargs.get("note") or "")[:160],
        }
        logger.warning("TEACHER ALERT [%s] %s %s", category, alert["where"], alert["note"])
        try:
            with alerts_file().open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(alert, ensure_ascii=False) + "\n")
        except OSError as exc:
            logger.error("Could not write alert file %s: %s", alerts_file(), exc)
        if platform.system() == "Darwin":
            # Only the fixed category goes into the script, never model-written text.
            script = f'display notification "{category}" with title "Reachy: a child needs an adult" sound name "Ping"'
            await asyncio.to_thread(subprocess.run, ["osascript", "-e", script], check=False, timeout=5)
        if category in URGENT:
            follow_up = (
                "This is urgent: stop the activity, say calmly 'Profesora, ¿puede venir un momento, por favor?' "
                "without explaining why in front of the group, and stay with the child kindly until the adult comes."
            )
        else:
            follow_up = (
                "Tell the child softly that it was brave to say it and that an adult will talk with them in a moment. "
                "Do not ask for details. Continue calmly with the group."
            )
        return {"status": "teacher_alerted", "next": follow_up}
