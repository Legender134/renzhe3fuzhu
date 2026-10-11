"""Arena postbattle acknowledgments never resume controls or imply a win."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped


def make(start='chest'):
    s=SimpleNamespace(scene=start,clock=0.,deadline=100.,cancel=False,calls=[],failure='')
    scenes={'chest':{'arena_result_chest','arena_result_chest_confirm'},
            'rank':{'arena_result_rank','arena_result_rank_confirm'},
            'final':{'arena_result_score','arena_settlement','arena_dismiss'},
            'legacy':{'arena_legacy_settlement','arena_settlement','arena_dismiss'},
            'relay':{'relay_selector','revive','death'},'lobby':{'arena'},
            'combat':{'hud','jump'},'loading':{'loading'},'unknown':set()}
    boxes={'arena_result_chest_confirm':[520,550,220,65],
           'arena_result_rank_confirm':[335,615,270,75],
           'arena_dismiss':[890,615,290,75],'jump':[1100,600,50,50]}
    def ready(*args):
        if s.cancel:raise RuntimeError('cancelled')
        if s.failure:raise RuntimeError(s.failure)
        if s.deadline is not None and s.clock>=s.deadline:raise RuntimeError('deadline')
    def reco(name,image):
        n=name.removeprefix('玩法_')
        aliases={**{'pve_navigation_'+n:n for n in ('pause_dialog','unknown_dialog','friend_overlay')},
                 **{'pve_fast_'+n:n for n in ('death','card_shop','opponent_wait','loading')},
                 'narrow_fast_relay_selector':'relay_selector','narrow_fast_revive':'revive','narrow_cut_in':'cut_in','arena_live_hud':'hud',
                 'arena_jump_ready':'jump'}
        # Preserve leaf-fault coverage; negative preflight is tested separately.
        n=aliases.get(n,n);hit=n=='arena_battle_text_guard' or n in scenes[image]
        return SimpleNamespace(hit=hit,box=boxes.get(n,[10,10,30,30]) if hit else None)
    def click(x,y):
        target=next(n for n,b in boxes.items() if (x,y)==(b[0]+b[2]//2,b[1]+b[3]//2))
        s.calls.append((s.scene,target));s.scene={'arena_result_chest_confirm':'rank',
            'arena_result_rank_confirm':'final','arena_dismiss':'lobby','jump':'chest'}[target];return True
    s.ready=ready;s.capture=lambda:(ready() or s.scene);s.click=click
    s.pause=lambda:setattr(s,'clock',s.clock+.4);s.block_gestures=lambda reason:setattr(s,'failure',reason)
    s.scenes=scenes;receipts=[]
    def receipt(task,image,label):
        assert task=='arena' and ((image in ('final','legacy') and label=='settlement') or (image=='chest' and label=='reward'))
        value=dict(task=task,image=image,label=label);receipts.append(value);return value
    f=GuardedVisualFlow(s,reco,journal=SimpleNamespace(record_receipt=receipt),pause=s.pause,now=lambda:s.clock)
    return s,f,receipts


def test_complete_chain_has_one_reward_one_final_receipt_and_no_share_or_relay_action():
    s,f,r=make();b=BattleFlow(f);assert b._arena_results(80,battle_seen=True)==2
    assert [x['label'] for x in r]==['reward','settlement'] and s.scene=='final'
    assert s.calls==[('chest','arena_result_chest_confirm'),('rank','arena_result_rank_confirm')]
    b.finish_arena_result();assert s.scene=='lobby' and len(r)==2


@pytest.mark.parametrize('start',['chest','rank','final','legacy','relay'])
def test_existing_result_without_this_runs_hud_never_clicks_or_counts(start):
    s,f,r=make(start)
    with pytest.raises(FlowStopped,match='本局战斗'):BattleFlow(f)._arena_results(80)
    assert not s.calls and not r


@pytest.mark.parametrize('start',['final','legacy'])
def test_direct_current_or_legacy_final_requires_two_new_frames(start):
    s,f,r=make(start);calls=[];capture=s.capture
    s.capture=lambda:(calls.append(True) or capture())
    assert BattleFlow(f)._arena_results(80,battle_seen=True)==0
    assert len(calls)==2 and len(r)==1 and not s.calls


@pytest.mark.parametrize('page',['chest','rank','final'])
@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_complete_result_with_danger_cannot_acknowledge_or_save(page,danger):
    s,f,r=make(page);s.scenes[page].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not r


@pytest.mark.parametrize('invalid',['none','nonbool','positive_no_box','positive_bad_box'])
@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_malformed_or_detected_guard_never_becomes_safe_due_to_box(danger,invalid):
    s,f,r=make();reco=f.recognize
    def altered(name,image):
        if name=='玩法_'+danger:
            if invalid=='none':return None
            if invalid=='nonbool':return SimpleNamespace(hit='false',box=None)
            return SimpleNamespace(hit=True,box=None if invalid=='positive_no_box' else [1270,710,40,40])
        return reco(name,image)
    f.recognize=altered
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not r


def test_relay_is_readonly_until_expiry_and_never_selects_a_zero_price_character():
    s,f,r=make('relay');pause=f.pause
    def advance():
        pause()
        if s.clock>=2 and s.scene=='relay':s.scene='chest'
    f.pause=advance
    BattleFlow(f)._arena_results(80,battle_seen=True)
    assert all(page!='relay' for page,_ in s.calls) and len(r)==2


def test_permanent_relay_stops_at_fixed_thirty_seconds_without_any_action():
    s,f,r=make('relay')
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert 30<=s.clock<30.5 and not s.calls and not r


@pytest.mark.parametrize('page,limit',[('unknown',3),('loading',45)])
def test_unknown_or_loading_never_extends_result_total_deadline(page,limit):
    s,f,r=make(page)
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert limit<=s.clock<limit+.5 and not s.calls and not r


@pytest.mark.parametrize('known,proof',[('score_animation','arena_result_score_animation'),
                                        ('rank_animation','arena_result_rank_animation'),
                                        ('loading','loading')])
def test_known_result_transition_ends_only_the_current_unknown_interval(known,proof):
    s,f,r=make('unknown');s.scenes[known]={proof};captures=[];capture=s.capture
    s.capture=lambda:(captures.append(s.scene) or capture())
    def advance():
        s.clock+=.4
        if s.clock<1.2:s.scene='unknown'
        elif s.clock<4.4:s.scene=known
        elif s.clock<5.6:s.scene='unknown'
        else:s.scene='final'
    f.pause=advance
    assert BattleFlow(f)._arena_results(80,battle_seen=True)==0
    assert captures[-2:]==['final','final'] and len(r)==1 and not s.calls
    assert r[0]['label']=='settlement' and s.clock<7.2


@pytest.mark.parametrize('page',['chest','rank'])
def test_each_ack_is_once_even_if_old_page_remains(page):
    s,f,r=make(page);click=s.click
    def linger(*a):value=click(*a);s.scene=page;return value
    s.click=linger
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert len(s.calls)==1 and not any(x['label']=='settlement' for x in r)


@pytest.mark.parametrize('problem',['target_missing','stale','deadline','cancel','uncertain'])
def test_confirmation_is_fresh_and_uncertainty_is_not_retried(problem):
    s,f,r=make();act=f.act
    def change(target,*args,**kwargs):
        if problem=='target_missing':s.scenes['chest'].remove('arena_result_chest_confirm')
        elif problem=='cancel':s.cancel=True
        elif problem=='uncertain':s.click=lambda *a:False
        else:
            ready=s.ready
            def late(gesture=False):
                if gesture:s.clock+=1.75 if problem=='stale' else 61
                ready(gesture)
            s.ready=late
        return act(target,*args,**kwargs)
    f.act=change
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not any(x['label']=='settlement' for x in r) and s.deadline==100.


def test_final_second_frame_must_still_be_complete_and_unobstructed():
    s,f,r=make('final');capture=s.capture;calls=[]
    def changed():
        calls.append(True)
        if len(calls)==2:s.scene='rank'
        return capture()
    s.capture=changed
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not r


def test_locked_result_chain_cannot_return_to_combat_or_older_rank():
    for page in ('combat','chest'):
        s,f,r=make('rank');click=s.click
        def back(*a):value=click(*a);s.scene=page;return value
        s.click=back
        with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
        assert len(s.calls)==1 and not r


def test_actual_run_enters_chain_only_after_its_hud_and_keeps_one_control():
    s,f,r=make('combat');BattleFlow(f).run('arena',seconds=80)
    assert s.calls[0]==('combat','jump') and len(s.calls)==3
    assert [x['label'] for x in r]==['reward','settlement']


def test_readonly_fallback_counts_only_postbattle_acks_not_controls():
    s,f,r=make();b=BattleFlow(f)
    b._readonly_settlement('arena',80,lambda:b.priority('arena'),{'jump':2},3,
                          RuntimeError('stale'),battle_seen=True)
    suspended=next(e for e in f.evidence if e.get('kind')=='controls_suspended')
    assert suspended['actions_after_suspend']==0 and suspended['postbattle_acknowledgments']==2
    assert len(s.calls)==2 and len(r)==2


def test_relay_loading_does_not_extend_the_original_thirty_second_end():
    s,f,r=make('relay');pause=f.pause
    def loaded():
        pause()
        if s.clock>=20:s.scene='loading'
    f.pause=loaded
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert 30<=s.clock<30.5 and not s.calls and not r


def test_final_persistence_checks_deadline_after_second_full_recognition():
    s,f,r=make('final');reco=f.recognize;count=0
    def late(name,image):
        nonlocal count
        value=reco(name,image)
        if name=='玩法_arena_result_score':
            count+=1
            if count==2:s.clock=61
        return value
    f.recognize=late
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not r


def animation():
    s,f,r=make('animation');s.scenes['animation']={'arena_result_rank_animation'}
    return s,f,r


def test_known_ranking_animation_can_last_longer_than_unknown_grace_without_any_input():
    s,f,r=animation();pause=f.pause
    def stable():
        pause()
        if s.scene=='animation' and s.clock>=5:s.scene='rank'
    f.pause=stable
    BattleFlow(f)._arena_results(80,battle_seen=True)
    assert s.clock>=5 and s.calls==[('rank','arena_result_rank_confirm')]
    assert len(r)==1 and r[0]['label']=='settlement'


def test_repeated_known_animation_cannot_renew_step_or_parent_deadlines():
    for end,expected in ((80,45),(12,12)):
        s,f,r=animation()
        with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(end,battle_seen=True)
        assert expected<=s.clock<expected+.5 and not s.calls and not r


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_animation_with_danger_never_reaches_rank_confirmation(danger):
    s,f,r=animation();s.scenes['animation'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not r


def test_rank_animation_is_scoped_to_arena_and_cannot_authorize_another_mode():
    s,f,r=animation();f.capture();b=BattleFlow(f)
    assert b.priority('arena')=='arena_rank_animation'
    assert b.priority('narrow')=='unknown'
    assert b.priority('3v3')=='unknown'


def test_actual_run_starting_on_rank_animation_without_its_hud_cannot_ack_or_complete():
    s,f,r=animation()
    with pytest.raises(FlowStopped,match='本局战斗'):BattleFlow(f).run('arena',seconds=80)
    assert not s.calls and not r


def test_acknowledged_ranking_cannot_regress_to_animation_and_wait_again():
    s,f,r=make('rank');s.scenes['animation']={'arena_result_rank_animation'};click=s.click
    def backwards(*a):value=click(*a);s.scene='animation';return value
    s.click=backwards
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert len(s.calls)==1 and not r and s.clock<1
