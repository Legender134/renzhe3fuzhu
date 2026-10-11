"""Actual three-frame recognition replay; all input acknowledgements are fake."""
import json
import shutil
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_gameplay_visuals import native as base_native, frame, in_native_context

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
FILES = ['goal_arena_component_daily_' + part + '.png' for part in ('before', 'reward', 'after')]


@pytest.fixture(scope='module')
def graph():
    from arena_daily_graphs import arena_daily_graphs
    return arena_daily_graphs()['竞技场挑战目标']


@pytest.fixture(scope='module')
def native(base_native, tmp_path_factory, graph):
    from ninja_daily.runtime import bounded
    bundle = tmp_path_factory.mktemp('arena-daily-source')
    (bundle / 'pipeline').mkdir()
    (bundle / 'image').mkdir()
    for name in ('local-arena-challenge-title.png', 'local-arena-quiz-label.png',
                 'local-arena-challenge-title-reward.png', 'local-arena-challenge-title-reverse-reward.png',
                 'local-arena-challenge-title-hammer-star.png',
                 'local-arena-weapon-tier16-star.png',
                 'local-arena-monsters-tier1500-coin.png'):
        shutil.copyfile(ROOT / 'vendor/mr3a/resource/image' / name, bundle / 'image' / name)
    (bundle / 'pipeline' / 'arena-daily.json').write_text(json.dumps(graph, ensure_ascii=False), 'utf-8')
    assert base_native.resource.use_cpu()
    bounded(base_native.resource.post_bundle(bundle), 15)
    return base_native


def test_native_probe_actual_three_frames(native, graph):
    """Print exact leaves before asserting; failed originals remain diagnostic."""
    images = [frame(name) for name in FILES]
    def operation(reco):
        failures = []
        for index, image in enumerate(images):
            if index == 1:
                nodes = ['reward_source', 'reward_title', 'reward_coins_name', 'reward_coins_quantity',
                         'reward_hammer_name', 'reward_hammer_quantity', 'confirm', 'reward']
            else:
                nodes = ['page'] + [ident + '_' + part for ident in ('coins', 'weapon', 'boss')
                                     for part in ('title', 'goal', 'value', 'active', 'terminal')]
            for node in nodes:
                result = reco('玩法_arena_daily_' + node, image)
                expected = (not node.endswith('_terminal') if index == 0 else
                            (node not in ('coins_active', 'boss_active', 'weapon_terminal')))
                print(json.dumps(dict(frame=FILES[index], node=node, hit=result.hit,
                                      raw=result.raw_detail), ensure_ascii=False), flush=True)
                if result.hit is not expected:
                    failures.append((index, node, expected, result.hit))
        assert not failures, failures
    in_native_context(native, images[0], operation)


def test_native_actual_reader_before_after_preserves_dynamic_goals(native, tmp_path):
    from ninja_daily.arena_daily import read
    from ninja_daily.journal import Journal
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.visual_flow import GuardedVisualFlow
    def operation(reco):
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        class Session:
            image = frame(FILES[0])
            def ready(self, *args): pass
            def capture(self): return self.image
            def click(self, *args): pytest.fail('daily reader is read-only')
        session = Session()
        context = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        flow = GuardedVisualFlow(session, context.run_recognition, journal=journal, pause=lambda: None)
        before = read(flow)
        session.image = frame(FILES[2])
        after = read(flow, 'after')
        assert before['claimable_ids'] == ['coins', 'boss']
        assert [(r['current'], r['target'], r['state']) for r in after['objectives']] == [
            (4000, 4000, 'terminal'), (2, 8, 'in_progress'), (6, 6, 'terminal')]
        assert not before['all_terminal'] and not after['all_terminal']
        assert not journal.data['receipts']
        print('actual-reader-before-after', json.dumps(dict(before=before, after=after), ensure_ascii=False))
    in_native_context(native, frame(FILES[0]), operation)


@pytest.mark.parametrize('node', ['reward_title', 'reward_coins_name', 'reward_coins_quantity',
                                'reward_hammer_name', 'reward_hammer_quantity', 'confirm'])
def test_native_aggregate_missing_leaf_has_no_full_reward(native, graph, node):
    image = frame(FILES[1])
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicit synthetic mask on the actual reward.
    def operation(reco):
        assert reco('玩法_arena_daily_reward', image).hit is False, node
    in_native_context(native, image, operation)


@pytest.mark.parametrize('node', ['arena_quiz', 'arena_shop', 'title'])
def test_native_reward_missing_source_is_not_a_generic_reward(native, graph, node):
    image = frame(FILES[1])
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicit synthetic source-mask negative.
    in_native_context(native, image,
                      lambda reco: pytest_check(not reco('玩法_arena_daily_reward', image).hit))


def pytest_check(value):
    assert value


def test_native_actual_single_ranking_layout_is_not_a_challenge_receipt(native, tmp_path):
    from ninja_daily.arena_daily import _reward, claim
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    image = frame('goal_arena_rank_sample_claim.png')
    def operation(reco):
        for node in ('reward_source', 'reward_single_name', 'reward_single_quantity',
                     'reward_single', 'reward_double'):
            result = reco('玩法_arena_daily_' + node, image)
            print(json.dumps(dict(origin='actual-ranking-layout-only', node=node,
                             hit=result.hit, raw=result.raw_detail), ensure_ascii=False), flush=True)
            assert result.hit is (node != 'reward_double'), node
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('ranking image has no challenge pending')
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        flow = GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)
        flow.capture()
        assert _reward(flow) == [{'name': '竞技币', 'quantity': 1515}]
        with pytest.raises(FlowStopped):
            claim(flow)
        assert not journal.data['receipts']
    in_native_context(native, image, operation)


@pytest.mark.parametrize('node', ['reward_single_name', 'reward_single_quantity'])
def test_native_single_ranking_layout_missing_item_leaf_is_unknown(native, graph, node):
    image = frame('goal_arena_rank_sample_claim.png')
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicit synthetic missing-name/amount negative.
    in_native_context(native, image,
                      lambda reco: pytest_check(not reco('玩法_arena_daily_reward', image).hit))


def test_native_synthetic_overlapping_reward_forms_are_rejected(native, graph):
    from ninja_daily.arena_daily import _reward
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    image, single = frame(FILES[1]), frame('goal_arena_rank_sample_claim.png')
    for node in ('reward_single_name', 'reward_single_quantity'):
        x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
        image[y:y+h, x:x+w] = single[y:y+h, x:x+w]
    def operation(reco):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('synthetic overlap never authorizes input')
        flow = GuardedVisualFlow(Session(), reco, pause=lambda: None)
        flow.capture()
        assert flow.hit('arena_daily_reward_single_name') and flow.hit('arena_daily_reward_coins_name')
        with pytest.raises(FlowStopped, match='重叠'):
            _reward(flow)
    in_native_context(native, image, operation)


@pytest.mark.parametrize('node', ['coins_goal', 'coins_value', 'boss_value'])
def test_native_missing_row_content_never_authorizes_claim(native, graph, tmp_path, node):
    from ninja_daily.arena_daily import claim
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import FlowStopped, GuardedVisualFlow
    image = frame(FILES[0])
    x, y, w, h = graph['玩法_arena_daily_' + node]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0  # Explicit synthetic missing-row content.
    def operation(reco):
        class Session:
            def ready(self, *args): pass
            def capture(self): return image
            def click(self, *args): pytest.fail('incomplete rows must have zero ACK')
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        flow = GuardedVisualFlow(Session(), reco, journal=journal, pause=lambda: None)
        with pytest.raises(FlowStopped):
            claim(flow)
        assert not journal.data['receipts']
        assert not (journal.root / 'arena-daily-pending.json').exists()
    in_native_context(native, image, operation)


@pytest.mark.parametrize('reward_fade_frames', [0, 2])
def test_native_actual_three_frames_fresh_claim_receipt_confirm_after(native, tmp_path, reward_fade_frames):
    from ninja_daily.arena_daily import claim
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.journal import Journal
    from ninja_daily.visual_flow import GuardedVisualFlow
    images = [frame(name) for name in FILES]
    def operation(reco):
        class Session:
            def __init__(self):
                self.index = 0
                self.calls = []
                self.captures = []
                self.deadline = time.monotonic() + 15
                self.fade_left = reward_fade_frames
            def ready(self, *args):
                if time.monotonic() >= self.deadline:
                    raise RuntimeError('native fake session deadline')
            def capture(self):
                self.captures.append(self.index)
                if self.index == 2 and self.fade_left:
                    self.fade_left -= 1
                    # Synthetic timing sequence using the unchanged actual
                    # reward twice after fake confirm; no fabricated pixels.
                    return images[1]
                return images[self.index]
            def click(self, x, y):
                assert self.index in (0, 1)
                if self.index == 0:
                    assert 1122 <= x < 1234 and 132 <= y < 162
                else:
                    assert 601 <= x < 679 and 626 <= y < 669
                self.calls.append((self.index, x, y))
                self.index += 1
                return True
            def block_gestures(self, reason):
                raise RuntimeError(reason)
        session = Session()
        journal = Journal(tmp_path / 'journal')
        journal.start_run({'tasks': ['arena']})
        context = GuardedContext(SimpleNamespace(run_recognition=reco), session)
        flow = GuardedVisualFlow(session, context.run_recognition, journal=journal, pause=lambda: None)
        ages = []
        original = flow.fresh_ready
        def fresh(*args, **kwargs):
            result = original(*args, **kwargs)
            ages.append(dict(frame=session.index, pre_action=kwargs.get('pre_action', False),
                             seconds=flow.now() - flow.captured_at))
            return result
        flow.fresh_ready = fresh
        result = claim(flow)
        assert session.index == 2 and [c[0] for c in session.calls] == [0, 1]
        assert result['claimed_ids'] == ['coins', 'boss']
        assert result['items'] == [{'name': '忍币', 'quantity': 30000}, {'name': '铁锤', 'quantity': 88}]
        assert len(journal.data['receipts']) == 1
        # Reward observations also use the strict pre-action age gate so a
        # stale observation can be retried before saving. Both actual gesture
        # source pages must still pass it, regardless of read-only checks.
        assert {age['frame'] for age in ages if age['pre_action']} == {0, 1}
        assert all(age['seconds'] <= 1.7 for age in ages)
        # A repeated read of the completed rows adds no input or receipt.
        assert claim(flow)['claimed_ids'] == []
        assert len(session.calls) == 2 and len(journal.data['receipts']) == 1
        print('actual-frame-flow-fake-ack-only', json.dumps(dict(calls=session.calls, ages=ages,
              captures=session.captures, result=result, reward_fade_frames=reward_fade_frames), ensure_ascii=False), flush=True)
    in_native_context(native, images[0], operation)
