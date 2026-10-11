"""Original OCR negative scans may be shared only across two identical ROIs."""
from copy import deepcopy
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import GuardedVisualFlow


def scan(scores):
    return SimpleNamespace(hit=False, box=None, algorithm='OCR', filtered_results=[],
        all_results=[SimpleNamespace(box=[485,423,66,38],score=score,text='background') for score in scores])


def flow(detail):
    calls=[]
    def recognize(name,image):
        calls.append(name)
        return detail
    f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None,capture=lambda:object()),
                       recognize,now=lambda:0.)
    f.capture();f.box('arena_daily_reward_coins_name')
    return f,calls


@pytest.mark.parametrize('scores',[[],[0.],[.327118,.799999]])
def test_only_valid_subthreshold_scan_skips_duplicate(scores):
    f,calls=flow(scan(scores))
    assert daily._reward_layout_hit(f,'reward_reverse_hammer_name','reward_coins_name') is False
    assert calls==['玩法_arena_daily_reward_coins_name']


@pytest.mark.parametrize('fault',['threshold','high','negative','nan','inf','missing',
                                  'wrong_type','algorithm','filtered','absent_cache'])
def test_uncertain_scan_runs_original_alternative(fault):
    d=scan([.2])
    if fault in ('threshold','high','negative','nan','inf'):
        d.all_results[0].score={'threshold':.8,'high':1.,'negative':-.1,
                               'nan':float('nan'),'inf':float('inf')}[fault]
    elif fault=='missing':d.all_results=None
    elif fault=='wrong_type':d.all_results=[object()]
    elif fault=='algorithm':d.algorithm='TemplateMatch'
    elif fault=='filtered':d.filtered_results=[d.all_results[0]]
    f,calls=flow(d)
    if fault=='absent_cache':f.cache.clear()
    assert daily._reward_layout_hit(f,'reward_reverse_hammer_name','reward_coins_name') is False
    assert calls[-1]=='玩法_arena_daily_reward_reverse_hammer_name' and len(calls)==2


def test_new_capture_cannot_reuse_old_scan_and_cancellation_wins():
    f,calls=flow(scan([]));f.capture()
    daily._reward_layout_hit(f,'reward_reverse_hammer_name','reward_coins_name')
    assert calls[-1]=='玩法_arena_daily_reward_reverse_hammer_name'
    f.box('arena_daily_reward_coins_name')
    def cancel(*a):raise RuntimeError('cancelled')
    f.session.ready=cancel
    with pytest.raises(RuntimeError,match='cancelled'):
        daily._reward_layout_hit(f,'reward_reverse_hammer_name','reward_coins_name')


def test_original_pair_parameters_are_exactly_equal_except_expected():
    from arena_daily_graphs import arena_daily_graphs
    g=arena_daily_graphs()['竞技场挑战目标']
    for left,right in [('reward_coins_name','reward_reverse_hammer_name'),
                       ('reward_hammer_name','reward_reverse_coins_name')]:
        a=deepcopy(g['玩法_arena_daily_'+left]);b=deepcopy(g['玩法_arena_daily_'+right])
        assert a['recognition']['type']==b['recognition']['type']=='OCR'
        assert a['recognition']['param']['threshold']==b['recognition']['param']['threshold']==.8
        a['recognition']['param'].pop('expected');b['recognition']['param'].pop('expected')
        assert a==b


def test_unknown_pair_is_rejected():
    f,calls=flow(scan([]))
    with pytest.raises(ValueError):daily._reward_layout_hit(f,'reward_single_name','reward_coins_name')


def test_reward_negative_reuse_cannot_extend_original_freshness(tmp_path):
    from test_arena_daily_objectives import make
    s,f,j=make(tmp_path);s.scene='reward'
    original=f.recognize
    def recognize(name,image):
        if name=='玩法_arena_daily_reward_reverse_coins_name':
            s.clock+=1.701
        return original(name,image)
    f.recognize=recognize;f.capture()
    with pytest.raises(RuntimeError,match='截图已过期'):daily._reward(f)
    assert not s.calls and not j.data['receipts']
