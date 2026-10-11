"""Real captured S29 pages, with all actual controls stubbed out."""
import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context

PAGES = ('oct02_3v3_defeat_notice.png', 'oct02_manual_3v3_result_stable1.png',
         'oct02_manual_3v3_result_stable2.png', 'oct02_manual_3v3_result_stable3.png')
NAMES = ('3v3_result_notice', '3v3_result_progress', '3v3_result_personal', '3v3_settlement')


@pytest.mark.parametrize('index', range(4))
def test_complete_results_are_exclusive_and_not_combat(native, index):
    image = frame(PAGES[index])
    def check(reco):
        for i, name in enumerate(NAMES):
            r = reco('玩法_' + name, image)
            assert r.hit == (i == index), (name, r.raw_detail)
        assert not reco('玩法_hud', image).hit
    in_native_context(native, image, check)


@pytest.mark.parametrize('index', range(3))
def test_each_result_component_is_required(native, graph, index):
    image = frame(PAGES[index]); name = '玩法_' + NAMES[index]
    component_name = '玩法_3v3_result_defeat_notice' if index == 0 else name
    def check(reco):
        assert reco(name, image).hit
        for part in graph[component_name]['recognition']['param']['all_of']:
            param = graph[part]['recognition']['param']
            leaves = param.get('any_of', [part])
            masked = image.copy()
            for leaf in leaves:
                x, y, w, h = graph[leaf]['recognition']['param']['roi']
                masked[y:y+h, x:x+w] = 0
            assert not reco(name, masked).hit, part
    in_native_context(native, image, check)


@pytest.mark.parametrize('file', ['shop_d_dialog.png', 'oct02_3v3_flame_map.png',
                                  'oct02_r124_s29_daily_probe.png', 'goal_narrow_final_result_stable.png'])
def test_unrelated_surfaces_never_authorize_3v3_intermediate_buttons(native, file):
    image = frame(file)
    def check(reco):
        for name in NAMES[:3]: assert not reco('玩法_' + name, image).hit
    in_native_context(native, image, check)


def test_actual_flame_map_has_page_difficulty_exact_map_and_finish(native, graph):
    image = frame('oct02_3v3_flame_map.png')
    def check(reco):
        for name in ('3v3_map_page','beginner','map_炎之窟','3v3_finish'):
            r = reco('玩法_' + name, image)
            assert r.hit, (name, r.raw_detail)
        for name in ('difficult','map_樱之谷','map_暗之狱','map_鸦之巢','map_雾隐湖'):
            assert not reco('玩法_' + name, image).hit
    in_native_context(native, image, check)


def test_real_four_page_sequence_uses_each_own_button_and_only_final_receipt(native):
    import time
    from types import SimpleNamespace
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.three_v_three_results import advance, finish
    images = [frame(n) for n in PAGES]
    calls = []; receipts = []; position = [0]
    s = SimpleNamespace(ready=lambda *a: None, deadline=time.monotonic()+60,
                        capture=lambda: images[position[0]], block_gestures=lambda *a: None)
    def click(x, y):
        calls.append((position[0], x, y))
        if position[0] == 0: assert 510 <= x <= 770 and 670 <= y <= 713
        elif position[0] in (1, 2): assert 1090 <= x <= 1173 and 581 <= y <= 622
        else: assert 1064 <= x <= 1242 and 638 <= y <= 716
        position[0] = min(3, position[0]+1)
        return True
    s.click = click
    def receipt(task, image, label):
        assert image is images[3] and task == '3v3' and label == 'settlement'
        receipts.append(label)
        return {'label':label}
    def check(reco):
        f = GameplayFlow(s, reco, journal=SimpleNamespace(record_receipt=receipt), pause=lambda: None)
        assert advance(f, time.monotonic()+60, battle_seen=True) == 3
        # This test does not prove device arrival; it proves the final fresh
        # action's complete recognition and target. Device execution follows.
        f.wait = lambda name, seconds: None
        finish(f)
    in_native_context(native, images[0], check)
    assert len(calls) == 4 and receipts == ['settlement']
