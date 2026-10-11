"""Actual free-chest shells and complete loot; all input is fake."""
import json
import pytest
from test_arena_free_chest import OPENING, READY, FINAL, P
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context
import test_arena_classic_chest_native as chest_chain


def test_native_actual_fire_opening_needs_all_shell_fields_but_cannot_confirm(native, graph):
    image = frame(OPENING)
    def check(reco):
        for name in graph[P+'best_chest_pending']['recognition']['param']['all_of']:
            result = reco(name, image)
            print('free-chest-opening', name, result.hit, json.dumps(result.raw_detail, ensure_ascii=False), flush=True)
            assert result.hit is True, name
            x,y,w,h = graph[name]['recognition']['param']['roi']
            missing = image.copy(); missing[y:y+h,x:x+w] = 0
            assert reco(P+'chest_pending', missing).hit is False, name
        assert reco(P+'chest_pending', image).hit is True
        no_item = image.copy(); no_item[485:540,520:765] = 0
        assert reco(P+'chest_pending', no_item).hit is True
        for current in (image, no_item):
            for name in (P+'chest', P+'chest_confirm', '玩法_arena_settlement', '玩法_arena_dismiss'):
                assert reco(name, current).hit is False, name
    in_native_context(native, image, check)


@pytest.mark.parametrize('file,kind', [(READY, 'best'), ('goal_arena_first_settlement.png', 'best'),
    ('goal_arena_score_animation_natural_end.png', 'classic'),
    ('goal_arena_gray_classic_chest_current.png', 'classic'),
    ('goal_arena_whole_current_1306.png', 'classic'), ('goal_arena_r5_bounded_diagnostic.png', 'classic')])
def test_native_complete_fire_and_prior_loot_keep_all_source_fields_and_button(native, graph, file, kind):
    image = frame(file)
    def check(reco):
        target = P+kind+'_chest'
        assert reco(target, image).hit is True
        assert reco(P+'chest_pending', image).hit is True
        result = reco(P+'chest_confirm', image)
        assert result.hit is True and list(result.box) == list(reco(P+'chest_button', image).box)
        assert reco('玩法_arena_settlement', image).hit is False
        for name in graph[target]['recognition']['param']['all_of']:
            x,y,w,h = graph[name]['recognition']['param']['roi']
            missing = image.copy(); missing[y:y+h,x:x+w] = 0
            assert reco(P+'chest_confirm', missing).hit is False, name
        print('free-chest-confirm-complete', file, result.box, flush=True)
    in_native_context(native, image, check)


def test_native_other_rewards_and_sources_never_gain_a_chest_shell_or_confirm(native):
    image = frame(OPENING)
    def check(reco):
        for file in ('shop_d_dialog.png','goal_family_blessing_actual_reward_current.png',
                     'goal_narrow_final_result_stable.png','arena_stable.png', FINAL,
                     'goal_arena_first_final_result.png','goal_black_frame_live2.png'):
            current = frame(file)
            assert reco(P+'chest_pending', current).hit is False, file
            assert reco(P+'chest_confirm', current).hit is False, file
    in_native_context(native, image, check)


def test_native_actual_fire_confirm_then_actual_manual_final_two_reads(native, tmp_path, monkeypatch):
    monkeypatch.setattr(chest_chain, 'CURRENT', READY)
    monkeypatch.setattr(chest_chain, 'FINAL', FINAL)
    # Same-run manually obtained successors; not an automatic #99 receipt.
    chest_chain.test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native, tmp_path)
