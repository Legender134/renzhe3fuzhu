"""Arena-only frame authority and read-only dim-control waiting."""
import sys
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from gameplay_graphs import gameplay_graphs
SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
GUARDS=('pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector')


def arena(start='white',dim_until=5):
    s=SimpleNamespace(clock=0.,deadline=100.,scene=start,calls=[],reads=[],cancel=False,dim_until=dim_until)
    scenes={'white':{'arena_live_hud','arena_surface','arena_jump_ready','arena_drop_ready'},
            'dim':{'arena_surface'},'final':{'arena_settlement','arena_legacy_settlement'},'unknown':set()}
    aliases={**{'pve_navigation_'+n:n for n in ('pause_dialog','unknown_dialog','friend_overlay')},
             **{'pve_fast_'+n:n for n in ('death','card_shop','opponent_wait','loading')},
             'narrow_fast_relay_selector':'relay_selector','narrow_fast_revive':'revive','narrow_cut_in':'cut_in'}
    def ready(*a):
        if s.cancel:raise RuntimeError('cancelled')
        if s.clock>=s.deadline:raise RuntimeError('deadline')
    def capture():
        ready()
        if s.scene=='dim' and s.clock>=s.dim_until:s.scene='white'
        return s.scene
    def recognize(name,image):
        key=aliases.get(name.removeprefix('玩法_'),name.removeprefix('玩法_'));s.reads.append((image,key))
        # Conservative positive preflight keeps leaf fault/priority assertions exercised.
        hit=key=='arena_battle_text_guard' or key in scenes[image]
        return SimpleNamespace(hit=hit,box=[1070,589,50,60] if hit else None)
    def click(*a):s.calls.append((s.scene,s.clock,a));s.scene='final';return True
    def receipt(task,image,label):
        assert (task,image,label)==('arena','final','settlement')
        result=dict(task=task,image=image,label=label);receipts.append(result);return result
    s.ready=ready;s.capture=capture;s.click=click;s.swipe=click
    s.block_gestures=lambda r:None;s.scenes=scenes;receipts=[]
    f=GuardedVisualFlow(s,recognize,SimpleNamespace(record_receipt=receipt),
        pause=lambda:setattr(s,'clock',s.clock+.4),now=lambda:s.clock)
    return s,f,receipts,recognize


def test_white_arena_uses_its_complete_hud_before_readiness_and_restores_scope():
    s,f,receipts,original=arena();BattleFlow(f).run('arena',seconds=70)
    assert len(s.calls)==len(receipts)==1
    names=[name for _,name in s.reads]
    assert names.index('arena_live_hud')<names.index('arena_jump_ready')
    assert 'hud' not in names and 'jump' not in names
    assert f.recognize is original and f.cache==f.details=={} and f.frame_consumed


def test_dim_arena_surface_waits_more_than_three_seconds_without_control_until_white():
    s,f,receipts,_=arena('dim',dim_until=8);BattleFlow(f).run('arena',seconds=70)
    assert len(s.calls)==1 and s.calls[0][0]=='white' and s.calls[0][1]>=8
    assert not any(image=='dim' and name.endswith('_ready') for image,name in s.reads)
    assert len(receipts)==1


def test_continuous_complete_dim_surface_has_existing_45_second_total_wait_bound():
    s,f,receipts,original=arena('dim',dim_until=99)
    with pytest.raises(FlowStopped,match='等待超时'):BattleFlow(f).run('arena',seconds=70)
    assert 45<=s.clock<46 and not s.calls and not receipts
    assert f.recognize is original and f.frame_consumed


def test_dim_proof_never_extends_unknown_entry_or_implies_battle_seen():
    s,f,receipts,_=arena('dim',dim_until=99);capture=s.capture
    def changed():
        if s.clock>=5:s.scene='final'
        return capture()
    s.capture=changed
    with pytest.raises(FlowStopped,match='本局战斗(?:HUD)?证明'):BattleFlow(f).run('arena',seconds=70)
    assert not s.calls and not receipts


@pytest.mark.parametrize('danger',GUARDS)
@pytest.mark.parametrize('scene',['white','dim'])
@pytest.mark.parametrize('box',[None,[-1,1,20,20],[1,1,20,20]])
def test_arena_dangers_win_over_surface_and_need_no_click_box(danger,scene,box):
    s,f,receipts,original=arena(scene);s.scenes[scene].add(danger)
    def recognize(name,image):
        result=original(name,image)
        if name.endswith('_'+danger):result.box=box
        return result
    f.recognize=recognize
    with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=70)
    assert not s.calls and not receipts and f.recognize is recognize


@pytest.mark.parametrize('value',[None,SimpleNamespace(hit=None),SimpleNamespace(hit=1)])
def test_arena_missing_or_nonboolean_guard_cannot_become_negative(value):
    s,f,receipts,original=arena()
    f.recognize=lambda n,i:value if n.endswith('_pause_dialog') else original(n,i)
    with pytest.raises(FlowStopped,match='未能执行'):BattleFlow(f).run('arena')
    assert not s.calls and not receipts


@pytest.mark.parametrize('problem',['cancel','wrong_image','consumed','inactive','missing_hud'])
def test_arena_ready_target_needs_owned_current_frame_and_complete_hud(problem):
    s,f,receipts,original=arena();battle=BattleFlow(f)
    def attempt(*a):
        f.capture();f.battle_active=True
        if problem=='cancel':s.cancel=True;f.capture()
        elif problem=='consumed':f.frame_consumed=True
        elif problem=='inactive':f.battle_active=False
        elif problem=='missing_hud':s.scenes['white'].remove('arena_live_hud')
        return f.recognize('玩法_jump','unknown' if problem=='wrong_image' else f.image)
    battle._run=attempt
    with pytest.raises((FlowStopped,RuntimeError)):battle.run('arena')
    assert not s.calls and not receipts and f.recognize is original and f.frame_consumed


def test_unknown_global_hud_is_not_an_arena_surface():
    s,f,receipts,_=arena('unknown');s.scenes['unknown']={'hud','jump'}
    with pytest.raises(FlowStopped,match='未知'):BattleFlow(f).run('arena',seconds=70)
    assert 15<=s.clock<16 and not s.calls and not receipts


def test_cancel_in_dim_surface_stops_on_the_next_capture():
    s,f,receipts,_=arena('dim',dim_until=99)
    f.pause=lambda:setattr(s,'cancel',True)
    with pytest.raises(RuntimeError,match='cancelled'):BattleFlow(f).run('arena')
    assert not s.calls and not receipts


def test_arena_graph_is_closed_and_does_not_relax_existing_control_white_thresholds():
    g=gameplay_graphs(SOURCE)['扩展玩法']
    assert g['玩法_arena_white_full_hud']['recognition']['param']['all_of']==[
        '玩法_arena_surface','玩法_family_movement_icon','玩法_jump_white']
    assert g['玩法_arena_surface']['recognition']['param']['all_of']==[
        '玩法_arena_pause_left','玩法_arena_pause_right','玩法_arena_live_pause_left_edge',
        '玩法_arena_live_pause_right_edge','玩法_arena_live_pause_gap','玩法_arena_live_score']
    assert g['玩法_jump_white']['recognition']['param']['lower']==[[235,235,235]]
    assert g['玩法_jump_white']['recognition']['param']['count']==950
    assert g['玩法_arena_live_score']['recognition']==dict(type='OCR',param=dict(
        roi=[1050,3,169,41],expected=[r'^\d{1,9}$'],threshold=.8,only_rec=True,model='pve_navigation'))
    assert g['玩法_arena_runner_hud']['recognition']['param']['all_of']==[
        '玩法_slide_icon','玩法_jump_white','玩法_arena_pause_left','玩法_arena_pause_right','玩法_arena_pause_gap']
    assert '玩法_arena_live_hud' not in g['玩法_hud']['recognition']['param']['any_of']
    for name,node in g.items():
        if name.startswith(('玩法_arena_live_','玩法_arena_surface')) or (name.startswith('玩法_arena_') and name.endswith('_ready')):
            assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
