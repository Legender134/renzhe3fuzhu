"""Merged ranking guard: actual dialogs and explicit synthetic stop labels."""
from pathlib import Path

import pytest

from test_arena_rank_native import native, base_native, graph, FILES
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('filename,blocked', [
    ('expanded_arena_fix9_paused.png', True),
    ('expanded_fix10_arena_exit_dialog.png', True),
    ('goal_3v3_team_leave_confirmation_research.png', True),
    ('sep26_r54_last-5.png', False),
    *[(filename, False) for filename in FILES.values()],
])
def test_recorded_dialogs_and_rank_states(native, filename, blocked):
    image = frame(filename)
    in_native_context(native, image, lambda reco: _assert_guard(reco, image, blocked))


def _assert_guard(reco, image, blocked):
    assert reco('玩法_arena_rank_dialog_guard', image).hit is blocked


@pytest.mark.parametrize('phrase', [
    '继续游戏', '回到游戏', '重新开始', '退出游戏', '暂停', '提示', '温馨提示',
    '网络异常', '连接中断', '购买', '确认购买', '是否复活', '立即复活', '复活',
    '继续接力', '接力', '免费接力', '勾玉接力', '复活倒计时3秒',
])
def test_each_original_stop_phrase_remains_detectable(native, phrase):
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    font = next((p for p in (Path('C:/Windows/Fonts/msyh.ttc'),
                             Path('/mnt/c/Windows/Fonts/msyh.ttc')) if p.exists()), None)
    if font is None:
        pytest.skip('private Windows font unavailable')
    canvas = Image.new('RGB', (1280, 720), (220, 210, 180))
    ImageDraw.Draw(canvas).text((360, 350), phrase,
        font=ImageFont.truetype(str(font), 28), fill=(20, 20, 20))
    image = np.asarray(canvas)[:, :, ::-1].copy()
    in_native_context(native, image, lambda reco: _assert_guard(reco, image, True))


def test_union_keeps_threshold_model_and_encloses_all_old_crops(graph):
    params = graph['玩法_arena_rank_dialog_guard']['recognition']['param']
    assert params['threshold'] == .8 and params['model'] == 'pve_navigation'
    x, y, w, h = params['roi']
    for left, top, width, height in ((350, 130, 600, 530),
                                    (330, 160, 670, 440), (280, 180, 900, 515)):
        assert x <= left and y <= top and x+w >= left+width and y+h >= top+height
