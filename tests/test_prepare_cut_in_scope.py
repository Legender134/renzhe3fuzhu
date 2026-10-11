"""Preparation reuses only the equivalent fixed blood existence predicate."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow


@pytest.mark.parametrize('failure',[False,True])
def test_preparation_only_alias_restores_on_success_or_error(failure):
    calls=[]
    def recognize(name,image):
        calls.append((name,image))
        return SimpleNamespace(hit=False,box=None)
    f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None),recognize,pause=lambda:None)
    b=BattleFlow(f);current=object()
    def run(*a):
        f.battle_active=True
        for name in ('cut_in','hud','jump','revive','weekly_prepare_settlement','relay_selector'):
            f.recognize('玩法_'+name,current)
        if failure:raise RuntimeError('recognition error')
        return 'finished'
    b._run=run
    if failure:
        with pytest.raises(RuntimeError,match='recognition error'):b.run('weekly_prepare')
    else:assert b.run('weekly_prepare')=='finished'
    assert [n for n,_ in calls]==['玩法_narrow_cut_in','玩法_hud','玩法_jump','玩法_revive',
                                 '玩法_weekly_prepare_settlement','玩法_relay_selector']
    assert all(im is current for _,im in calls)
    assert f.recognize is recognize and not f.battle_active
    assert f.cache==f.details=={} and f.frame_consumed


@pytest.mark.parametrize('task',['bounty','treasure','weekly_summon','weekly_summon_ssplus','weekly_abyss'])
def test_other_pve_tasks_keep_original_cut_in(task):
    calls=[]
    def recognize(name,image):calls.append(name);return SimpleNamespace(hit=False,box=None)
    f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None),recognize,pause=lambda:None)
    b=BattleFlow(f);b._run=lambda *a:f.recognize('玩法_cut_in',object())
    b.run(task)
    assert calls==['玩法_cut_in'] and f.recognize is recognize
