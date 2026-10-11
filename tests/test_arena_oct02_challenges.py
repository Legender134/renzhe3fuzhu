"""Observed October weekly rows, exact score units, and incomplete-frame refusal."""
import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
from test_arena_daily_objectives import make
from test_arena_daily_native import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


OBSERVED = {
    'ninjutsu': ('忍术达人', '释放4次忍术', '0/4'),
    'score': ('勤学苦练', '累计得分达到2000万', '4756036/20000000'),
    'monsters': ('击杀怪物', '消灭700只怪物', '363/700'),
}


def october(tmp_path):
    session, flow, journal = make(tmp_path)
    page = {'arena_daily_page': True}
    for ident, values in OBSERVED.items():
        for part, value in zip(('title', 'goal', 'value'), values):
            page['arena_daily_' + ident + '_' + part] = value
        page['arena_daily_' + ident + '_active'] = True
    session.scenes['before'] = page
    return session, flow, journal


def test_observed_units_and_order_are_read_without_claiming(tmp_path):
    session, flow, journal = october(tmp_path)
    result = arena_daily.read(flow)
    assert [(r['id'], r['current'], r['target']) for r in result['objectives']] == [
        ('ninjutsu', 0, 4), ('score', 4756036, 20000000), ('monsters', 363, 700)]
    assert not result['claimable_ids'] and not result['all_terminal']
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('fraction', ['4756036/2000', '20000001/20000000',
                                     '4756036/2000000', '4756036/20000000/4'])
def test_score_unit_or_denominator_mismatch_cannot_claim(tmp_path, fraction):
    session, flow, journal = october(tmp_path)
    session.scenes['before']['arena_daily_score_value'] = fraction
    with pytest.raises(FlowStopped):
        arena_daily.claim(flow)
    assert not session.calls and not journal.data['receipts']


def test_overlapping_titles_are_rejected(tmp_path):
    session, flow, journal = october(tmp_path)
    session.scenes['before']['arena_daily_coins_title'] = '金币收集'
    with pytest.raises(FlowStopped, match='重叠'):
        arena_daily.read(flow)
    assert not session.calls


def test_persisted_score_goal_uses_the_same_unit_validation(tmp_path):
    session, flow, journal = october(tmp_path)
    session.scenes['before']['arena_daily_monsters_value'] = '700/700'
    before = arena_daily.read(flow)
    pending = dict(version=1, source='arena_daily', source_run=before['run_id'],
                   day=before['day'], before=before)
    arena_daily._write(flow, pending, 'attempted')
    assert arena_daily._load(flow)['before']['objectives'][1]['target'] == 20000000
    pending['before']['objectives'][1]['target'] = 2000
    arena_daily._write(flow, pending, 'attempted')
    with pytest.raises(FlowStopped):
        arena_daily._load(flow)
    assert not session.calls and not journal.data['receipts']


def test_actual_october_panel_is_read_with_complete_progress(native, tmp_path):
    from ninja_daily.journal import Journal
    image = frame('oct02_r122_arena_challenges.png')
    def operation(reco):
        for ident in OBSERVED:
            for part in ('title', 'goal', 'value'):
                detail = reco('玩法_arena_daily_' + ident + '_' + part, image)
                print(ident, part, detail.hit, detail.raw_detail)
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('read-only actual panel')
        journal = Journal(tmp_path / 'actual-journal')
        journal.start_run({'tasks': ['arena']})
        flow = GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)
        result = arena_daily.read(flow)
        assert [(r['id'], r['current'], r['target']) for r in result['objectives']] == [
            ('ninjutsu', 0, 4), ('score', 4756036, 20000000), ('monsters', 363, 700)]
        assert not result['claimable_ids'] and not journal.data['receipts']
    in_native_context(native, image, operation)


@pytest.mark.parametrize('ident', OBSERVED)
@pytest.mark.parametrize('part', ['title', 'goal', 'value', 'active'])
def test_actual_missing_field_cannot_authorize_a_claim(native, graph, tmp_path, ident, part):
    from ninja_daily.journal import Journal
    image = frame('oct02_r122_arena_challenges.png')
    x, y, w, h = graph['玩法_arena_daily_' + ident + '_' + part]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicit synthetic absence on the actual panel.
    def operation(reco):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('missing field cannot authorize input')
        journal = Journal(tmp_path / 'masked-journal')
        journal.start_run({'tasks': ['arena']})
        flow = GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)
        with pytest.raises(FlowStopped):
            arena_daily.claim(flow)
        assert not journal.data['receipts']
        assert not (journal.root / arena_daily.PENDING_FILE).exists()
    in_native_context(native, image, operation)
