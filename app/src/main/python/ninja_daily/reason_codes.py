"""Stable machine-readable reason codes with legacy Chinese prose compatibility."""
import re

ARENA_UNKNOWN_BATTLE_STOP = "arena_unknown_battle_stop"
ARENA_RESULT_CONFLICT_STOP = "arena_result_conflict_stop"
EXHAUSTED_REWARD = "exhausted_reward"
TASK_INTERRUPTED_IN_FLIGHT = "task_interrupted_in_flight"

LEGACY_REASON_TO_CODE = {
    "战斗页面未知，已停止后续动作。": ARENA_UNKNOWN_BATTLE_STOP,
    "竞技场结果与死亡或接力冲突，未继续。": ARENA_RESULT_CONFLICT_STOP,
}

_CODE_PATTERN = re.compile(r"^[a-z0-9_]+$")


def is_valid_reason_code(value):
    return isinstance(value, str) and bool(_CODE_PATTERN.fullmatch(value))


def infer_reason_code(reason, task_id=None):
    if not isinstance(reason, str) or not reason:
        return None
    if task_id in (None, "arena") and reason in LEGACY_REASON_TO_CODE:
        return LEGACY_REASON_TO_CODE[reason]
    return None


def matches_reason(result, *, expected_code, legacy_reason):
    if not isinstance(result, dict):
        return False
    code = result.get("reason_code")
    if code is not None:
        return code == expected_code
    return result.get("reason") == legacy_reason
