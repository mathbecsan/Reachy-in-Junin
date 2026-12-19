"""Check the workshop tools against stand-ins for the robot, without installing the SDK."""

import asyncio
import importlib.util
import json
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"


class _Tool:
    needs_response = True


def _stub(name: str, **attrs: object) -> None:
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules.setdefault(name, module)


_stub("reachy_mini")
_stub("reachy_mini.utils", create_head_pose=lambda *a, **k: ("pose", a))
_stub("reachy_mini_conversation_app")
_stub("reachy_mini_conversation_app.tools")
_stub("reachy_mini_conversation_app.tools.core_tools", Tool=_Tool, ToolDependencies=object)
_stub("reachy_mini_conversation_app.dance_emotion_moves", GotoQueueMove=lambda **k: k)


def load(name: str) -> types.ModuleType:
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def robot() -> MagicMock:
    deps = MagicMock()
    deps.reachy_mini.get_current_joint_positions.return_value = (
        [0.3, 0, 0, 0, 0, 0, 0],
        [0.1, -0.1],
    )
    deps.reachy_mini.get_current_head_pose.return_value = np.eye(4)
    return deps


def test_every_workshop_lists_units_and_hides_teacher_notes() -> None:
    tool = load("lesson_content").LessonContent()
    for workshop in ("quechua", "ashaninka", "english", "french", "biology"):
        result = asyncio.run(tool(MagicMock(), workshop=workshop))
        assert result["units"], workshop
        assert not any(u.startswith("_") for u in result["units"])


def test_unit_content_is_returned_and_unknown_unit_lists_choices() -> None:
    tool = load("lesson_content").LessonContent()
    unit = asyncio.run(tool(MagicMock(), workshop="quechua", unit="u01_greetings"))
    assert "Allillanchu" in unit["content"]
    missing = asyncio.run(tool(MagicMock(), workshop="quechua", unit="../../secrets"))
    assert "error" in missing and "u01_greetings" in missing["units"]


@pytest.mark.parametrize("gesture", ["celebrate", "look_paper", "point_left"])
def test_gesture_returns_to_where_reachy_was_facing(gesture: str) -> None:
    deps = robot()
    result = asyncio.run(load("express").Express()(deps, gesture=gesture))
    assert result == {"status": f"played {gesture}"}
    moves = [c.args[0] for c in deps.movement_manager.queue_move.call_args_list]
    assert all(m["target_body_yaw"] == 0.3 for m in moves)
    assert moves[-1]["target_antennas"] == (0.1, -0.1)


def test_unknown_gesture_is_an_error_not_a_crash() -> None:
    assert "error" in asyncio.run(load("express").Express()(robot(), gesture="backflip"))


def test_scan_visits_every_stop_and_ends_facing_the_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    scan_module = load("classroom_scan")
    monkeypatch.setattr(scan_module, "_TURN_S", 0.0)
    monkeypatch.setattr(scan_module, "_SETTLE_S", 0.0)
    tool = scan_module.ClassroomScan()
    seen: list[int] = []

    async def describe(frames: list[tuple[int, bytes]], focus: str) -> dict[str, object]:
        seen.extend(direction for direction, _ in frames)
        return {"people": 5, "face_direction_deg": 90}

    monkeypatch.setattr(tool, "_describe", describe)
    deps = robot()
    deps.camera_enabled = True
    deps.reachy_mini.media.get_frame_jpeg.return_value = b"jpeg"
    result = asyncio.run(tool(deps))
    assert seen == list(scan_module.STOPS_DEG)
    assert result["people"] == 5 and result["now_facing_deg"] == 90
    last_move = deps.movement_manager.queue_move.call_args_list[-1].args[0]
    assert last_move["target_body_yaw"] == pytest.approx(np.pi / 2)


def test_alert_stays_on_the_laptop_and_urgent_ones_stop_the_activity(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    module = load("alert_teacher")
    monkeypatch.setattr(module.platform, "system", lambda: "Linux")
    monkeypatch.setenv("JUNIN_ALERT_LOG", str(tmp_path / "alerts.jsonl"))
    tool = module.AlertTeacher()

    calm = asyncio.run(tool(MagicMock(), category="bullying", where="to my left"))
    urgent = asyncio.run(tool(MagicMock(), category="self_harm"))
    unknown = asyncio.run(tool(MagicMock(), category="made_up"))

    lines = [json.loads(line) for line in (tmp_path / "alerts.jsonl").read_text().splitlines()]
    assert [line["category"] for line in lines] == ["bullying", "self_harm", "other"]
    assert lines[0]["where"] == "to my left"
    assert "Profesora" in urgent["next"] and "Profesora" not in calm["next"]
    assert unknown["status"] == "teacher_alerted"


def test_every_workshop_profile_carries_the_safety_rules() -> None:
    profiles = Path(__file__).resolve().parents[1] / "profiles"
    for profile in profiles.glob("*/profile.md"):
        text = profile.read_text(encoding="utf-8")
        assert "alert_teacher" in text and "SAFETY AND ETHICS" in text, profile
        assert '"go_to_sleep"' not in text, profile
