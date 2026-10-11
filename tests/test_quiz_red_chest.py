"""Red 30-answer chest uses the original transaction; scene ACKs are fake."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_quiz_weekly import make_weekly


def red_flow(**kwargs):
    return make_weekly(count=30, second_open=True, **kwargs)


def test_red_chest_one_claim_saved_reward_and_open_ack_before_return():
    session, flow, journal = red_flow()
    result = flow.run()
    assert result['state'] == 'completed' and session.scene == 'home'
    assert session.calls == [('quiz', 'quiz_weekly_claim_2'), ('reward2', 'quiz_weekly_reward_confirm'),
                             ('after2', 'quiz_weekly_back'), ('arena', 'back'), ('duel', 'back')]
    assert flow.attempted == {2}
    assert journal.receipts == [dict(task_id='quiz', image='reward2', label='reward')]
    claimed = [e for e in result['evidence'] if e.get('status') == 'claimed']
    assert len(claimed) == 1 and claimed[0]['slot'] == 2 and claimed[0]['threshold'] == 30
    assert claimed[0]['currency'] == '竞技币' and claimed[0]['amount'] == 400
    assert claimed[0]['weekly_correct'] == 30
    assert '红箱未处理' not in result['reason']


@pytest.mark.parametrize('count,opened,status', [(29, False, 'not_reached'), (30, True, 'already_open')])
def test_ineligible_or_already_open_red_chest_never_claims(count, opened, status):
    session, flow, journal = make_weekly(count=count, second_open=True, red_open=opened)
    result = flow.run()
    assert result['state'] == 'completed' and not flow.attempted and not journal.receipts
    assert not any('claim_' in name for _, name in session.calls)
    assert any(e.get('slot') == 2 and e.get('status') == status for e in result['evidence'])


@pytest.mark.parametrize('defect', ['unknown', 'ambiguous', 'glow', 'count', 'completed'])
def test_incomplete_red_preconditions_never_dispatch(defect):
    session, flow, journal = red_flow()
    if defect == 'unknown': session.scenes['quiz'].remove('quiz_weekly_closed_2')
    elif defect == 'ambiguous': session.scenes['quiz'].add('quiz_weekly_open_2')
    elif defect == 'glow': session.scenes['quiz'].remove('quiz_weekly_glow_2')
    elif defect == 'count': session.texts[('quiz', 'quiz_weekly_count')] = '3?'
    else: session.scenes['quiz'].remove('quiz_weekly_completed')
    with pytest.raises(Exception): flow.run()
    assert not session.calls and not flow.attempted and not journal.receipts


@pytest.mark.parametrize('defect', ['count', 'opened', 'glow', 'blue0', 'blue1', 'blue_ambiguous',
                                  'guard', 'guard_nonbool', 'cancel', 'stale'])
def test_red_claim_reproves_every_condition_on_its_action_frame(defect):
    session, flow, journal = red_flow()
    capture = session.capture
    captures = 0
    def next_frame():
        nonlocal captures
        captures += 1
        if captures == 2:
            if defect == 'count': session.texts[('quiz', 'quiz_weekly_count')] = '31'
            elif defect == 'opened':
                session.scenes['quiz'].remove('quiz_weekly_closed_2')
                session.scenes['quiz'].add('quiz_weekly_open_2')
            elif defect == 'glow': session.scenes['quiz'].remove('quiz_weekly_glow_2')
            elif defect.startswith('blue'):
                slot = '1' if defect == 'blue1' else '0'
                if defect != 'blue_ambiguous': session.scenes['quiz'].remove('quiz_weekly_open_' + slot)
                session.scenes['quiz'].add('quiz_weekly_closed_' + slot)
            elif defect == 'cancel': session.cancel = True
        return capture()
    session.capture = next_frame
    recognize = flow.recognize
    def changed(name, image):
        if captures >= 2:
            if name == '玩法_pve_navigation_guard' and defect in ('guard', 'guard_nonbool'):
                return SimpleNamespace(hit=True if defect == 'guard' else 1, box=None)
            if name == '玩法_quiz_weekly_claim_2' and defect == 'stale': session.clock += 1.71
        return recognize(name, image)
    flow.recognize = changed
    with pytest.raises(Exception): flow.run()
    assert not session.calls and not flow.attempted and not journal.receipts


@pytest.mark.parametrize('defect', ['reward_missing', 'receipt_failed', 'confirm_failed',
                                  'confirm_changed', 'still_closed', 'count_changed'])
def test_after_red_claim_uncertainty_never_repeats_claim_or_reports_complete(defect):
    session, flow, journal = red_flow()
    if defect == 'reward_missing': session.scenes['reward2'] = set()
    elif defect == 'receipt_failed':
        def fail(*args): raise OSError('receipt storage unavailable')
        journal.record_receipt = fail
    elif defect == 'confirm_failed':
        click = session.click
        session.click = lambda *args: False if session.scene == 'reward2' else click(*args)
    elif defect == 'still_closed':
        session.scenes['after2'].remove('quiz_weekly_open_2')
        session.scenes['after2'].add('quiz_weekly_closed_2')
    elif defect == 'count_changed': session.texts[('after2', 'quiz_weekly_count')] = '31'
    else:
        capture = session.capture
        reads = 0
        def changed():
            nonlocal reads
            if session.scene == 'reward2':
                reads += 1
                if reads >= 3: session.scenes['reward2'].remove('quiz_weekly_reward_confirm')
            return capture()
        session.capture = changed
    with pytest.raises(Exception): flow.run()
    assert sum(name == 'quiz_weekly_claim_2' for _, name in session.calls) == 1
    assert flow.attempted == {2} and session.scene != 'home'
    assert not any(e.get('slot') == 2 and e.get('status') == 'claimed' for e in flow.evidence)


def test_red_amount_is_read_from_the_saved_reward_frame():
    session, flow, journal = red_flow()
    session.scenes['saved_reward'] = session.scenes['reward2'].copy()
    session.texts[('saved_reward', 'quiz_weekly_reward_amount')] = 'x450'
    session.transitions[('saved_reward', 'quiz_weekly_reward_confirm')] = 'after2'
    capture = session.capture
    reads = 0
    def next_reward_frame():
        nonlocal reads
        if session.scene == 'reward2':
            reads += 1
            if reads == 2: session.scene = 'saved_reward'
        return capture()
    session.capture = next_reward_frame
    result = flow.run()
    assert journal.receipts == [dict(task_id='quiz', image='saved_reward', label='reward')]
    assert [e['amount'] for e in result['evidence'] if e.get('status') == 'claimed'] == [450]


@pytest.mark.parametrize('opened', [False, True])
def test_existing_red_reward_is_recovery_without_new_claim_or_receipt(opened):
    session, flow, journal = red_flow(red_open=opened)
    session.scene = 'reward2'
    if not opened:
        session.scenes['after2'].remove('quiz_weekly_open_2')
        session.scenes['after2'].add('quiz_weekly_closed_2')
    result = flow.run()
    assert result['state'] == ('completed' if opened else 'checked_unverified')
    assert session.scene == 'home' and not journal.receipts and not flow.attempted
    assert not any('claim_' in name for _, name in session.calls)


def test_red_graph_adds_only_the_fixed_third_slot_and_preserves_complete_reward(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / 'scripts'))
    from quiz_weekly_graphs import quiz_weekly_graphs
    graph = quiz_weekly_graphs()
    prefix = '玩法_quiz_weekly_'
    assert graph[prefix + 'target_2']['recognition'] == {
        'type': 'DirectHit', 'param': {'roi': [1180, 635, 22, 22]}}
    assert graph[prefix + 'claim_2']['recognition']['param'] == {
        'all_of': [prefix + n for n in ('closed_2', 'glow_2', 'open_0', 'open_1', 'target_2')], 'box_index': 4}
    assert graph[prefix + 'reward']['recognition']['param']['all_of'] == [
        prefix + n for n in ('reward_completed', 'reward_title', 'reward_currency', 'reward_amount', 'confirm_text')]
    assert all(n['action'] == {'type': 'DoNothing'} and n['next'] == n['on_error'] == [] for n in graph.values())
