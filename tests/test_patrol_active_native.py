"""Actual started patrol sample; run only in a root-assigned native window."""
from pathlib import Path
import pytest
from test_gameplay_visuals import native as base_native, frame, in_native_context

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def native(base_native):
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT / 'scripts'))
        from resource_graphs import resource_graphs
        graph = resource_graphs(ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['预算资源']
    assert base_native.resource.override_pipeline(graph)
    return base_native


def test_actual_started_patrol_countdown_is_complete_and_not_a_restart(native):
    image = frame('goal_capped_patrol_receipt_failed.png')
    def check(reco):
        assert reco('预算_patrol_active_countdown', image).hit
        assert reco('预算_patrol_active', image).hit
        for node in ('patrol_active_legacy', 'patrol_finished', 'patrol_start_2h', 'enter_patrol'):
            assert not reco('预算_' + node, image).hit, node
    in_native_context(native, image, check)


@pytest.mark.parametrize('roi', [[90, 0, 265, 100], [877, 641, 150, 40],
                                [877, 677, 135, 28], [1120, 650, 105, 42]])
def test_each_missing_started_state_component_rejects_active(native, roi):
    image = frame('goal_capped_patrol_receipt_failed.png')
    x, y, w, h = roi; image[y:y+h, x:x+w] = 0
    assert not in_native_context(native, image, lambda r: r('预算_patrol_active', image).hit), roi


@pytest.mark.parametrize('file', ['../task3-device/02-patrol-entry.png',
                                 '../daily-bounty-20260907/patrol_2h_restored.png',
                                 '../daily-bounty-20260907/patrol_4h.png',
                                 'goal_quiz_glow_reward_stale.png'])
def test_idle_selection_and_unrelated_popup_are_not_started_patrol(native, file):
    image = frame(file)
    assert not in_native_context(native, image, lambda r: r('预算_patrol_active', image).hit), file
