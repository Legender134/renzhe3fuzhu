"""Bounded public-list search, using recorded slots and independent room proof."""
import json
from pathlib import Path

import pytest
from test_pve_modes import make
from test_gameplay_visuals import native,frame,in_native_context


def second_bounty(s, identity, *, first=False):
    if not first:
        s.scenes['lobby'].difference_update({'bounty_row_'+identity, 'bounty_join_'+identity})
    s.scenes['lobby'].update({'bounty_row_slot_1_'+identity, 'bounty_join_slot_1_'+identity})
    s.transitions[('lobby', 'bounty_join_slot_1_'+identity)] = 'room'


@pytest.mark.parametrize('expired', [False, True])
def test_second_recorded_bounty_slot_can_complete_when_first_unusable(expired):
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    if expired:
        s.scenes['lobby'].add('bounty_expired')
    result = f.run(p)
    assert result['state'] == 'completed'
    assert [n for _, n in s.calls if n.startswith('bounty_join_')] == ['bounty_join_slot_1_'+ident]
    assert len(j.receipts) == 2 and f.completed == 1


def test_two_supported_cards_do_not_look_like_one_ambiguous_identity():
    s, f, p, _, _, ident, _ = make()
    second_bounty(s, 'bounty_B_青炎剑', first=True)
    assert f.run(p)['state'] == 'completed'
    assert [n for _, n in s.calls if n.startswith('bounty_join_')] == ['bounty_join_'+ident]


def test_second_slot_still_requires_matching_room_identity():
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['room'].remove('bounty_room_'+ident)
    s.scenes['room'].add('bounty_room_bounty_B_青炎剑')
    assert f.run(p)['state'] == 'checked_unverified'
    assert ('lobby', 'bounty_join_slot_1_'+ident) in s.calls
    assert ('room', 'bounty_prepare') not in s.calls and not j.receipts


def test_first_card_expiry_cannot_cancel_second_cards_pending_join():
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['lobby'].add('bounty_expired')
    s.scenes['pending'] = set(s.scenes['lobby'])
    s.texts[('pending', 'bounty_count')] = '1'
    s.transitions[('lobby', 'bounty_join_slot_1_'+ident)] = 'pending'
    s.transitions[('pending', 'bounty_join_slot_1_'+ident)] = 'pending'
    s.transitions[('pending', 'back')] = 'parent'
    pause = s.pause
    def advance():
        pause()
        if s.scene == 'pending' and s.clock >= 5:
            s.scene = 'room'
    f.pause = advance
    assert f.run(p)['state'] == 'completed'
    assert sum(n.startswith('bounty_join_') for _, n in s.calls) == 1
    assert len(j.receipts) == 2


def test_pending_second_card_uses_its_own_expiry_to_retry():
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['pending'] = {'bounty_lobby', 'bounty_slot_1_expired', 'bounty_refresh', 'back', 'bounty_count'}
    s.texts[('pending', 'bounty_count')] = '1'
    s.transitions[('lobby', 'bounty_join_slot_1_'+ident)] = 'pending'
    s.transitions[('pending', 'bounty_refresh')] = 'retry'
    s.transitions[('pending', 'back')] = 'parent'
    s.scenes['retry'] = set(s.scenes['lobby'])
    s.texts[('retry', 'bounty_count')] = '1'
    s.transitions[('retry', 'bounty_join_slot_1_'+ident)] = 'room'
    assert f.run(p)['state'] == 'completed'
    assert ('pending', 'bounty_refresh') in s.calls
    assert sum(n.startswith('bounty_join_') for _, n in s.calls) == 2
    assert len(j.receipts) == 2


def test_pending_second_card_global_failure_toast_allows_refresh(queue_graph):
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['pending'] = {'bounty_lobby', 'bounty_join_failed_toast', 'bounty_refresh', 'back', 'bounty_count'}
    s.texts[('pending', 'bounty_count')] = '1'
    s.transitions[('lobby', 'bounty_join_slot_1_'+ident)] = 'pending'
    s.scenes['clear']=set(s.scenes['pending'])-{'bounty_join_failed_toast'}
    s.texts[('clear','bounty_count')]='1'
    s.transitions[('clear', 'bounty_refresh')] = 'retry'
    s.transitions[('clear','back')]='parent'
    s.transitions[('pending', 'back')] = 'parent'
    s.scenes['retry'] = set(s.scenes['lobby'])
    s.texts[('retry', 'bounty_count')] = '1'
    s.transitions[('retry', 'bounty_join_slot_1_'+ident)] = 'room'
    original = s.recognize; observed=[False]
    def recognize(name, image):
        # Exercise the generated expiry composition on independently supplied
        # leaf observations; no native OCR or device is used by this test.
        if name == '玩法_bounty_slot_1_expired':
            spec = queue_graph[name]['recognition']
            if spec['type'] == 'Or':
                for leaf in spec['param']['any_of']:
                    result = original(leaf, image)
                    if result.hit:
                        observed[0]=True
                        return result
        return original(name, image)
    f.recognize = recognize
    pause=s.pause
    def clear_toast():
        pause()
        if s.scene=='pending' and observed[0]:s.scene='clear'
    f.pause=clear_toast
    assert f.run(p)['state'] == 'completed'
    assert ('clear', 'bounty_refresh') in s.calls and len(j.receipts) == 2
    assert not any(scene=='pending' for scene,_ in s.calls)


def test_second_join_explicitly_reproves_the_same_card_on_fresh_action():
    s, f, p, _, _, ident, _ = make()
    second_bounty(s, ident)
    authorizers = []
    original = f.act
    def act(target, proofs=(), **kwargs):
        if target == 'bounty_join_slot_1_'+ident:
            authorizers.append(proofs)
        return original(target, proofs, **kwargs)
    f.act = act
    assert f.run(p)['state'] == 'completed'
    # The complete same-card row itself proves bounty_lobby on the fresh frame.
    assert authorizers == [('bounty_row_slot_1_'+ident,)]


def test_second_slot_cannot_join_when_identity_disappears_on_action_capture():
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    original = s.recognize
    def recognize(name, image):
        result = original(name, image)
        # The last cheap leaf belongs to the initial snapshot; the complete
        # row is absent on the following fresh action snapshot.
        if name == '玩法_bounty_slot_1_plus' and result.hit:
            s.scenes['lobby'].remove('bounty_row_slot_1_'+ident)
        return result
    f.recognize = recognize
    assert f.run(p)['state'] == 'checked_unverified'
    assert not any(n.startswith('bounty_join_') for _, n in s.calls) and not j.receipts


def test_scanning_cannot_start_a_join_after_the_local_wait_deadline():
    s,f,p,j,_,ident,_=make()
    original=f.bounty_rows
    def slow_scan(*args):
        found=original(*args)
        s.clock+=61
        return found
    f.bounty_rows=slow_scan
    result=f.run(p)
    assert result['state']=='checked_unverified' and s.scene=='home'
    assert not any(n.startswith('bounty_join_') for _,n in s.calls) and not j.receipts


def test_second_card_grade_change_before_fresh_join_never_clicks():
    s,f,p,j,_,ident,_=make()
    second_bounty(s,ident)
    original=f.bounty_rows
    def change_card(*args):
        found=original(*args)
        if found and 'bounty_row_slot_1_'+ident in s.scenes['lobby']:
            s.scenes['lobby'].remove('bounty_row_slot_1_'+ident)
            s.scenes['lobby'].add('bounty_row_slot_1_bounty_S_刀疤蝠')
        return found
    f.bounty_rows=change_card
    assert f.run(p)['state']=='checked_unverified'
    assert not any(n.startswith('bounty_join_') for _,n in s.calls) and not j.receipts


def test_ambiguous_second_slot_never_joins():
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['lobby'].add('bounty_row_slot_1_bounty_B_青炎剑')
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and '歧义' in result['reason']
    assert not any(n.startswith('bounty_join_') for _, n in s.calls) and not j.receipts


@pytest.mark.parametrize('hazard', ['unknown_dialog', 'friend_overlay'])
def test_second_slot_does_not_bypass_navigation_stops(hazard):
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['lobby'].add(hazard)
    assert f.run(p)['state'] == 'checked_unverified'
    assert not any(n.startswith('bounty_join_') for _, n in s.calls) and not j.receipts


@pytest.mark.parametrize('task', ['bounty', 'weekly_summon', 'weekly_summon_ssplus', 'treasure'])
def test_confirmed_nonempty_lobby_refreshes_to_a_supported_card(task):
    s, f, p, j, mode, ident, counter = make(task)
    s.scenes['supported'] = set(s.scenes['lobby'])
    s.scenes['lobby'].difference_update({mode+'_row_'+ident, mode+'_join_'+ident})
    refresh=mode+'_refresh'+('_'+ident.removeprefix('summon_') if mode=='summon' else '')
    s.scenes['lobby'].update({mode+'_refresh',refresh})
    s.transitions[('lobby', refresh)] = 'supported'
    s.transitions[('supported', mode+'_join_'+ident)] = 'room'
    for (scene, name), value in list(s.texts.items()):
        if scene == 'lobby':
            s.texts[('supported', name)] = value
    assert f.run(p)['state'] == 'completed'
    assert ('lobby', refresh) in s.calls
    assert ('supported', mode+'_join_'+ident) in s.calls and len(j.receipts) == 2


@pytest.mark.parametrize('task', ['bounty', 'weekly_summon', 'weekly_summon_ssplus', 'treasure'])
def test_nonempty_unsupported_list_refresh_is_finite_and_never_completion(task):
    s, f, p, j, mode, ident, _ = make(task)
    s.scenes['lobby'].difference_update({mode+'_row_'+ident, mode+'_join_'+ident})
    refresh=mode+'_refresh'+('_'+ident.removeprefix('summon_') if mode=='summon' else '')
    s.scenes['lobby'].update({mode+'_refresh',refresh})
    s.transitions[('lobby', refresh)] = 'lobby'
    if task == 'treasure':
        s.transitions[('lobby', 'back')] = 'treasure'
    result = f.run(p)
    assert result['state'] == 'checked_unverified' and s.scene == 'home'
    refreshes = sum(n == refresh for _, n in s.calls)
    assert 1 <= refreshes <= 13 and s.clock <= 65
    assert not any(n.startswith(mode+'_join_') for _, n in s.calls) and not j.receipts
    assert any(e.get('kind') == 'queue' and e['refreshes'] == refreshes for e in result['evidence'])


def test_second_slot_expired_also_refreshes_instead_of_joining():
    s, f, p, j, _, ident, _ = make()
    second_bounty(s, ident)
    s.scenes['lobby'].update({'bounty_slot_1_expired', 'bounty_refresh'})
    s.transitions[('lobby', 'bounty_refresh')] = 'lobby'
    assert f.run(p)['state'] == 'checked_unverified'
    assert ('lobby', 'bounty_refresh') in s.calls
    assert not any(n.startswith('bounty_join_') for _, n in s.calls) and not j.receipts


def test_refresh_cooldown_waits_before_searching_new_card():
    s, f, p, _, _, ident, _ = make()
    s.scenes['cooldown'] = {'bounty_lobby', 'bounty_cooldown', 'bounty_count', 'back'}
    s.texts[('cooldown', 'bounty_count')] = '1'
    s.transitions[('parent', 'daily_card')] = 'cooldown'
    pause = s.pause
    def advance():
        pause()
        if s.scene == 'cooldown' and s.clock >= 4:
            s.scene = 'lobby'
    f.pause = advance
    assert f.run(p)['state'] == 'completed'
    assert not any(scene == 'cooldown' for scene, _ in s.calls)


@pytest.mark.parametrize('task', ['weekly_summon', 'treasure'])
def test_unrecorded_extra_slots_are_not_invented(task):
    s, f, p, j, mode, ident, _ = make(task)
    s.scenes['lobby'].difference_update({mode+'_row_'+ident, mode+'_join_'+ident})
    s.scenes['lobby'].update({mode+'_row_slot_1_'+ident, mode+'_join_slot_1_'+ident})
    assert f.run(p)['state'] == 'checked_unverified'
    assert not any('join_' in n for _, n in s.calls) and not j.receipts


@pytest.mark.parametrize('missing', ['bounty_lobby', 'bounty_refresh'])
def test_refresh_requires_both_known_lobby_and_refresh_target(missing):
    s, f, p, j, _, ident, _ = make()
    s.scenes['lobby'].difference_update({'bounty_row_'+ident, 'bounty_join_'+ident})
    s.scenes['lobby'].add('bounty_refresh')
    s.scenes['lobby'].remove(missing)
    assert f.run(p)['state'] == 'checked_unverified'
    assert ('lobby', 'bounty_refresh') not in s.calls and not j.receipts


@pytest.fixture
def queue_graph(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.syspath_prepend(str(root/'scripts'))
    import pve_graphs
    base = json.loads((root/'vendor/mr3a/resource/pipeline/扩展玩法.json').read_text('utf8'))
    previous = json.loads((root/'vendor/mr3a/resource/pipeline/公共周常.json').read_text('utf8'))
    monkeypatch.setattr(pve_graphs, 'gameplay_graphs', lambda source: {'扩展玩法': base})
    pipeline = tmp_path/'assets/resource/pipeline'
    pipeline.mkdir(parents=True)
    (pipeline/'S_SS+.json').write_text(json.dumps({'S_SS+点击召令悬赏': previous['玩法_summon_entry']}), 'utf8')
    return pve_graphs.pve_graphs(tmp_path)['公共周常']


def test_second_card_graph_binds_its_identity_team_size_and_own_join_button(queue_graph):
    node = queue_graph['玩法_bounty_row_slot_1_bounty_A_刀疤蝠']['recognition']['param']
    assert set(node['all_of']) == {'玩法_bounty_lobby', '玩法_bounty_slot_1_grade_A',
        '玩法_bounty_slot_1_bounty_A_刀疤蝠_name', '玩法_bounty_slot_1_team', '玩法_bounty_slot_1_plus'}
    join = queue_graph['玩法_bounty_join_slot_1_bounty_A_刀疤蝠']['recognition']['param']
    # The explicit fresh row authorizer above proves identity once. The
    # separate target only selects this card's adjacent button, like slot 0.
    assert join['all_of'] == ['玩法_bounty_slot_1_plus']
    assert queue_graph['玩法_bounty_slot_1_plus']['recognition']['param']['roi'] == [725, 250, 105, 115]
    for name in ('bounty_slot_1_grade_A', 'bounty_slot_1_bounty_A_刀疤蝠_name', 'bounty_slot_1_team'):
        x, y, w, h = queue_graph['玩法_'+name]['recognition']['param']['roi']
        assert 470 <= x < x+w <= 835 and 185 <= y < y+h <= 370
    assert not any(name.startswith(('玩法_summon_row_slot_', '玩法_treasure_row_slot_')) for name in queue_graph)


def test_second_card_expiry_keeps_global_failure_toast_but_not_first_card(queue_graph):
    spec = queue_graph['玩法_bounty_slot_1_expired']['recognition']
    assert spec['type'] == 'Or'
    assert set(spec['param']['any_of']) == {'玩法_bounty_slot_1_expired_card', '玩法_bounty_join_failed_toast'}
    toast = queue_graph['玩法_bounty_join_failed_toast']['recognition']
    assert toast == dict(type='Or',param=dict(any_of=['日常试炼_join_expired_toast','玩法_bounty_full_toast']))
    card = queue_graph['玩法_bounty_slot_1_expired_card']['recognition']
    assert card['param']['roi'] == [725, 275, 110, 65]


@pytest.mark.parametrize('file', ['daily-core-device/bounty_join.png', 'daily-bounty-20260907/lobby_ready.png'])
def test_recorded_second_join_color_box_stays_inside_second_card(queue_graph, file):
    import cv2
    import numpy as np
    path = Path(__file__).resolve().parents[1]/'.local'/file
    if not path.exists():
        pytest.skip('private recorded lobby unavailable')
    image = cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(), np.uint8), 1), (1280, 720), interpolation=cv2.INTER_AREA)
    params = queue_graph['玩法_bounty_slot_1_plus']['recognition']['param']
    x, y, w, h = params['roi']
    # Maa JColorMatch defaults to RGB (method=4); cv2 decode produces BGR.
    roi = cv2.cvtColor(image[y:y+h, x:x+w], cv2.COLOR_BGR2RGB)
    mask = cv2.inRange(roi, np.array(params['lower'][0]), np.array(params['upper'][0]))
    count, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    largest = max(stats[1:], key=lambda row: row[cv2.CC_STAT_AREA])
    assert count > 1 and largest[cv2.CC_STAT_AREA] >= params['count']
    cx = x+largest[0]+largest[2]/2
    cy = y+largest[1]+largest[3]/2
    assert 755 <= cx <= 805 and 280 <= cy <= 330


@pytest.mark.parametrize('file,available,expired',[
    ('../daily-core-device/bounty_join.png',True,False),
    ('../daily-bounty-20260907/lobby_ready.png',True,False),
    # The fading toast is unreadable, but still obscures the card identity.
    ('../daily-core-device/bounty_reopen.png',False,False),
    ('../daily-bounty-20260907/bounty_run3-frames/012.png',False,True),
])
def test_native_recorded_second_bounty_card_identity_and_global_failure(native,queue_graph,file,available,expired):
    image=frame(file)
    def check(reco):
        row='玩法_bounty_row_slot_1_bounty_A_刀疤蝠'
        # The failure toast physically covers the second name or team count.
        # It must not authorize a new join until that content is visible again.
        assert reco(row,image,queue_graph).hit==available
        if available:assert reco('玩法_bounty_join_slot_1_bounty_A_刀疤蝠',image,queue_graph).hit
        assert reco('玩法_bounty_slot_1_expired',image,queue_graph).hit==expired
        # The first card cannot prove the missing second-card name or grade.
        for name in ('bounty_slot_1_grade_A','bounty_slot_1_bounty_A_刀疤蝠_name','bounty_slot_1_team'):
            x,y,w,h=queue_graph['玩法_'+name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco(row,masked,queue_graph).hit,name
    in_native_context(native,image,check)


def test_bounty_fresh_rows_always_prove_their_own_lobby_and_card(queue_graph):
    from ninja_daily.pve_modes import BOUNTY_BOSSES
    for slot in ('','slot_1_'):
        prefix='bounty_slot_1_' if slot else 'bounty_'
        for grade in ('A','B'):
            for boss in BOUNTY_BOSSES:
                identity='bounty_'+grade+'_'+boss
                parts=queue_graph['玩法_bounty_row_'+slot+identity]['recognition']['param']['all_of']
                assert parts==['玩法_bounty_lobby',
                    '玩法_'+(prefix+'grade_'+grade if slot else 'bounty_row_grade_'+grade),
                    '玩法_'+(prefix if slot else '')+identity+'_name',
                    '玩法_'+(prefix+'team' if slot else 'bounty_row_team'),'玩法_'+prefix+'plus']


@pytest.mark.parametrize('failure',['missing','stale'])
def test_bounty_replans_a_new_snapshot_after_three_uncommitted_fresh_failures(failure):
    from ninja_daily.visual_flow import FlowStopped
    s,f,p,j,_,ident,_=make();second_bounty(s,ident);s.scene='lobby'
    capture=s.capture;ready=s.ready;captures=[];stales=0
    s.scenes['unstable']=set(s.scenes['lobby'])-{'bounty_row_slot_1_'+ident}
    s.texts[('unstable','bounty_count')]='1'
    def take():
        if failure=='missing' and len(captures)<5:
            s.scene='unstable' if 1<=len(captures)<=3 else 'lobby'
        image=capture();captures.append(image);return image
    def delayed(gesture=False):
        nonlocal stales
        ready(gesture)
        if failure=='stale' and gesture and stales<3:
            stales+=1;s.clock+=1.75
    s.capture=take;s.ready=delayed
    assert f.join('bounty',(ident,),60,'bounty_count',4)==ident
    assert s.calls==[('lobby','bounty_join_slot_1_'+ident)] and not j.receipts
    assert len(captures)>=7
    replans=[e for e in f.evidence if e.get('kind')=='pre_action_replan']
    assert len(replans)==1 and replans[0]['dispatched'] is False
    assert replans[0]['reason_type']==('MissingPreActionProof' if failure=='missing' else 'StalePreAction')
    assert 'success' not in replans[0]


def test_bounty_replan_discards_old_identity_and_verifies_the_new_room():
    from ninja_daily.visual_flow import MissingPreActionProof
    s,f,p,j,_,old,_=make();s.scene='lobby';new='bounty_B_青炎剑'
    original=f.act;attempts=[]
    def act(target,proofs=(),**kwargs):
        if target.startswith('bounty_join_'):
            attempts.append(target)
            if len(attempts)==1:
                s.scenes['lobby'].difference_update({'bounty_row_'+old,'bounty_join_'+old})
                s.scenes['lobby'].update({'bounty_row_'+new,'bounty_join_'+new})
                s.transitions[('lobby','bounty_join_'+new)]='room'
                s.scenes['room'].discard('bounty_room_'+old);s.scenes['room'].add('bounty_room_'+new)
                raise MissingPreActionProof('first snapshot disappeared')
        return original(target,proofs,**kwargs)
    f.act=act
    assert f.join('bounty',(old,new),60,'bounty_count',4)==new
    assert attempts==['bounty_join_'+old,'bounty_join_'+new]
    assert s.calls==[('lobby','bounty_join_'+new)] and not j.receipts


def test_bounty_replan_rechecks_counter_before_another_join():
    from ninja_daily.visual_flow import MissingPreActionProof,FlowStopped
    s,f,p,j,_,ident,_=make();s.scene='lobby';original=f.act;attempts=[]
    def act(target,proofs=(),**kwargs):
        if target.startswith('bounty_join_'):
            attempts.append(target);s.texts[('lobby','bounty_count')]='0'
            raise MissingPreActionProof('card changed')
        return original(target,proofs,**kwargs)
    f.act=act
    with pytest.raises(FlowStopped,match='用尽'):f.join('bounty',(ident,),60,'bounty_count',4)
    assert len(attempts)==1 and not s.calls and not j.receipts


@pytest.mark.parametrize('failure',['missing','stale'])
def test_bounty_replan_never_restarts_the_original_wait_budget(failure):
    from ninja_daily.visual_flow import MissingPreActionProof,StalePreAction,FlowStopped
    s,f,p,j,_,ident,_=make();s.scene='lobby';original=f.act;attempted_at=[]
    error=MissingPreActionProof if failure=='missing' else StalePreAction
    def act(target,proofs=(),**kwargs):
        if target.startswith('bounty_join_'):
            attempted_at.append(s.clock);s.clock+=1
            raise error('uncommitted')
        return original(target,proofs,**kwargs)
    f.act=act
    with pytest.raises(FlowStopped):f.join('bounty',(ident,),60,'bounty_count',4)
    assert 1<len(attempted_at)<60 and max(attempted_at)<60 and s.clock<65
    assert not any('join_' in n for _,n in s.calls) and not j.receipts and s.scene=='home'


def test_bounty_local_deadline_is_checked_after_last_readiness_without_blocking_session():
    from ninja_daily.visual_flow import FlowStopped
    s,f,p,j,_,ident,_=make();s.scene='lobby';s.deadline=900;ready=s.ready
    delayed_once=False
    def delayed(gesture=False):
        nonlocal delayed_once
        ready(gesture)
        if gesture and not delayed_once:s.clock=1.1;delayed_once=True
    s.ready=delayed
    with pytest.raises(FlowStopped):f.join('bounty',(ident,),1,'bounty_count',4)
    assert s.scene=='home' and all(target=='back' for _,target in s.calls)
    assert not j.receipts and not s.failure and s.deadline==900
    assert f._bounty_join_end is None
    s.ready()


@pytest.mark.parametrize('failure',['native','cancel','guard','dispatch'])
def test_bounty_replan_does_not_catch_failures_without_pre_dispatch_proof(failure):
    from ninja_daily.visual_flow import FlowStopped
    s,f,p,j,_,ident,_=make();s.scene='lobby';original=f.act;attempts=[]
    def act(target,proofs=(),**kwargs):
        if target.startswith('bounty_join_'):
            attempts.append(target)
            if failure=='guard':raise FlowStopped('邀请页面')
            if failure!='dispatch':raise RuntimeError(failure)
        return original(target,proofs,**kwargs)
    f.act=act
    if failure=='dispatch':s.click=lambda *a:False
    with pytest.raises((FlowStopped,RuntimeError)):f.join('bounty',(ident,),60,'bounty_count',4)
    assert len(attempts)==1 and not j.receipts
    assert not any(e.get('kind')=='pre_action_replan' for e in f.evidence)


@pytest.mark.parametrize('task',['weekly_summon','treasure'])
def test_bounty_replanning_does_not_expand_other_public_modes(task):
    from ninja_daily.visual_flow import MissingPreActionProof
    s,f,p,j,mode,ident,_=make(task);s.scene='lobby'
    calls=[]
    def act(*args,**kwargs):calls.append(args);raise MissingPreActionProof('not bounty')
    f.act=act
    with pytest.raises(MissingPreActionProof):f.join(mode,(ident,),60)
    assert len(calls)==1 and not s.calls and not j.receipts
