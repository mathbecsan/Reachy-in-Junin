"""Turn the body through the full range, look at everyone around the table, and describe the scene.

Reachy Mini's body turns about 160 degrees each way. Six stops 60 degrees apart cover the whole circle of
students with the camera's field of view, so nobody sitting behind Reachy is left out of the conversation.
Frames are described by Gemini and then dropped: nothing is saved, and nobody is identified.
"""

import asyncio
import json
import logging
import os
from typing import Any

from google import genai
from google.genai import errors, types
from reachy_mini.utils import create_head_pose
from reachy_mini_conversation_app.dance_emotion_moves import GotoQueueMove
from reachy_mini_conversation_app.tools.core_tools import Tool, ToolDependencies

logger = logging.getLogger(__name__)

STOPS_DEG = (-150, -90, -30, 30, 90, 150)
_TURN_S = 1.2  # slow enough that children can follow where Reachy is looking
_SETTLE_S = 0.5
_PROMPT = (
    "These are {n} photos taken by a small classroom robot turning on the spot, labelled with the direction "
    "it was facing (degrees, negative = to its right). The people are mostly children aged 9 to 14 in a rural "
    "school in Satipo, Peru. Describe only what is visible. Never identify anyone, never guess names, ethnicity, "
    "religion or family situation, and do not comment on bodies or clothing quality. Answer as JSON with keys: "
    '"people" (int), "groups" (list of {{"direction_deg": int, "count": int, "doing": str}}), '
    '"environment" (one sentence: room, light, nature visible through windows, objects on the table), '
    '"something_to_comment" (one friendly, concrete detail a teacher could mention, e.g. a drawing or a plant), '
    '"face_direction_deg" (int, where most people are), "teacher_direction_deg" (int or null, an adult if visible).'
)


class ClassroomScan(Tool):
    """Look all around the table and report who is there and what they are doing."""

    name = "classroom_scan"
    description = (
        "Turn your whole body slowly to look at everyone around you (about 160 degrees each way), then get a "
        "description of the people, what they are doing and the room. Use it when a session starts, before "
        "group activities, when someone behind you speaks, and every few minutes to include the whole group. "
        "You end up facing the group. Mention one concrete thing you saw, never anyone's appearance."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "focus": {
                "type": "string",
                "description": "Optional thing to look for, e.g. 'who has finished writing', 'plants or animals'.",
            }
        },
        "required": [],
    }

    async def _turn_to(self, deps: ToolDependencies, target_deg: float, current: dict[str, Any]) -> None:
        target_rad = target_deg * 3.141592653589793 / 180
        pose = create_head_pose(0, 0, 0, 0, 0, target_deg, degrees=True)
        deps.movement_manager.queue_move(
            GotoQueueMove(
                target_head_pose=pose,
                start_head_pose=current["pose"],
                target_antennas=current["antennas"],
                start_antennas=current["antennas"],
                target_body_yaw=target_rad,
                start_body_yaw=current["yaw"],
                duration=_TURN_S,
            )
        )
        deps.movement_manager.set_moving_state(_TURN_S + _SETTLE_S)
        current.update(pose=pose, yaw=target_rad)
        await asyncio.sleep(_TURN_S + _SETTLE_S)

    async def _describe(self, frames: list[tuple[int, bytes]], focus: str) -> dict[str, Any]:
        client = genai.Client(api_key=os.environ["GOOGLE_API_KEY"])
        contents: list[Any] = []
        for direction, jpeg in frames:
            contents += [
                f"Facing {direction} degrees:",
                types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"),
            ]
        prompt = _PROMPT.format(n=len(frames)) + (f" Pay special attention to: {focus}." if focus else "")
        response = await client.aio.models.generate_content(
            model=os.getenv("JUNIN_VISION_MODEL", "gemini-2.5-flash"),
            contents=[*contents, prompt],
            config=types.GenerateContentConfig(response_mime_type="application/json", temperature=0.2),
        )
        parsed = json.loads(response.text or "{}")
        return parsed if isinstance(parsed, dict) else {"description": parsed}

    async def __call__(self, deps: ToolDependencies, **kwargs: Any) -> dict[str, Any]:
        """Scan, describe, then face the group."""
        if not deps.camera_enabled:
            return {"error": "Camera is disabled"}
        focus = str(kwargs.get("focus") or "").strip()
        logger.info("Tool call: classroom_scan focus=%s", focus)

        head_joints, antenna_joints = deps.reachy_mini.get_current_joint_positions()
        current: dict[str, Any] = {
            "pose": deps.reachy_mini.get_current_head_pose(),
            "yaw": float(head_joints[0]),
            "antennas": (float(antenna_joints[0]), float(antenna_joints[1])),
        }
        deps.movement_manager.clear_move_queue()
        frames: list[tuple[int, bytes]] = []
        for stop in STOPS_DEG:
            await self._turn_to(deps, stop, current)
            jpeg = deps.reachy_mini.media.get_frame_jpeg()
            if jpeg is not None:
                frames.append((stop, jpeg))
        if not frames:
            await self._turn_to(deps, 0, current)
            return {"error": "No camera frames available"}

        try:
            scene = await self._describe(frames, focus)
        except (KeyError, ValueError, OSError, errors.APIError) as exc:
            logger.warning("classroom_scan: description failed: %s", exc)
            await self._turn_to(deps, 0, current)
            return {"error": f"Could not describe the scene ({exc}); say you looked around and greet everyone."}

        face = scene.get("face_direction_deg")
        face_deg = max(-150, min(150, int(face))) if isinstance(face, (int, float)) else 0
        await self._turn_to(deps, face_deg, current)
        return {**scene, "now_facing_deg": face_deg}
