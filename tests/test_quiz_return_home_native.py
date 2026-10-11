import importlib.util
import time
from pathlib import Path

import pytest

from test_gameplay_visuals import frame, in_native_context, native, probe


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46"


def candidate(native):
    spec = importlib.util.spec_from_file_location("quiz_return_home_candidate", ROOT / "scripts/gameplay_graphs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    graph = module.gameplay_graphs(SOURCE)["扩展玩法"]
    assert native.resource.override_pipeline(graph)
    return graph


@pytest.mark.parametrize("file", [
    "goal_quiz_remainder_final_failure.png",
    "goal_unknown_ready_home.png",
    "gathering_return_home2.png",
])
def test_actual_clean_home_frames_satisfy_strict_shared_context(native, file):
    candidate(native)
    assert probe(native, "home", frame(file))


@pytest.mark.parametrize("file", [
    "goal_unknown_signin_closed_unclaimed.png",
    "goal_unknown_launch_stopped.png",
    "goal_unknown_home_after_event.png",
    "goal_unknown_league_close_r3.png",
    "goal_quiz_remainder_observe_02.png",
    "goal_quiz_icon_manual_arena.png",
    "goal_quiz_remainder_observe_03.png",
])
def test_modal_and_nonhome_frames_never_satisfy_shared_home(native, file):
    candidate(native)
    assert not probe(native, "home", frame(file))


@pytest.mark.parametrize("target,file", [
    ("home_duel", "goal_quiz_remainder_final_failure.png"),
    ("home_family", "expanded_family_fix2_after.png"),
])
def test_warm_strict_home_actions_keep_original_target_and_freshness(native, target, file):
    candidate(native)
    image = frame(file)
    calls = []

    class Session:
        def ready(self, *args): pass
        def capture(self): return image
        def click(self, x, y): calls.append((x, y)); return True

    def check(recognize):
        from ninja_daily.visual_flow import GuardedVisualFlow
        flow = GuardedVisualFlow(Session(), recognize, pause=lambda: None)
        flow.wait("home")
        began = time.monotonic()
        assert flow.act(target, ("home",))
        assert time.monotonic() - began < 1.7

    in_native_context(native, image, check)
    assert len(calls) == 1
