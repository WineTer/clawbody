"""Core tool definitions for the Clawson robot assistant.

These tools allow Clawson (OpenClaw in a robot body) to control 
robot movements and capture images.

Tool Categories:
1. Movement Tools - Control head position, play emotions/dances
2. Vision Tools - Capture and analyze camera images
"""

import json
import logging
import base64
from dataclasses import dataclass
from typing import Any, Optional, TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from reachy_mini_openclaw.moves import MovementManager, HeadLookMove
    from reachy_mini_openclaw.audio.head_wobbler import HeadWobbler
    from reachy_mini_openclaw.openclaw_bridge import OpenClawBridge

logger = logging.getLogger(__name__)


# Initialize emotion library (from conversation_app)
try:
    from reachy_mini.motion.recorded_move import RecordedMoves
    RECORDED_MOVES = RecordedMoves("pollen-robotics/reachy-mini-emotions-library")
    EMOTION_LIBRARY_AVAILABLE = True
    logger.info("Emotion library loaded from pollen-robotics/reachy-mini-emotions-library")
except ImportError as e:
    logger.warning(f"Emotion library not available: {e}")
    RECORDED_MOVES = None
    EMOTION_LIBRARY_AVAILABLE = False
except Exception as e:
    logger.warning(f"Failed to load emotion library: {e}")
    RECORDED_MOVES = None
    EMOTION_LIBRARY_AVAILABLE = False


# Initialize dance library (from conversation_app)
try:
    from reachy_mini_dances_library.collection.dance import AVAILABLE_MOVES
    DANCE_LIBRARY_AVAILABLE = True
    logger.info(f"Dance library loaded with {len(AVAILABLE_MOVES)} moves")
except ImportError as e:
    logger.warning(f"Dance library not available: {e}")
    AVAILABLE_MOVES = {}
    DANCE_LIBRARY_AVAILABLE = False
except Exception as e:
    logger.warning(f"Failed to load dance library: {e}")
    AVAILABLE_MOVES = {}
    DANCE_LIBRARY_AVAILABLE = False


def get_available_emotions() -> list[str]:
    """Get list of available emotions from the library."""
    if not EMOTION_LIBRARY_AVAILABLE or RECORDED_MOVES is None:
        return ["happy", "sad", "surprised", "curious", "thinking", "confused", "excited"]
    try:
        return RECORDED_MOVES.list_moves()
    except Exception:
        return ["happy", "sad", "surprised", "curious", "thinking", "confused", "excited"]


def get_available_dances() -> list[str]:
    """Get list of available dance moves."""
    if not DANCE_LIBRARY_AVAILABLE:
        return ["happy", "excited", "wave", "nod", "shake", "bounce"]
    try:
        return list(AVAILABLE_MOVES.keys())
    except Exception:
        return ["happy", "excited", "wave", "nod", "shake", "bounce"]


@dataclass
class ToolDependencies:
    """Dependencies required by tools.
    
    This dataclass holds references to robot systems that tools need
    to interact with.
    """
    movement_manager: "MovementManager"
    head_wobbler: "HeadWobbler"
    robot: Any  # ReachyMini instance
    camera_worker: Optional[Any] = None
    openclaw_bridge: Optional["OpenClawBridge"] = None
    vision_manager: Optional[Any] = None  # Local vision processor (SmolVLM2)


# Tool specifications in OpenAI format (with nested function structure)
TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "look",
            "description": "Move the robot's head to look in a specific direction. Use this to direct attention or emphasize a point.",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction": {
                        "type": "string",
                        "enum": ["left", "right", "up", "down", "front"],
                        "description": "The direction to look. 'front' returns to neutral position."
                    }
                },
                "required": ["direction"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "camera",
            "description": "Capture an image from the robot's camera to see what's in front of you. Use this when asked about your surroundings or to identify objects/people.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "face_tracking",
            "description": "Enable or disable face tracking. When enabled, the robot will automatically look at detected faces.",
            "parameters": {
                "type": "object",
                "properties": {
                    "enabled": {
                        "type": "boolean",
                        "description": "True to enable face tracking, False to disable"
                    }
                },
                "required": ["enabled"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "dance",
            "description": "Perform a dance animation. Use this to express joy, celebrate, or entertain.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dance_name": {
                        "type": "string",
                        "description": "The dance to perform. Options include: random (for random dance), or specific moves like: simple_nod, head_tilt_roll, side_to_side_sway, dizzy_spin, stumble_and_recover, interwoven_spirals, sharp_side_tilt, side_peekaboo, yeah_nod, uh_huh_tilt, neck_recoil, chin_lead, groovy_sway_and_roll, chicken_peck, side_glance_flick, polyrhythm_combo, grid_snap, pendulum_swing, jackson_square"
                    }
                },
                "required": ["dance_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "emotion",
            "description": "Express an emotion through movement. Use this to show reactions and feelings.",
            "parameters": {
                "type": "object",
                "properties": {
                    "emotion_name": {
                        "type": "string",
                        "description": "The emotion to express. Available emotions (81 total): Positive/Happy: cheerful1, enthusiastic1, enthusiastic2, laughing1, laughing2, proud1, proud2, proud3, grateful1, helpful1, helpful2, success1, success2, loving1, welcoming1, welcoming2, dance1, dance2, dance3. Attentive: attentive1, attentive2, understanding1, understanding2. Thinking: curious1, thoughtful1, thoughtful2, inquiring1, inquiring2, inquiring3. Confused: confused1, lost1, uncertain1, incomprehensible2. Negative/Sad: sad1, sad2, downcast1, bored1, bored2, tired1, exhausted1, sleep1, lonely1, resigned1, no_sad1. Fear/Anxiety: fear1, scared1, anxious1, frustrated1, impatient1, impatient2, irritated1, irritated2, furious1, rage1. Agreement: yes1, yes_sad1, no1, no_excited1, no_sad1. Surprise: amazed1, surprised1, surprised2, oops1, oops2. Social: come1, go_away1, calming1, serenity1, relief1, relief2, shy1, disgusted1, displeased1, displeased2, contempt1, indifferent1, reprimand1, reprimand2, reprimand3. Special: dying1, electric1, uncertain1, impatient1, impatient2. Use specific emotion names (e.g., 'tired1' not 'tired')."
                    }
                },
                "required": ["emotion_name"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "stop_moves",
            "description": "Stop all current movements and clear the movement queue.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "idle",
            "description": "Do nothing and remain idle. Use this when you want to stay still.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "turn_body",
            "description": "Turn the robot's body to the left or right. Use this to change the direction the robot is facing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "direction": {
                        "type": "string",
                        "enum": ["left", "right", "front"],
                        "description": "The direction to turn the body. 'front' returns to center position."
                    }
                },
                "required": ["direction"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "antennas",
            "description": "Move the robot's antennas (the two appendages on top of the head). Use this to express emotions through antenna movement.",
            "parameters": {
                "type": "object",
                "properties": {
                    "left": {
                        "type": "number",
                        "description": "Left antenna position (-45 to 45 degrees). Positive = outward, negative = inward.",
                        "minimum": -45,
                        "maximum": 45
                    },
                    "right": {
                        "type": "number",
                        "description": "Right antenna position (-45 to 45 degrees). Positive = outward, negative = inward.",
                        "minimum": -45,
                        "maximum": 45
                    }
                },
                "required": ["left", "right"]
            }
        }
    },
    # Web search tool
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "搜索互联网获取最新信息。当你需要回答关于时事、新闻、最新技术、"
                "天气、体育比分等需要最新数据的问题时使用此工具。"
                "可以搜索事实、定义、解释等。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索查询字符串，描述你想要搜索的内容"
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "返回的最大结果数量（默认5，范围1-10）",
                        "default": 5,
                        "minimum": 1,
                        "maximum": 10
                    }
                },
                "required": ["query"]
            }
        }
    },
]


def get_tool_specs() -> list[dict]:
    """Get the list of tool specifications for OpenAI.
    
    Returns:
        List of tool specification dictionaries
    """
    return TOOL_SPECS


async def dispatch_tool_call(
    tool_name: str,
    arguments_json: str,
    deps: ToolDependencies,
) -> dict[str, Any]:
    """Dispatch a tool call to the appropriate handler.
    
    Args:
        tool_name: Name of the tool to execute
        arguments_json: JSON string of tool arguments
        deps: Tool dependencies
        
    Returns:
        Dictionary with tool result
    """
    try:
        args = json.loads(arguments_json) if arguments_json else {}
    except json.JSONDecodeError:
        return {"error": f"Invalid JSON arguments: {arguments_json}"}
    
    handlers = {
        "look": _handle_look,
        "camera": _handle_camera,
        "face_tracking": _handle_face_tracking,
        "dance": _handle_dance,
        "emotion": _handle_emotion,
        "stop_moves": _handle_stop_moves,
        "idle": _handle_idle,
        "turn_body": _handle_turn_body,
        "antennas": _handle_antennas,
        "web_search": _handle_web_search,
    }
    
    handler = handlers.get(tool_name)
    if handler is None:
        return {"error": f"Unknown tool: {tool_name}"}
    
    try:
        return await handler(args, deps)
    except Exception as e:
        logger.error("Tool '%s' failed: %s", tool_name, e, exc_info=True)
        return {"error": str(e)}


async def _handle_look(args: dict, deps: ToolDependencies) -> dict:
    """Handle the look tool."""
    from reachy_mini_openclaw.moves import HeadLookMove
    
    direction = args.get("direction", "front")
    
    try:
        # Get current pose for smooth transition
        _, current_ant = deps.robot.get_current_joint_positions()
        current_head = deps.robot.get_current_head_pose()
        
        move = HeadLookMove(
            direction=direction,
            start_pose=current_head,
            start_antennas=tuple(current_ant),
            duration=1.0,
        )
        deps.movement_manager.queue_move(move)
        
        return {"status": "success", "direction": direction}
    except Exception as e:
        return {"error": str(e)}


async def _handle_camera(args: dict, deps: ToolDependencies) -> dict:
    """Handle the camera tool - capture image and get description.
    
    Uses local vision (SmolVLM2) if available, otherwise falls back to OpenClaw.
    """
    logger.info("Camera tool called, camera_worker=%s, vision_manager=%s", 
                deps.camera_worker is not None, deps.vision_manager is not None)
    
    if deps.camera_worker is None:
        logger.warning("Camera worker is None")
        return {"error": "Camera not available"}
    
    try:
        frame = deps.camera_worker.get_latest_frame()
        logger.info("Got frame from camera_worker: %s", frame is not None)
        
        if frame is None:
            # Try getting frame directly from robot as fallback
            logger.info("Trying direct robot camera access...")
            if deps.robot is not None:
                try:
                    frame = deps.robot.media.get_frame()
                    logger.info("Direct frame capture: %s", frame is not None)
                except Exception as e:
                    logger.error("Direct frame capture failed: %s", e)
        
        if frame is None:
            return {"error": "No frame available from camera"}
        
        logger.info("Got frame, shape=%s", frame.shape)
        
        # Option 1: Use local vision processor (SmolVLM2) if available
        if deps.vision_manager is not None:
            logger.info("Using local vision processor (SmolVLM2)...")
            description = deps.vision_manager.process_now(
                "Describe what you see in this image. Be specific about people, objects, and the environment. Keep it concise (2-3 sentences)."
            )
            if description and not description.startswith(("Vision", "Failed", "Error", "GPU", "No camera")):
                logger.info("Local vision response: %s", description[:100])
                return {
                    "status": "success",
                    "description": description,
                    "source": "local_vision"
                }
            else:
                logger.warning("Local vision failed: %s", description)
        
        # Option 2: Fall back to OpenClaw for vision analysis
        if deps.openclaw_bridge is not None and deps.openclaw_bridge.is_connected:
            logger.info("Using OpenClaw for vision analysis...")
            import cv2
            _, buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            b64_image = base64.b64encode(buffer).decode('utf-8')
            
            response = await deps.openclaw_bridge.chat(
                "Describe what you see in this image. Be specific about people, objects, and the environment. Keep it concise (2-3 sentences).",
                image_b64=b64_image,
                system_context="You are looking through your robot camera. Describe what you see naturally, as if you're the one looking.",
            )
            if response.content and not response.error:
                logger.info("OpenClaw vision response: %s", response.content[:100])
                return {
                    "status": "success",
                    "description": response.content,
                    "source": "openclaw"
                }
            else:
                logger.warning("OpenClaw vision failed: %s", response.error)
        
        # Fallback if neither is available
        return {
            "status": "partial",
            "description": "I captured an image but couldn't analyze it. No vision processing available."
        }
    except Exception as e:
        logger.error("Camera tool error: %s", e, exc_info=True)
        return {"error": str(e)}


async def _handle_face_tracking(args: dict, deps: ToolDependencies) -> dict:
    """Handle face tracking toggle."""
    enabled = args.get("enabled", False)
    
    if deps.camera_worker is None:
        return {"error": "Camera not available for face tracking"}
    
    try:
        # Check if head tracker is available
        if deps.camera_worker.head_tracker is None:
            return {"error": "Face tracking not available - no head tracker initialized"}
        
        deps.camera_worker.set_head_tracking_enabled(enabled)
        return {"status": "success", "face_tracking": enabled}
    except Exception as e:
        return {"error": str(e)}


async def _handle_dance(args: dict, deps: ToolDependencies) -> dict:
    """Handle dance tool using DanceQueueMove from conversation_app approach."""
    from reachy_mini_openclaw.moves import DanceQueueMove
    
    dance_name = args.get("dance_name", "happy")
    
    # If dance library is available, use DanceQueueMove
    if DANCE_LIBRARY_AVAILABLE:
        try:
            # Check if dance exists
            if dance_name not in AVAILABLE_MOVES:
                available = list(AVAILABLE_MOVES.keys())
                # Try random if not found
                import random
                dance_name = random.choice(available)
                logger.info(f"Dance '{args.get('dance_name')}' not found, using random: {dance_name}")
            
            dance_move = DanceQueueMove(dance_name)
            deps.movement_manager.queue_move(dance_move)
            logger.info(f"Queued dance: {dance_name}")
            return {"status": "success", "dance": dance_name, "source": "dance_library"}
        except Exception as e:
            logger.error(f"DanceQueueMove failed: {e}")
            # Fall through to fallback
    else:
        logger.debug("Dance library not available, using fallback")
    
    # Fallback: simple head movement sequence
    try:
        from reachy_mini_openclaw.moves import HeadLookMove
        
        _, current_ant = deps.robot.get_current_joint_positions()
        current_head = deps.robot.get_current_head_pose()
        
        # Create a simple dance-like sequence
        for direction in ["up", "left", "right", "front"]:
            move = HeadLookMove(
                direction=direction,
                start_pose=current_head,
                start_antennas=tuple(current_ant),
                duration=0.4,
            )
            deps.movement_manager.queue_move(move)
        
        return {"status": "success", "dance": dance_name, "source": "fallback"}
    except Exception as e:
        logger.error(f"Dance fallback failed: {e}")
        return {"error": str(e)}


async def _handle_emotion(args: dict, deps: ToolDependencies) -> dict:
    """Handle emotion expression using EmotionQueueMove from conversation_app approach."""
    from reachy_mini_openclaw.moves import EmotionQueueMove

    emotion_name = args.get("emotion_name", "cheerful1")

    # If emotion library is available, use EmotionQueueMove
    if EMOTION_LIBRARY_AVAILABLE and RECORDED_MOVES is not None:
        try:
            # Check if emotion exists
            available_emotions = RECORDED_MOVES.list_moves()
            if emotion_name in available_emotions:
                emotion_move = EmotionQueueMove(emotion_name, RECORDED_MOVES)
                deps.movement_manager.queue_move(emotion_move)
                logger.info(f"Queued emotion: {emotion_name}")
                return {"status": "success", "emotion": emotion_name, "source": "emotion_library"}
            else:
                # Try to find similar emotions
                logger.warning(f"Emotion '{emotion_name}' not in library (available: {len(available_emotions)} emotions)")
                # Provide helpful error message with similar emotions
                similar = [e for e in available_emotions if emotion_name.lower() in e.lower() or e.lower() in emotion_name.lower()]
                if similar:
                    return {"status": "partial", "message": f"Emotion '{emotion_name}' not found. Did you mean: {similar[:5]}?"}
                return {"status": "error", "message": f"Emotion '{emotion_name}' not found. Available emotions: {', '.join(available_emotions[:10])}..."}
        except Exception as e:
            logger.error(f"EmotionQueueMove failed: {e}")
            return {"error": f"Failed to play emotion: {str(e)}"}
    else:
        return {"error": "Emotion library not available"}


async def _handle_stop_moves(args: dict, deps: ToolDependencies) -> dict:
    """Stop all movements."""
    deps.movement_manager.clear_move_queue()
    return {"status": "success", "message": "All movements stopped"}


async def _handle_idle(args: dict, deps: ToolDependencies) -> dict:
    """Do nothing - explicitly stay idle."""
    return {"status": "success", "message": "Staying idle"}


async def _handle_turn_body(args: dict, deps: ToolDependencies) -> dict:
    """Handle turning the robot's body."""
    direction = args.get("direction", "front")
    
    # Map direction to body yaw angle (degrees)
    angles = {
        "left": 30.0,
        "right": -30.0,
        "front": 0.0,
    }
    body_yaw = angles.get(direction, 0.0)
    
    try:
        # Move body using goto_target with body_yaw parameter
        current_head = deps.robot.get_current_head_pose()
        _, current_ant = deps.robot.get_current_joint_positions()
        
        deps.robot.goto_target(
            head=current_head,
            antennas=list(current_ant),
            duration=1.0,
            body_yaw=body_yaw,
        )
        
        return {"status": "success", "direction": direction, "body_yaw": body_yaw}
    except Exception as e:
        logger.error("turn_body failed: %s", e)
        return {"error": str(e)}


async def _handle_antennas(args: dict, deps: ToolDependencies) -> dict:
    """Handle moving the antennas."""
    left_pos = float(args.get("left", 0))
    right_pos = float(args.get("right", 0))
    
    # Clamp values to valid range
    left_pos = max(-45, min(45, left_pos))
    right_pos = max(-45, min(45, right_pos))
    
    try:
        # Get current head pose for smooth transition
        current_head = deps.robot.get_current_head_pose()
        
        # Move to position with new antenna values
        deps.robot.goto_target(
            head=current_head,
            antennas=[left_pos, right_pos],
            duration=0.5,
        )
        
        logger.info("Antennas moved: left=%.1f, right=%.1f", left_pos, right_pos)
        return {"status": "success", "left": left_pos, "right": right_pos}
    except Exception as e:
        logger.error("antennas failed: %s", e)
        return {"error": str(e)}


async def _handle_web_search(args: dict, deps: ToolDependencies) -> dict:
    """Handle web search tool.

    Args:
        args: Tool arguments containing 'query' and optionally 'max_results'
        deps: Tool dependencies (not used for web search)

    Returns:
        Search results as a dictionary
    """
    from reachy_mini_openclaw.tools.web_search import execute_web_search

    query = args.get("query", "")
    max_results = args.get("max_results", 5)

    if not query:
        return {"error": "Query parameter is required"}

    try:
        # Execute web search
        result_text = await execute_web_search(query, max_results)
        return {"result": result_text, "query": query}
    except Exception as e:
        logger.error("web_search failed: %s", e, exc_info=True)
        return {"error": str(e)}
