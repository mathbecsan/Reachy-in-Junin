"""Short body gestures that play while Reachy speaks, so a class sees what Reachy means, not only hears it.

The Junín bridge calls this tool by itself whenever the teacher model starts a sentence with a gesture tag
([celebrate], [curious], ...), the way a human teacher nods or leans in mid-sentence.
"""

import logging
from typing import Any

from reachy_mini.utils import create_head_pose
from reachy_mini_conversation_app.dance_emotion_moves import GotoQueueMove
from reachy_mini_conversation_app.tools.core_tools import Tool, ToolDependencies

logger = logging.getLogger(__name__)

# Keyframes: (pitch, roll, yaw) in degrees relative to where Reachy faces, antennas (left, right) in radians,
# seconds to reach the frame. Pitch > 0 looks down. Kept small and slow: children 9-14 read big, fast
# moves as alarm, and the motors share the table with paper and pencils.
Keyframe = tuple[tuple[float, float, float], tuple[float, float], float]
GESTURES: dict[str, list[Keyframe]] = {
    "nod": [
        ((10, 0, 0), (0.0, 0.0), 0.25),
        ((-4, 0, 0), (0.0, 0.0), 0.25),
        ((6, 0, 0), (0.0, 0.0), 0.2),
    ],
    "happy": [((-10, 0, 0), (-0.5, 0.5), 0.35), ((-6, 0, 0), (-0.3, 0.3), 0.4)],
    "celebrate": [
        ((-12, 8, 0), (-0.8, 0.2), 0.25),
        ((-12, -8, 0), (-0.2, 0.8), 0.25),
        ((-12, 8, 0), (-0.8, 0.2), 0.25),
        ((-8, 0, 0), (-0.5, 0.5), 0.3),
    ],
    "curious": [((-4, 14, 0), (-0.6, 0.1), 0.45)],
    "think": [((-14, 0, 18), (0.3, 0.3), 0.6), ((-12, 4, 22), (0.2, 0.4), 0.8)],
    "listen": [((6, 6, 0), (0.0, 0.0), 0.5)],
    "encourage": [
        ((6, 0, 0), (-0.2, 0.2), 0.35),
        ((0, 0, 0), (-0.2, 0.2), 0.35),
        ((6, 0, 0), (-0.2, 0.2), 0.35),
    ],
    "wave": [
        ((0, 0, 0), (-0.9, 0.0), 0.25),
        ((0, 0, 0), (-0.2, 0.0), 0.25),
        ((0, 0, 0), (-0.9, 0.0), 0.25),
    ],
    "look_paper": [((25, 0, 0), (0.2, -0.2), 0.7)],
    "surprised": [((-16, 0, 0), (-0.9, 0.9), 0.2)],
    "point_left": [((0, 0, 35), (-0.4, 0.0), 0.6)],
    "point_right": [((0, 0, -35), (0.0, 0.4), 0.6)],
}
_RETURN_S = 0.5


class Express(Tool):
    """Play a short gesture while speaking."""

    name = "express"
    description = (
        "Play a short body gesture while you keep talking: " + ", ".join(GESTURES) + ". "
        "Prefer writing the gesture tag at the start of a sentence; call this directly only for a silent gesture."
    )
    needs_response = False
    parameters_schema = {
        "type": "object",
        "properties": {"gesture": {"type": "string", "enum": list(GESTURES)}},
        "required": ["gesture"],
    }

    async def __call__(self, deps: ToolDependencies, **kwargs: Any) -> dict[str, Any]:
        """Queue the gesture's keyframes, then ease back to where Reachy was facing."""
        gesture = kwargs.get("gesture")
        keyframes = GESTURES.get(str(gesture))
        if keyframes is None:
            return {"error": f"unknown gesture {gesture!r}"}
        logger.info("Tool call: express gesture=%s", gesture)

        start_pose = deps.reachy_mini.get_current_head_pose()
        head_joints, antenna_joints = deps.reachy_mini.get_current_joint_positions()
        body_yaw = float(head_joints[0])
        start_antennas = (float(antenna_joints[0]), float(antenna_joints[1]))
        facing_deg = float(body_yaw * 180 / 3.141592653589793)

        deps.movement_manager.clear_move_queue()
        previous_pose, previous_antennas = start_pose, start_antennas
        total = 0.0
        for (pitch, roll, yaw), antennas, duration in [
            *keyframes,
            ((0, 0, 0), start_antennas, _RETURN_S),
        ]:
            pose = create_head_pose(0, 0, 0, roll, pitch, facing_deg + yaw, degrees=True)
            deps.movement_manager.queue_move(
                GotoQueueMove(
                    target_head_pose=pose,
                    start_head_pose=previous_pose,
                    target_antennas=antennas,
                    start_antennas=previous_antennas,
                    target_body_yaw=body_yaw,
                    start_body_yaw=body_yaw,
                    duration=duration,
                )
            )
            previous_pose, previous_antennas = pose, antennas
            total += duration
        deps.movement_manager.set_moving_state(total)
        return {"status": f"played {gesture}"}
