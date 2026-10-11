"""The observed narrow panel is an inspection, never a claim or daily win."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.visual_flow import FlowStopped

RULES = ('赛季开启时每日5:00刷新一个宝箱，至多可以积累3个',
         '宝箱，获得胜利可以解锁一个宝箱奖励。')
SLOTS = ('left', 'middle', 'right')


def add_narrow_scenes(s, journal, lobby='lobby', boxes=None):
    """Independent full-frame observations for the existing duel fixture."""
    if not hasattr(s, 'texts'):
        s.texts = {}
    s.scenes[lobby].update({'narrow_lobby', 'narrow_daily_lobby', 'narrow_daily_open'})
    panel = {'narrow_daily_panel', 'narrow_daily_title', 'narrow_daily_close'}
    for index, rule in enumerate(RULES, 1):
        key = 'narrow_daily_rule_'+str(index)
        panel.add(key); s.texts[('narrow_panel', key)] = rule
    for slot in SLOTS:
        panel.update({'narrow_daily_'+slot+'_icon', 'narrow_daily_'+slot+'_quantity'})
        s.texts[('narrow_panel', 'narrow_daily_'+slot+'_quantity')] = '1'
    s.scenes['narrow_panel'] = panel
    s.transitions[(lobby, 'narrow_daily_open')] = 'narrow_panel'
    s.transitions[('narrow_panel', 'narrow_daily_close')] = lobby
    if boxes is not None:
        boxes.update({'narrow_daily_open': (480, 450, 20, 20),
                      'narrow_daily_close': (520, 450, 20, 20)})
    original = s.recognize
    def recognize(name, image):
        key = name.removeprefix('玩法_')
        if key == 'pve_navigation_guard':
            return SimpleNamespace(hit=bool({'friend_overlay', 'pause_dialog', 'unknown_dialog',
                'pve_revive', 'navigation_revive'} & s.scenes[image]), box=None)
        result = original(name, image)
        if result.hit and (image, key) in s.texts:
            result.filtered_results = [SimpleNamespace(text=s.texts[(image, key)])]
        return result
    s.recognize = recognize
    journal.diagnostics = []
    def diagnostic(image):
        journal.diagnostics.append(image)
        return dict(run_id='a'*32, path='diagnostics/current-'+str(len(journal.diagnostics))+'.png', sha256='b'*64)
    journal.record_diagnostic = diagnostic


def make_panel():
    from test_pve_modes import Session, Journal
    from ninja_daily.duel_modes import GameplayFlow
    s = Session(); s.scene = 'lobby'; s.scenes = {'lobby': {'narrow_lobby'}}
    j = Journal(); add_narrow_scenes(s, j)
    f = GameplayFlow(s, s.recognize, journal=j, pause=s.pause, now=lambda:s.clock)
    return s, f, j


def read(flow, phase='before'):
    from ninja_daily.daily_objectives import read_narrow_rewards
    return read_narrow_rewards(flow, phase)


def test_read_closes_only_panel_and_persists_current_frame_not_receipt():
    s, f, j = make_panel(); result = read(f)
    assert s.calls == [('lobby', 'narrow_daily_open'), ('narrow_panel', 'narrow_daily_close')]
    assert s.scene == 'lobby' and j.diagnostics == ['narrow_panel'] and not j.receipts
    assert result['inspection_complete'] and result['success'] and result['phase'] == 'before'
    assert result['rule'] == dict(daily_refill=1, max_stored=3, wins_per_unlock=1, refresh_time='05:00')
    assert result['visible_slot_count'] == 3
    assert result['claimable_count'] == result['claimed_count'] == result['unlocked_count'] == 'unknown'
    assert result['slots'] == [dict(id=slot, presence='observed', quantity=1,
        claimability='unknown', unlock_state='unknown', claimed='unknown') for slot in SLOTS]
    assert any(e['kind']=='diagnostic' and not e['success'] and e['sha256']=='b'*64
               and e['path'].startswith('diagnostics/') for e in f.evidence)


@pytest.mark.parametrize('missing', ['panel', 'rule_1', 'rule_2',
    *[slot+'_'+part for slot in SLOTS for part in ('icon', 'quantity')]])
def test_missing_full_panel_rule_or_any_slot_never_closes_or_claims(missing):
    s, f, j = make_panel(); s.scenes['narrow_panel'].remove('narrow_daily_'+missing)
    with pytest.raises(FlowStopped): read(f)
    assert s.calls == [('lobby', 'narrow_daily_open')] and not j.receipts
    assert not any(e.get('inspection_complete') for e in f.evidence)


@pytest.mark.parametrize('node,text', [('rule_1', RULES[0].replace('3个','4个')),
    ('rule_2', RULES[1].replace('胜利','失败')), ('left_quantity','2'), ('middle_quantity','10'),
    ('right_quantity','x1 x1')])
def test_unobserved_rule_or_quantity_cannot_be_normalized_to_known_state(node, text):
    s, f, j = make_panel(); s.texts[('narrow_panel','narrow_daily_'+node)] = text
    with pytest.raises(FlowStopped): read(f)
    assert s.calls == [('lobby', 'narrow_daily_open')] and not j.receipts


def test_duplicate_same_slot_template_matches_are_not_one_visible_slot():
    s, f, j = make_panel(); original = f.recognize
    def recognize(name, image):
        result = original(name, image)
        if name == '玩法_narrow_daily_middle_icon' and result.hit:
            result.filtered_results *= 2
        return result
    f.recognize = recognize
    with pytest.raises(FlowStopped, match='歧义'): read(f)
    assert s.calls == [('lobby', 'narrow_daily_open')] and not j.receipts


@pytest.mark.parametrize('detail', [None, SimpleNamespace(hit=None), SimpleNamespace(hit=1),
    SimpleNamespace(hit=True, box=None), SimpleNamespace(hit=True, box=(-1,0,20,20))])
@pytest.mark.parametrize('guard', ['pve_navigation_guard', 'narrow_daily_detail'])
def test_strict_boolean_guards_block_before_any_gesture_even_without_box(guard, detail):
    s, f, j = make_panel(); original = f.recognize
    f.recognize = lambda name, image: detail if name == '玩法_'+guard else original(name,image)
    with pytest.raises(FlowStopped): read(f)
    assert not s.calls and not j.receipts and not j.diagnostics


def test_details_or_overlay_appearing_on_fresh_close_prevent_close():
    s, f, j = make_panel(); original = j.record_diagnostic
    def diagnostic(image):
        value = original(image); s.scenes['narrow_panel'].add('narrow_daily_detail'); return value
    j.record_diagnostic = diagnostic
    with pytest.raises(FlowStopped): read(f)
    assert s.calls == [('lobby', 'narrow_daily_open')] and j.diagnostics == ['narrow_panel']
    assert not any(e.get('inspection_complete') for e in f.evidence)


def test_second_new_frame_cannot_reuse_first_slot_proof():
    s, f, j = make_panel(); original = s.capture; panels = 0
    def capture():
        nonlocal panels
        image = original()
        if image == 'narrow_panel':
            panels += 1
            if panels == 3: s.scenes[image].discard('narrow_daily_right_icon')
        return image
    s.capture = capture
    with pytest.raises(FlowStopped): read(f)
    assert panels >= 3 and s.calls == [('lobby', 'narrow_daily_open')] and not j.receipts


@pytest.mark.parametrize('failure', ['missing', 'save'])
def test_diagnostic_is_required_and_save_failure_never_marks_check_complete(failure):
    s, f, j = make_panel()
    if failure == 'missing': j.record_diagnostic = None
    else: j.record_diagnostic = lambda image: (_ for _ in ()).throw(RuntimeError('disk full'))
    with pytest.raises(RuntimeError if failure=='save' else FlowStopped): read(f)
    assert not any(e.get('inspection_complete') for e in f.evidence) and not j.receipts
    assert s.calls == ([] if failure=='missing' else [('lobby','narrow_daily_open')])


def test_unproved_return_does_not_turn_inspection_into_completion():
    s, f, j = make_panel(); s.transitions[('narrow_panel','narrow_daily_close')]='narrow_panel'
    with pytest.raises(FlowStopped): read(f)
    assert len(s.calls)==2 and not j.receipts and j.diagnostics==['narrow_panel']
    assert not any(e.get('inspection_complete') for e in f.evidence)


@pytest.mark.parametrize('phase', ['open', 'close'])
def test_lobby_visible_behind_reward_panel_cannot_authorize_open_or_ack_close(phase):
    s, f, j = make_panel()
    if phase=='open':
        s.scenes['lobby'].update({'narrow_daily_panel','narrow_daily_title'})
    else:
        s.scenes['narrow_panel'].add('narrow_daily_lobby')
        s.transitions[('narrow_panel','narrow_daily_close')]='narrow_panel'
    with pytest.raises(FlowStopped): read(f)
    assert len(s.calls)==(0 if phase=='open' else 2)
    assert not any(e.get('inspection_complete') for e in f.evidence)


def test_fresh_close_age_preserves_diagnostic_but_dispatches_no_close():
    from ninja_daily.visual_flow import StalePreAction
    s, f, j = make_panel(); original = f.recognize
    def recognize(name, image):
        result = original(name, image)
        if name == '玩法_narrow_daily_close': s.clock += 1.8
        return result
    f.recognize = recognize
    with pytest.raises(StalePreAction): read(f)
    assert s.calls==[('lobby','narrow_daily_open')] and j.diagnostics==['narrow_panel']


def test_bad_phase_does_not_open_panel():
    s, f, j = make_panel()
    with pytest.raises(ValueError): read(f, 'win')
    assert not s.calls


def test_current_panel_png_uses_real_active_journal_without_changing_receipts_or_budget(tmp_path):
    import hashlib
    from copy import deepcopy
    import numpy as np
    from ninja_daily.journal import Journal
    s, f, _ = make_panel()
    images={name:np.full((720,1280,3), index+20, dtype=np.uint8)
            for index,name in enumerate(s.scenes)}
    identify={id(image):name for name,image in images.items()}
    original=s.capture; s.capture=lambda:images[original()]
    f.recognize=lambda name,image:s.recognize(name,identify[id(image)])
    j=Journal(tmp_path/'journal'); run=j.start_run({'tasks':['narrow']}); f.journal=j
    before=deepcopy(j.data); result=read(f)
    evidence=next(e for e in f.evidence if e['kind']=='diagnostic')
    payload=(j.root/evidence['path']).read_bytes()
    assert payload.startswith(b'\x89PNG') and hashlib.sha256(payload).hexdigest()==evidence['sha256']
    assert evidence['run_id']==run['run_id'] and j.data==before and result['inspection_complete']


def test_open_public_mode_checks_before_and_after_each_real_settlement():
    from test_duel_modes import make
    s, f, p, j, ledger = make('narrow', 3); result = f.run(p)
    assert result['state']=='completed' and s.scene=='home' and len(j.receipts)==3
    checks=[e for e in result['evidence'] if e.get('name')=='玩法_narrow_daily_objectives']
    assert [e['phase'] for e in checks]==['before','after','after','after']
    assert [e['completed_runs'] for e in checks]==[0,1,2,3]
    assert len(j.diagnostics)==4 and ledger.snapshot()['actions']==[]
    assert '不代表胜利、每日任务或全部奖励完成' in result['reason']


def test_closed_narrow_still_inspects_but_never_matches_or_completes_daily():
    from test_duel_modes import make
    s, f, p, j, ledger = make('narrow'); s.scenes['narrow'].add('narrow_closed')
    result=f.run(p)
    assert result['state']=='skipped' and s.scene=='home' and not j.receipts
    assert len(j.diagnostics)==1 and ('narrow','narrow_start') not in s.calls
    assert any(e.get('inspection_complete') for e in result['evidence'])


def test_narrow_graph_has_only_observed_inspection_targets(monkeypatch):
    root=Path(__file__).resolve().parents[1]; monkeypatch.syspath_prepend(str(root/'scripts'))
    from duel_daily_graphs import duel_daily_graphs
    graph={n:v for n,v in duel_daily_graphs()['决斗每日目标'].items() if n.startswith('玩法_narrow_daily_')}
    assert graph
    assert all(n['action']['type']=='DoNothing' and not n['next'] and not n['on_error'] for n in graph.values())
    assert not any('claim' in n or 'match' in n or 'confirm' in n for n in graph)
    for slot in SLOTS:
        node=graph['玩法_narrow_daily_'+slot+'_icon']['recognition']
        assert node['type']=='TemplateMatch' and node['param']['template']==['决胜狭路亮色宝箱.png']
        assert '玩法_narrow_daily_'+slot+'_quantity' in graph['玩法_narrow_daily_panel']['recognition']['param']['all_of']
        assert graph['玩法_narrow_daily_'+slot+'_quantity']['recognition']['param']['expected']==['^1$']
    assert graph['玩法_narrow_daily_open']['recognition']['param']['all_of']==['玩法_narrow_daily_lobby','玩法_narrow_daily_entry_label']
    assert graph['玩法_narrow_daily_close']['recognition']['param']['all_of']==['玩法_narrow_daily_close_identity','玩法_narrow_daily_close_x']
