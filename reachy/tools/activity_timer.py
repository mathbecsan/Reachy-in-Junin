"""Run a hands-on activity (writing on paper, drawing a leaf, pair talk): Reachy waits quietly, then checks in.

Reachy tells the children to take a sheet of paper, starts this timer and looks down at the table like a
teacher walking the room. While it runs Reachy stays silent; when it ends, the result asks Reachy to call
time, look at the work (camera) and praise effort before correcting.
"""

import asyncio
import logging
from typing import Any

from reachy_mini.utils import create_head_pose
from reachy_mini_conversation_app.dance_emotion_moves import GotoQueueMove
from reachy_mini_conversation_app.tools.core_tools import Tool, ToolDependencies

logger = logging.getLogger(__name__)

_MAX_SECONDS = 600
_LOOK_STOPS_DEG = (-45, 0, 45, 0)  # glance along the table at everyone's paper


class ActivityTimer(Tool):
    """Wait silently while students work, glancing over their papers, then hand the turn back."""

    name = "activity_timer"
    description = (
        "Start a quiet work period (writing, drawing, pair practice). First tell the students exactly what to do "
        "and to take paper and pencil, then call this. You stay silent until it ends; then call time kindly, ask "
        "two or three students to show their work, and use the camera to look at a paper when one is held up."
    )
    parameters_schema = {
        "type": "object",
        "properties": {
            "seconds": {"type": "integer", "minimum": 20, "maximum": _MAX_SECONDS},
            "activity": {
                "type": "string",
                "description": "What the students are doing, e.g. 'write 3 greetings'",
            },
        },
        "required": ["seconds", "activity"],
    }

    async def __call__(self, deps: ToolDependencies, **kwargs: Any) -> dict[str, Any]:
        """Glance across the table during the activity and report when time is up."""
        seconds = max(20, min(_MAX_SECONDS, int(kwargs.get("seconds") or 120)))
        activity = str(kwargs.get("activity") or "the activity")
        logger.info("Tool call: activity_timer seconds=%d activity=%s", seconds, activity)

        head_joints, antennas = deps.reachy_mini.get_current_joint_positions()
        body_yaw = float(head_joints[0])
        facing_deg = body_yaw * 180 / 3.141592653589793
        relaxed_antennas = (float(antennas[0]) * 0.5, float(antennas[1]) * 0.5)
        pose = deps.reachy_mini.get_current_head_pose()
        glance_every = seconds / (len(_LOOK_STOPS_DEG) + 1)
        for offset in _LOOK_STOPS_DEG:
            await asyncio.sleep(glance_every)
            target = create_head_pose(0, 0, 0, 0, 22, facing_deg + offset, degrees=True)  # look down at papers
            deps.movement_manager.queue_move(
                GotoQueueMove(
                    target_head_pose=target,
                    start_head_pose=pose,
                    target_antennas=relaxed_antennas,
                    start_antennas=relaxed_antennas,
                    target_body_yaw=body_yaw,
                    start_body_yaw=body_yaw,
                    duration=1.5,
                )
            )
            deps.movement_manager.set_moving_state(1.5)
            pose = target
        await asyncio.sleep(glance_every)
        return {
            "status": "time_up",
            "activity": activity,
            "next": "Call time warmly, ask who wants to share, praise effort first, then correct one thing gently.",
        }
