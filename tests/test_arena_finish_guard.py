"""Arena final dismissal keeps the run's complete guards inside fresh limits."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped, MissingPreActionProof, StalePreAction
from test_arena_result_flow import make
from test_arena_entry_layout import SOURCE
from gameplay_graphs import gameplay_graphs
from pve_graphs import pve_graphs

GUARDS=('pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector')
ALIASES={**{n:'pve_navigation_'+n for n in GUARDS[:3]},
         'death':'pve_fast_death','revive':'narrow_fast_revive','card_shop':'pve_fast_card_shop',
         'relay_selector':'narrow_fast_relay_selector'}


def test_finish_after_scoped_run_preserves_receipts_and_avoids_original_slow_guards():
    s,f,receipts=make('combat');original=f.recognize;seen=[];ages=[];click=s.click
    def timed(name,image):
        n=name.removeprefix('玩法_');seen.append(n)
        if n in ALIASES:s.clock+=.25
        elif n in ALIASES.values():s.clock+=.08
        elif n=='relay_selector':s.clock+=.15
        elif n=='arena_dismiss':s.clock+=.25
        return original(name,image)
    def dispatch(*args):
        ages.append(s.clock-f.captured_at)
        return click(*args)
    f.recognize=timed;s.click=dispatch
    BattleFlow(f).run('arena',seconds=80)
    assert f.recognize is timed and [r['label'] for r in receipts]==['reward','settlement']
    before=list(receipts);seen.clear()
    BattleFlow(f).finish_arena_result()
    assert s.calls==[('combat','jump'),('chest','arena_result_chest_confirm'),
                     ('rank','arena_result_rank_confirm'),('final','arena_dismiss')]
    assert s.scene=='lobby' and receipts==before and ages[-1]<1.7
    assert seen[:9]==['arena_battle_text_guard']+[ALIASES.get(n,n) for n in GUARDS]+['arena_dismiss']
    assert not any(n in ALIASES for n in seen)
    assert f.recognize is timed and f.cache==f.details=={} and f.frame_consumed
    assert s.deadline==100. and not f.battle_active


def test_finish_aliases_keep_entire_original_guard_predicates_and_broad_revive():
    graph=gameplay_graphs(SOURCE)['扩展玩法']|pve_graphs(SOURCE)['公共周常']
    for name,target in ALIASES.items():
        if name=='relay_selector':continue
        original=graph['玩法_'+name]['recognition']
        assert graph['玩法_'+target]['recognition']==dict(
            type='OCR',param=dict(original['param'],model='pve_navigation'))
    assert graph['玩法_relay_selector']['recognition']['param']['all_of']==[
        '玩法_relay_title','玩法_relay_remaining']
    assert graph['玩法_narrow_fast_relay_selector']['recognition']['param']['all_of']==[
        '玩法_narrow_fast_relay_title','玩法_narrow_fast_relay_remaining']
    for leaf in ('relay_title','relay_remaining'):
        original=graph['玩法_'+leaf]['recognition']
        assert graph['玩法_narrow_fast_'+leaf]['recognition']==dict(
            type='OCR',param=dict(original['param'],model='pve_navigation'))


def test_finish_clears_previous_proof_and_passes_one_new_frame_through_guards_and_target():
    s,f,r=make('final');f.capture();old=f.image;f.require('arena_dismiss')
    original=f.recognize;act=f.act;captures=[];seen=[]
    def capture():
        image=s.scene.encode().decode();captures.append(image);return image
    def recognize(name,image):
        seen.append((name,image));return original(name,image)
    def fresh_act(*args,**kwargs):
        assert f.frame_consumed and f.cache==f.details=={}
        return act(*args,**kwargs)
    s.capture=capture;f.recognize=recognize;f.act=fresh_act
    BattleFlow(f).finish_arena_result()
    assert captures[0] is not old and len(captures)==2
    assert all(image is captures[0] for _,image in seen[:9])
    assert seen[8][0]=='玩法_arena_dismiss'
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed
    assert s.calls==[('final','arena_dismiss')] and not r


@pytest.mark.parametrize('danger',GUARDS)
@pytest.mark.parametrize('kind',['positive_no_box','positive_bad_box','missing','nonboolean'])
def test_every_current_finish_danger_or_invalid_boolean_blocks_before_target(danger,kind):
    s,f,r=make('final');original=f.recognize;seen=[]
    def recognize(name,image):
        seen.append(name)
        if name=='玩法_'+ALIASES.get(danger,danger):
            if kind=='missing':return None
            return SimpleNamespace(hit=1 if kind=='nonboolean' else True,
                                   box=[-1,0,20,20] if kind=='positive_bad_box' else None)
        return original(name,image)
    f.recognize=recognize
    with pytest.raises(FlowStopped):BattleFlow(f).finish_arena_result()
    assert not s.calls and not r and '玩法_arena_dismiss' not in seen
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed
    assert s.deadline==100.


@pytest.mark.parametrize('problem',['changed_page','stale_target','cancel','capture_error',
                                    'recognition_error','uncertain_dispatch'])
def test_finish_failures_keep_original_freshness_and_restore_scope(problem):
    s,f,r=make('final');f.capture();f.require('arena_dismiss');original=f.recognize;attempts=[]
    error=(FlowStopped,RuntimeError)
    def recognize(name,image):
        result=original(name,image)
        if name=='玩法_arena_dismiss' and problem=='stale_target':s.clock+=1.71
        if name=='玩法_pve_navigation_pause_dialog' and problem=='recognition_error':
            raise RuntimeError('recognition failed')
        return result
    f.recognize=recognize
    if problem=='changed_page':s.scene='combat';error=MissingPreActionProof
    elif problem=='stale_target':error=StalePreAction
    elif problem=='cancel':s.cancel=True
    elif problem=='capture_error':
        def capture():raise RuntimeError('capture failed')
        s.capture=capture
    elif problem=='uncertain_dispatch':s.click=lambda *a:(attempts.append(a) or False)
    with pytest.raises(error):BattleFlow(f).finish_arena_result()
    assert not s.calls and not r and len(attempts)==int(problem=='uncertain_dispatch')
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed
    assert s.deadline==100.


@pytest.mark.parametrize('limit',[.5,100.])
def test_finish_still_checks_original_session_or_fifteen_second_end_before_dismiss(limit):
    s,f,r=make('final');s.deadline=limit;original=f.recognize
    def recognize(name,image):
        result=original(name,image)
        if name=='玩法_pve_navigation_pause_dialog':s.clock=min(limit,15.)
        return result
    f.recognize=recognize
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).finish_arena_result()
    assert not s.calls and not r and s.deadline==limit
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed


@pytest.mark.parametrize('page,limit',[('unknown',3.4),('loading',15.)])
def test_finish_wait_keeps_original_loading_unknown_bounds_and_one_dismiss(page,limit):
    s,f,r=make('final');click=s.click;original=f.recognize;seen=[]
    def dispatch(*args):
        result=click(*args);s.scene=page;return result
    def recognize(name,image):seen.append(name);return original(name,image)
    s.click=dispatch;f.recognize=recognize
    with pytest.raises(FlowStopped):BattleFlow(f).finish_arena_result()
    assert limit<=s.clock<limit+.5 and s.calls==[('final','arena_dismiss')] and not r
    assert '玩法_loading' in seen and '玩法_pve_fast_loading' not in seen
    assert f.recognize is recognize and f.cache==f.details=={} and f.frame_consumed
    assert s.deadline==100.
