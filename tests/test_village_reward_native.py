"""Opt-in recorded village reward proof; no Android bridge is dispatched."""
import json
import os
import time

import pytest

from test_gameplay_visuals import native as base_native, frame, in_native_context
from test_village_reward_recovery import PARTS, SOURCE, resource_graphs


@pytest.fixture(scope='module')
def reward_native(base_native, tmp_path_factory):
    from ninja_daily.runtime import bounded
    bundle = tmp_path_factory.mktemp('village-reward-graph')
    (bundle / 'pipeline').mkdir()
    graph = resource_graphs(SOURCE)['预算资源']
    (bundle / 'pipeline/reward.json').write_text(json.dumps(graph, ensure_ascii=False), encoding='utf8')
    assert base_native.resource.use_cpu()
    bounded(base_native.resource.post_bundle(bundle), 15)
    return base_native, graph


@pytest.mark.parametrize('file', ['goal_capped_village_reward_failed.png', 'goal_capped_village_reward_current.png'])
def test_native_recorded_reward_leaves(reward_native, file):
    engine, graph = reward_native
    image = frame(file)
    def check(reco):
        hits = []
        for name in PARTS:
            started = time.monotonic()
            detail = reco('预算_' + name, image)
            print(json.dumps(dict(file=file, name=name, hit=detail.hit,
                                  ms=round((time.monotonic()-started)*1000, 2),
                                  detail=detail.raw_detail), ensure_ascii=True), flush=True)
            hits.append(detail.hit)
        detail = reco('预算_village_receipt', image)
        assert all(hits) and detail.hit, (file, hits, detail.raw_detail)
        assert list(detail.box) == list(reco('预算_village_reward_confirm', image).box)
        from ninja_daily.resource_actions import ResourceFlow
        class Session:
            calls = 0
            captured = 0
            def ready(self, gesture=False):
                if gesture: assert time.monotonic()-self.captured < 1.7
            def capture(self):
                self.captured = time.monotonic()
                return image
            def click(self, *args):
                self.ready(True); self.calls += 1; return True
            def block_gestures(self, reason): pass
        session = Session()
        flow = ResourceFlow(session, None, reco, pause=lambda: None)
        started = time.monotonic()
        flow._navigate('village_receipt')
        elapsed = time.monotonic()-started
        assert session.calls == 1 and elapsed < 1.7
        print('fresh_village_confirm', file, round(elapsed, 3), flush=True)
    in_native_context(engine, image, check)


@pytest.mark.parametrize('name', PARTS)
@pytest.mark.parametrize('file', ['goal_capped_village_reward_failed.png', 'goal_capped_village_reward_current.png'])
def test_native_reward_loses_every_independent_field(reward_native, name, file):
    engine, graph = reward_native
    image = frame(file)
    x, y, w, h = graph['预算_' + name]['recognition']['param']['roi']
    image[y:y+h, x:x+w] = 0
    def check(reco):
        assert not reco('预算_' + name, image).hit
        assert not reco('预算_village_receipt', image).hit
    in_native_context(engine, image, check)


@pytest.mark.parametrize('file', ['goal_capped_village_entry_failed.png', 'prepare_rewards.png',
    'goal_family_forest_x4_diagnostic.png', 'shop_d_dialog.png', 'expanded_arena_fix9_paused.png',
    'goal_black_frame_live2.png'])
def test_native_reward_rejects_other_pages(reward_native, file):
    engine, _ = reward_native
    image = frame(file)
    in_native_context(engine, image, lambda reco: _reject(reco, image))


def _reject(reco, image):
    assert not reco('预算_village_receipt', image).hit


@pytest.mark.parametrize('item,left', [('thunder', 330), ('wind', 574), ('water', 818)])
@pytest.mark.parametrize('amount', [0, 10, 20, 100, 1000])
def test_native_quantity_rejects_wrong_and_multidigit_values(reward_native, item, left, amount):
    import cv2
    engine, _ = reward_native
    image = frame('goal_capped_village_reward_current.png')
    # Test-only full-slot text, right aligned like the recorded quantity. The
    # original fixed OCR crop must not mistake a truncated multi-digit tail.
    image[348:388, left:left+134] = (20, 20, 20)
    text = 'X' + str(amount)
    width = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, .75, 2)[0][0]
    cv2.putText(image, text, (left+130-width, 379), cv2.FONT_HERSHEY_SIMPLEX,
                .75, (255,255,255), 2, cv2.LINE_AA)
    def check(reco):
        assert not reco('预算_village_reward_'+item+'_count', image).hit
        assert not reco('预算_village_receipt', image).hit
    in_native_context(engine, image, check)


@pytest.mark.parametrize('label,x,y', [('来自好友', 50, 190), ('暂停', 360, 180),
                                    ('购买', 360, 180), ('复活', 360, 180)])
def test_native_full_reward_with_synthetic_danger_still_has_zero_confirm(reward_native, label, x, y):
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    from ninja_daily.resource_actions import ResourceFlow
    engine, _ = reward_native
    image = Image.fromarray(frame('goal_capped_village_reward_current.png')[:,:,::-1])
    font = ImageFont.truetype(str(Path('C:/Windows/Fonts/msyh.ttc')), 28)
    draw = ImageDraw.Draw(image)
    draw.rectangle([x-2,y-2,x+160,y+38], fill=(235,221,179))
    draw.text((x,y), label, font=font, fill=(25,20,15))
    pixels = np.asarray(image)[:,:,::-1].copy()
    def check(reco):
        assert reco('预算_village_receipt', pixels).hit  # All ten positives coexist.
        assert reco('玩法_pve_navigation_guard', pixels).hit
        class Session:
            def ready(self, *args): pass
            def capture(self): return pixels
            def block_gestures(self, reason): pass
            def click(self, *args): pytest.fail('danger cannot confirm')
        with pytest.raises(RuntimeError, match='弹窗'):
            ResourceFlow(Session(), None, reco, pause=lambda:None)._navigate('village_receipt')
    in_native_context(engine, pixels, check)


def test_native_reward_background_and_count_two_cannot_be_recovery_destination(reward_native):
    from ninja_daily.resource_actions import ResourceFlow
    from types import SimpleNamespace
    engine, _ = reward_native
    for file in ['goal_capped_village_reward_failed.png','goal_capped_village_reward_current.png']:
        image = frame(file)
        def check(reco):
            flow = ResourceFlow(SimpleNamespace(block_gestures=lambda reason:None), None, reco)
            assert not flow._village_reward_cleared(image)
        in_native_context(engine, image, check)
    before = frame('goal_capped_village_entry_failed.png')
    in_native_context(engine, before, lambda reco: _reject_after(reco, before))


def _reject_after(reco, image):
    assert not reco('预算_village_after_reward', image).hit


def test_native_normal_receipt_saves_exact_current_frame_to_real_journal(reward_native, tmp_path):
    from ninja_daily.journal import Journal
    from ninja_daily.resource_actions import ResourceFlow
    from types import SimpleNamespace
    engine, _ = reward_native
    first = frame('goal_capped_village_reward_failed.png')
    second = frame('goal_capped_village_reward_current.png')
    journal = Journal(tmp_path); journal.start_run({'tasks':['village']})
    frames = iter([first, second])
    session = SimpleNamespace(ready=lambda *args:None, capture=lambda:next(frames),
                              block_gestures=lambda reason:None,
                              click=lambda *args:pytest.fail('receipt cannot click'))
    def check(reco):
        flow = ResourceFlow(session, None, reco, pause=lambda:None, journal=journal)
        flow.pending = True  # The normal acknowledged-attempt path is tested in the light flow suite.
        flow.receipt('village')
        assert flow.image is second and not flow.pending
        assert len(journal.data['receipts']) == 1 and journal.data['receipts'][0]['label'] == 'reward'
    in_native_context(engine, first, check)


def test_native_recovery_with_real_journal_cannot_accept_still_visible_reward(reward_native, tmp_path):
    from ninja_daily.journal import Journal
    from ninja_daily.resource_actions import ResourceFlow
    from ninja_daily.budget import BudgetLedger
    engine, _ = reward_native
    image = frame('goal_capped_village_reward_current.png')
    journal = Journal(tmp_path); journal.start_run({'tasks':['village']})
    ledger = BudgetLedger({})
    class Session:
        calls = 0
        def ready(self,*args): pass
        def capture(self): return image
        def block_gestures(self,reason): pass
        def click(self,*args): self.calls+=1; return True
    session = Session()
    def check(reco):
        flow = ResourceFlow(session, ledger, reco, pause=lambda:None, journal=journal)
        with pytest.raises(RuntimeError, match='收尾后'):
            flow.run('village', recovery_only=True)
        assert session.calls == 1 and not ledger.snapshot()['actions']
        assert not journal.data['receipts']
        assert flow.evidence[0]['kind'] == 'reward_recovery' and flow.evidence[0]['success'] is False
        assert (tmp_path / flow.evidence[0]['diagnostic']['path']).is_file()
    in_native_context(engine, image, check)
