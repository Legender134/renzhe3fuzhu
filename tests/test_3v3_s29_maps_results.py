"""Current S29 map gate and the complete four-page loss sequence."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.three_v_three_results import advance
from ninja_daily.visual_flow import FlowStopped
from ninja_daily.gameplay import resolve_gameplay, validate_callback_plan
from test_duel_modes import make, BOX


def results():
    s, f, p, j, ledger = make('3v3')
    s.scene = 'run'
    for index, stage in enumerate(('notice', 'progress', 'personal')):
        target = '3v3_' + stage + '_continue'
        BOX[target] = (300 + index * 40, 400, 20, 20)
        s.scenes[stage] = {'3v3_result_' + stage, target}
        s.transitions[(stage, target)] = ('progress', 'personal', 'score')[index]
    s.transitions[('run', 'jump')] = 'notice'
    return s, f, j


def test_s29_maps_are_difficulty_specific_and_exact():
    beginner = resolve_gameplay('3v3', {})
    difficult = resolve_gameplay('3v3', {'难度': '困难四图'})
    assert '炎之窟' in beginner['maps'] and '炎之窟' in difficult['maps']
    assert '暗之狱' in beginner['maps'] and '暗之狱' not in difficult['maps']
    for p in (beginner, difficult):
        validate_callback_plan(dict(task='3v3', **p))
        with pytest.raises(ValueError):
            validate_callback_plan(dict(task='3v3', **{**p, 'maps': p['maps'] + ['热带林']}))


@pytest.mark.parametrize('difficulty', ['新手', '困难四图'])
def test_observed_flame_map_is_accepted_only_after_complete_map_and_difficulty(difficulty):
    s, f, p, j, _ = make('3v3', options={'难度': difficulty})
    s.scene = '3v3'
    s.scenes['map'].remove('map_樱之谷')
    s.scenes['map'].add('map_炎之窟')
    assert f.team_prepare(p) == '炎之窟'
    assert s.calls[-1] == ('map', '3v3_finish') and not j.receipts


@pytest.mark.parametrize('problem', ['unknown', 'ambiguous', 'wrong_difficulty'])
def test_map_gate_does_not_guess(problem):
    s, f, p, j, _ = make('3v3')
    s.scene = '3v3'
    if problem == 'unknown': s.scenes['map'].remove('map_樱之谷')
    elif problem == 'ambiguous': s.scenes['map'].add('map_炎之窟')
    else: s.scenes['map'].remove('difficult')
    with pytest.raises(FlowStopped): f.team_prepare(p)
    assert ('map', '3v3_finish') not in s.calls and not j.receipts


def test_loss_sequence_saves_only_final_score_once():
    s, f, j = results()
    BattleFlow(f).run('3v3', seconds=60)
    assert s.calls == [('run', 'jump'), ('notice', '3v3_notice_continue'),
                       ('progress', '3v3_progress_continue'), ('personal', '3v3_personal_continue')]
    assert j.receipts == [dict(task='3v3', image='score', label='settlement')]
    assert not f.battle_active


@pytest.mark.parametrize('page', ['notice', 'progress', 'personal', 'score'])
def test_cold_start_on_result_never_claims_current_battle(page):
    s, f, j = results(); s.scene = page
    with pytest.raises(FlowStopped, match='本局战斗'): BattleFlow(f).run('3v3', seconds=60)
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('page', ['notice', 'progress', 'personal', 'score'])
@pytest.mark.parametrize('danger', ['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_result_overlay_blocks_input_and_receipt(page, danger):
    s, f, j = results(); s.scenes[page].add(danger)
    with pytest.raises(FlowStopped): BattleFlow(f).run('3v3', seconds=60)
    assert not j.receipts and not any(scene == page for scene, _ in s.calls)


@pytest.mark.parametrize('page', ['notice', 'progress', 'personal'])
def test_ack_is_never_repeated_and_animation_wait_is_bounded(page):
    s, f, j = results(); s.transitions[(page, '3v3_' + page + '_continue')] = page
    with pytest.raises(FlowStopped): BattleFlow(f).run('3v3', seconds=60)
    assert sum(scene == page for scene, _ in s.calls) == 1 and not j.receipts
    assert s.clock < 18


def test_unknown_animation_can_arrive_at_next_stage_without_input():
    s, f, j = results(); s.scenes['animation'] = set()
    s.transitions[('notice', '3v3_notice_continue')] = 'animation'
    pause = f.pause
    def animate():
        pause()
        if s.scene == 'animation' and s.clock > 4: s.scene = 'progress'
    f.pause = animate
    BattleFlow(f).run('3v3', seconds=60)
    assert len(j.receipts) == 1 and all(scene != 'animation' for scene, _ in s.calls)


def test_result_deadline_checked_after_fresh_dispatch_ready():
    s, f, j = results(); s.scene = 'notice'; ready = s.ready
    s.deadline = 100
    def late(gesture=False):
        if gesture: s.clock = 46
        ready(gesture)
    s.ready = late
    with pytest.raises((FlowStopped, RuntimeError)): advance(f, 60, battle_seen=True)
    assert not s.calls and not j.receipts and s.deadline == 100
