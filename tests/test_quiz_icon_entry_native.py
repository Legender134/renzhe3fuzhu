"""Recorded arena page proves the fixed quiz icon target; no device actions."""
from pathlib import Path

import pytest

from test_gameplay_visuals import frame, in_native_context, native as base_native


PAGE = '离线问答竞技场页面'
LABEL = '离线问答入口字样'
TARGET = '离线问答入口图标内点'
ENTRY = '离线问答入口'


@pytest.fixture(scope='module')
def native(base_native):
    root = Path(__file__).resolve().parents[1]
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(root / 'scripts'))
        from prepare_vendor import free_graphs
        graph = free_graphs(root / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['老板娘问答']
    assert base_native.resource.override_pipeline(graph)
    return base_native


def test_native_actual_arena_page_targets_only_the_verified_fan_interior(native):
    image = frame('goal_quiz_icon_manual_arena.png')

    def check(reco):
        for name in (PAGE, LABEL, TARGET, ENTRY):
            result = reco(name, image)
            print('quiz-entry', name, result.hit, list(result.box) if result.hit else None, flush=True)
            assert result.hit is True, name
        assert list(reco(ENTRY, image).box) == [1077, 35, 2, 1]

    in_native_context(native, image, check)


def test_native_missing_label_or_already_entered_page_never_authorizes_entry(native):
    arena = frame('goal_quiz_icon_manual_arena.png')
    masked = arena.copy()
    masked[47:117, 1011:1165] = 0
    entered = frame('goal_quiz_icon_manual_entered.png')

    def check(reco):
        assert reco(TARGET, masked).hit is True
        assert reco(PAGE, masked).hit is False
        assert reco(LABEL, masked).hit is False
        assert reco(ENTRY, masked).hit is False
        assert reco(TARGET, entered).hit is True
        assert reco(LABEL, entered).hit is False
        assert reco(ENTRY, entered).hit is False

    in_native_context(native, arena, check)
