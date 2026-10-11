"""Only a seen narrow battle can finish its bounded three-page loss chain."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped


def make():
    s=SimpleNamespace(scene='combat',clock=0.,calls=[],deadline=100.,failure='',cancel=False)
    scenes={'combat':{'hud','jump'},'notice':{'narrow_defeat_notice','narrow_notice_continue'},
            'progress':{'narrow_progress_result','narrow_progress_continue'},
            'final':{'narrow_defeat_settlement','narrow_settlement','narrow_dismiss'},
            'lobby':{'narrow_lobby'},'unknown':set(),'loading':{'loading'}}
    boxes={'jump':[20,600,20,20],'narrow_notice_continue':[100,650,20,20],
           'narrow_progress_continue':[200,600,20,20],'narrow_dismiss':[600,600,20,20]}
    def ready(*args):
        if s.cancel:raise RuntimeError('cancelled')
        if s.failure:raise RuntimeError(s.failure)
        if s.deadline is not None and s.clock>=s.deadline:raise RuntimeError('deadline')
    def capture():ready();return s.scene
    def reco(name,image):
        n=name.removeprefix('玩法_')
        aliases={**{'pve_navigation_'+x:x for x in ('friend_overlay','pause_dialog','unknown_dialog')},
                 **{'pve_fast_'+x:x for x in ('death','card_shop','opponent_wait','loading')},
                 'narrow_fast_revive':'revive','narrow_fast_relay_selector':'relay_selector',
                 'narrow_fast_loading':'loading'}
        n=aliases.get(n,n);hit=n in scenes[image]
        if n=='arena_battle_text_guard':
            hit=bool(scenes[image]&{'pause_dialog','unknown_dialog','death','revive','loading'})
        if n=='arena_loading_without_center_text':hit='loading' in scenes[image]
        if n.startswith('narrow_') and n.endswith('_ready'):n=n.removesuffix('_ready');hit=n in scenes[image]
        if n in {'narrow_'+x for x in ('hud','boss_hud','jump','drop','slide','flip','weapon_left','weapon_right','ultimate')}:
            n=n.removeprefix('narrow_');hit=hit or n in scenes[image]
        return SimpleNamespace(hit=hit,box=boxes.get(n,[10,10,20,20]) if hit else None)
    def click(x,y):
        target=next(n for n,b in boxes.items() if [x,y]==[b[0]+10,b[1]+10])
        s.calls.append((s.scene,target));s.scene={'jump':'notice','narrow_notice_continue':'progress',
            'narrow_progress_continue':'final','narrow_dismiss':'lobby'}[target];return True
    s.ready=ready;s.capture=capture;s.click=click;s.pause=lambda:setattr(s,'clock',s.clock+.4)
    s.block_gestures=lambda reason:setattr(s,'failure',reason);s.scenes=scenes
    receipts=[]
    def receipt(task,image,label):
        assert image=='final' and task=='narrow' and label=='settlement'
        value=dict(task=task,image=image,label=label);receipts.append(value);return value
    f=GuardedVisualFlow(s,reco,journal=SimpleNamespace(record_receipt=receipt),pause=s.pause,now=lambda:s.clock)
    return s,f,receipts


def test_narrow_notices_advance_once_and_only_final_image_is_a_receipt():
    s,f,receipts=make();battle=BattleFlow(f);battle.run('narrow',seconds=60)
    assert s.calls==[('combat','jump'),('notice','narrow_notice_continue'),('progress','narrow_progress_continue')]
    assert len(receipts)==1 and s.scene=='final' and not f.battle_active
    battle.dismiss_narrow_result()
    assert s.scene=='lobby' and s.calls[-1]==('final','narrow_dismiss')
    assert any(e.get('kind')=='postbattle_steps' and e.get('outcome')=='defeat' for e in f.evidence)


def test_victory_uses_same_owned_final_receipt_boundary():
    s,f,receipts=make()
    s.scenes['notice'].remove('narrow_defeat_notice')
    s.scenes['notice'].add('narrow_victory_notice')
    s.scenes['final'].remove('narrow_defeat_settlement')
    s.scenes['final'].add('narrow_victory_settlement')
    battle=BattleFlow(f);battle.run('narrow',seconds=60)
    assert len(receipts)==1 and s.scene=='final'
    assert [e['outcome'] for e in f.evidence if e.get('kind')=='settlement']==['victory']
    battle.dismiss_narrow_result()
    assert s.scene=='lobby'


def test_conflicting_final_outcomes_never_save_or_dismiss():
    s,f,receipts=make();s.scenes['final'].add('narrow_victory_settlement')
    with pytest.raises(FlowStopped,match='胜负证明冲突'):
        BattleFlow(f).run('narrow',seconds=60)
    assert not receipts and not any(target=='narrow_dismiss' for _,target in s.calls)


@pytest.mark.parametrize('start',['notice','progress','final'])
def test_new_run_on_result_without_current_battle_hud_cannot_complete(start):
    s,f,receipts=make();s.scene=start
    with pytest.raises(FlowStopped,match='本局战斗'):BattleFlow(f).run('narrow',seconds=30)
    assert not s.calls and not receipts


@pytest.mark.parametrize('page',['notice','progress','final'])
@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_result_chain_never_ignores_a_coexisting_danger(page,danger):
    s,f,receipts=make();s.scenes[page].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=30)
    assert not receipts
    assert not any(scene==page for scene,_ in s.calls)


@pytest.mark.parametrize('stage',['notice','progress'])
def test_acknowledged_stage_cannot_be_clicked_twice_while_waiting(stage):
    s,f,receipts=make();click=s.click
    def linger(*a):
        before=s.scene;value=click(*a)
        if before==stage:s.scene=stage;s.ack_clock=s.clock
        return value
    s.click=linger
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=60)
    assert sum(scene==stage for scene,_ in s.calls)==1 and not receipts and s.clock-s.ack_clock<15.9


@pytest.mark.parametrize('problem',['missing','stale','cancel','uncertain'])
def test_fresh_notice_dispatch_cannot_use_old_or_uncertain_evidence(problem):
    s,f,receipts=make();act=f.act
    def changed(target,*a,**kw):
        if target=='narrow_notice_continue':
            if problem=='missing':s.scenes['notice'].discard('narrow_notice_continue')
            elif problem=='cancel':s.cancel=True
            elif problem=='stale':
                ready=s.ready
                def old(gesture=False):
                    if gesture:s.clock+=1.75
                    ready(gesture)
                s.ready=old
            else:s.click=lambda *a:False
        return act(target,*a,**kw)
    f.act=changed
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f).run('narrow',seconds=60)
    assert s.calls==[('combat','jump')] and not receipts


def test_unknown_after_notice_is_readonly_and_bounded_and_never_resumes_controls():
    s,f,receipts=make();click=s.click;capture=s.capture;s.unknown_first=None
    def unknown(*a):
        before=s.scene;value=click(*a)
        if before=='notice':s.scene='unknown'
        return value
    s.click=unknown
    def observe():
        if s.scene=='unknown' and s.unknown_first is None:s.unknown_first=s.clock
        return capture()
    s.capture=observe
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=60)
    assert len(s.calls)==2 and not receipts and s.clock-s.unknown_first<3.5


def test_intermediate_progress_cannot_return_to_combat_actions():
    s,f,receipts=make();click=s.click
    def combat_again(*a):
        before=s.scene;value=click(*a)
        if before=='notice':s.scene='combat'
        return value
    s.click=combat_again
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=60)
    assert len(s.calls)==2 and not receipts


def test_readonly_suspension_finishes_only_result_acknowledgments_without_new_controls():
    s,f,receipts=make();s.scene='notice';battle=BattleFlow(f)
    battle._readonly_settlement('narrow',60,lambda:battle.priority('narrow'),{'jump':1},3,
                                RuntimeError('stale'),battle_seen=True)
    assert s.calls==[('notice','narrow_notice_continue'),('progress','narrow_progress_continue')]
    assert len(receipts)==1
    e=next(e for e in f.evidence if e.get('kind')=='controls_suspended')
    assert e['actions_after_suspend']==0 and e['postbattle_acknowledgments']==2


def test_readonly_result_without_seen_hud_cannot_create_receipt_or_acknowledge():
    s,f,receipts=make();s.scene='notice';battle=BattleFlow(f)
    with pytest.raises(FlowStopped):
        battle._readonly_settlement('narrow',60,lambda:battle.priority('narrow'),{},3,RuntimeError('stale'))
    assert not s.calls and not receipts


def test_postbattle_local_deadline_is_checked_after_final_fresh_readiness():
    s,f,receipts=make();s.scene='notice';ready=s.ready
    def late(gesture=False):
        if gesture:s.clock=31
        ready(gesture)
    s.ready=late;battle=BattleFlow(f)
    with pytest.raises((FlowStopped,RuntimeError)):battle._narrow_results(60,battle_seen=True)
    assert not s.calls and not receipts and s.deadline==100.


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
@pytest.mark.parametrize('invalid',['positive_no_box','positive_outside_box','no_detail','nonbool'])
def test_detected_or_unexecuted_danger_cannot_authorize_result_even_without_an_action_box(danger,invalid):
    s,f,receipts=make();s.scene='notice';recognize=f.recognize
    def evidence(name,image):
        if name=='玩法_'+danger:
            if invalid=='no_detail':return None
            if invalid=='nonbool':return SimpleNamespace(hit='false',box=None)
            return SimpleNamespace(hit=True,box=None if invalid=='positive_no_box' else [1275,700,50,50])
        return recognize(name,image)
    f.recognize=evidence
    with pytest.raises(FlowStopped):BattleFlow(f)._narrow_results(60,battle_seen=True)
    assert not s.calls and not receipts
