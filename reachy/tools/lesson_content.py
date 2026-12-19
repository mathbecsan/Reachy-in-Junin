"""Give Reachy the reviewed lesson text for a workshop unit, so it teaches from the curriculum, not from memory.

Units live in curriculum/units/<workshop>/<unit>.md in the Reachy-in-Junin repository (override the folder
with JUNIN_CURRICULUM_DIR). Asháninka and Quechua phrases come only from these files, written and checked
with local bilingual teachers, because language models invent words in both languages.
"""

import logging
import os
from pathlib import Path
from typing import Any

from reachy_mini_conversation_app.tools.core_tools import Tool, ToolDependencies

logger = logging.getLogger(__name__)

_DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "curriculum" / "units"
_MAX_CHARS = 8000


def curriculum_root() -> Path:
    """Folder holding one sub-folder per workshop."""
    return Path(os.getenv("JUNIN_CURRICULUM_DIR", str(_DEFAULT_ROOT)))


class LessonContent(Tool):
    """Read a unit of the workshop curriculum."""

    name = "lesson_content"
    description = (
        "Read the lesson plan, vocabulary, example dialogues and activities for a workshop unit. Call it at the "
        "start of every unit and whenever you need a word, phrase or fact you are not sure about. Without a unit, "
        "it lists the units of the workshop. Teach only words and facts written there; if something is missing, "
        "say you will ask the teacher."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "workshop": {
                "type": "string",
                "description": "quechua, ashaninka, english, french or biology",
            },
            "unit": {
                "type": "string",
                "description": "Unit id from the list, e.g. 'u01_greetings'",
            },
        },
        "required": ["workshop"],
    }

    async def __call__(self, deps: ToolDependencies, **kwargs: Any) -> dict[str, Any]:
        """Return the unit text, or the list of units."""
        workshop = str(kwargs.get("workshop") or "").strip().lower()
        unit = str(kwargs.get("unit") or "").strip()
        logger.info("Tool call: lesson_content workshop=%s unit=%s", workshop, unit)
        folder = curriculum_root() / workshop
        if not workshop.isidentifier() or not folder.is_dir():
            workshops = sorted(p.name for p in curriculum_root().iterdir() if p.is_dir())
            return {"error": f"unknown workshop {workshop!r}", "workshops": workshops}
        units = sorted(p.stem for p in folder.glob("*.md") if not p.name.startswith("_"))
        if not unit:
            return {"workshop": workshop, "units": units}
        if unit not in units:
            return {"error": f"unknown unit {unit!r}", "units": units}
        text = (folder / f"{unit}.md").read_text(encoding="utf-8")
        return {"workshop": workshop, "unit": unit, "content": text[:_MAX_CHARS]}
