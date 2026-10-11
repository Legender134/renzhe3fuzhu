"""Real card pixels and the unchanged complete fresh action; host gestures fake."""
import json,time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

CURRENT='goal_narrow_open_retry_failure-2.png'
COMPLETE=(CURRENT,'goal_narrow_evening_cards_stable.png','goal_narrow_evening_cards_back.png',
          'narrow_initial_talent_dialog.png','narrow_talent_back.png','narrow_talent_dismiss.png',
          'narrow_post_selection_stable.png','narrow_second_talent_selected.png')
GUARDS=('pve_navigation_friend_overlay','pve_navigation_pause_dialog',
        'pve_navigation_unknown_dialog','pve_navigation_pve_revive')


def fresh_choice(reco,image,title='充能飞镖'):
    """Run capture, all four raw guards, original authorizers/name and 1.7 s gate."""
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger
    from ninja_daily.visual_flow import FlowStopped,StalePreAction
    class Session:
        def __init__(self):
            self.calls=[];self.captures=0;self.ready_calls=0;self.deadline=time.monotonic()+20
        def ready(self,*args):
            self.ready_calls+=1
            if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
        def capture(self):self.captures+=1;return image
        def click(self,x,y):self.calls.append((x,y));return True
        def block_gestures(self,reason):raise AssertionError(reason)
    s=Session();rows=[];ledger=BudgetLedger({});before=ledger.snapshot()
    def timed(name,picture):
        start=time.monotonic();result=reco(name,picture)
        rows.append(dict(name=name,hit=result.hit,seconds=round(time.monotonic()-start,4)))
        return result
    context=GuardedContext(SimpleNamespace(run_recognition=timed),s)
    f=GameplayFlow(s,context.run_recognition,ledger=ledger,pause=lambda:None)
    def safe():
        for name in GUARDS:
            f.box(name)
            if f.details[name].hit is True:raise FlowStopped('unsafe '+name)
        s.ready();return 'safe'
    start=time.monotonic();error=None
    try:
        assert f.act('talent_select',('talent_page','talent_free'),
                     text_guard=('talent_name',title),priority_guard=(safe,'safe'))
    except (FlowStopped,StalePreAction) as exc:error=type(exc).__name__+': '+str(exc)
    elapsed=time.monotonic()-start
    assert s.captures==1 and ledger.snapshot()==before and f.starts==f.completed==0 and not f.evidence
    if s.calls:
        assert len(s.calls)==1 and 235<=s.calls[0][0]<=404 and 510<=s.calls[0][1]<=555
        assert elapsed<=1.7 and error is None
    return dict(seconds=round(elapsed,4),calls=s.calls,error=error,recognitions=rows)


@pytest.mark.parametrize('file,title',[(CURRENT,'充能飞镖'),('goal_narrow_evening_cards_stable.png','充能飞镖'),
    ('sep22-narrow-r17-2.png','不动明王')])
def test_native_complete_fresh_choice_keeps_all_original_proofs(native,file,title):
    picture=frame(file)
    def check(reco):
        row=fresh_choice(reco,picture,title)
        print('talent-fresh',file,json.dumps(row,ensure_ascii=False),flush=True)
        assert row['error'] is None and len(row['calls'])==1
        assert [r['name'] for r in row['recognitions']]==['玩法_'+n for n in (
            *GUARDS,'talent_page','talent_free','talent_select','talent_name')]
    in_native_context(native,picture,check)


def test_native_all_recorded_complete_drafts_retain_buttons_and_page(native):
    def check(reco):
        for file in COMPLETE:
            picture=frame(file)
            for name in ('talent_page','talent_free','talent_select'):
                result=reco('玩法_'+name,picture)
                assert result.hit is True,(file,name,result.raw_detail)
                if name=='talent_select':
                    x,y,w,h=result.box
                    assert 230<=x<x+w<=425 and 505<=y<y+h<=565
            print('talent-draft-compatible',file,flush=True)
    in_native_context(native,frame(CURRENT),check)


@pytest.mark.parametrize('case',['title','left','middle','right','name','name_changed',
    'opening','single_card','lobby','shop','paused','exit_dialog'])
def test_native_missing_identity_or_wrong_page_has_zero_fresh_ack(native,case):
    picture=frame(CURRENT);title='充能飞镖'
    masks={'title':(490,125,285,55),'left':(230,505,195,60),'middle':(535,505,200,60),
           'right':(835,505,200,60),'name':(210,345,240,50)}
    wrong={'opening':'goal_narrow_evening_round_failure-2.png','single_card':'narrow_talent_selected.png',
           'lobby':'narrow_third_talent_selected.png','shop':'shop_d_dialog.png',
           'paused':'expanded_arena_fix9_paused.png','exit_dialog':'goal_narrow_evening_cards_android_back.png'}
    if case in masks:
        x,y,w,h=masks[case];picture[y:y+h,x:x+w]=0
    elif case=='name_changed':title='changed identity'
    else:picture=frame(wrong[case])
    def check(reco):
        row=fresh_choice(reco,picture,title)
        print('talent-zero-ack',case,json.dumps(row,ensure_ascii=False),flush=True)
        assert row['error'] is not None and row['calls']==[]
    in_native_context(native,picture,check)
