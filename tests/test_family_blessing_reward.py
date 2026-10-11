"""A recorded family reward alone authorizes its once-only confirmation."""
from types import SimpleNamespace
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_family_blessing import make


def reward_flow(*,recover=False):
    s,f,j=make(start='reward' if recover else 'panel')
    leaves={'family_blessing_reward_family_title','family_blessing_count_one','family_blessing_reward_title',
            'family_blessing_reward_currency','family_blessing_reward_amount','family_blessing_reward_confirm_text'}
    s.proofs['reward']=leaves|{'family_blessing_title','family_blessing_count','family_blessing_panel'}
    s.proofs['paid']=s.proofs['panel']-{'family_blessing_free'}
    original=f.recognize;s.amount='x20';s.after_count=1
    def reco(name,image):
        n=name.removeprefix('玩法_')
        if n in ('family_blessing_reward','family_blessing_reward_confirm'):
            hit=all(part in s.proofs[image] for part in leaves)
            d=original('玩法_family_blessing_reward_confirm_text',image)
            d.hit=hit;d.box=d.box if hit else None
            return d
        d=original(name,image)
        if n=='family_blessing_count' and image in ('reward','paid'):
            d.filtered_results[0].text=f'今日已祈福次数:{s.after_count}/5'
        if n=='family_blessing_reward_amount':d.filtered_results[0].text=s.amount
        return d
    f.recognize=reco;click=s.click
    def dispatch(x,y):
        if s.scene=='reward':
            assert (x,y)==tuple(int(a+b//2) for a,b in zip(reco('玩法_family_blessing_reward_confirm_text','reward').box[:2],reco('玩法_family_blessing_reward_confirm_text','reward').box[2:]))
            s.calls.append(('reward','family_blessing_reward_confirm'));s.scene='paid';return True
        if s.scene=='paid':s.scene='panel'
        result=click(x,y)
        if s.scene=='unknown':s.scene='reward'
        return result
    s.click=dispatch;j.receipts=[]
    def receipt(task,image,label):
        assert task=='family_blessing' and image=='reward' and label=='reward'
        item={'path':'reward.png','label':label};j.receipts.append(item);return item
    j.record_receipt=receipt
    return s,f,j


def test_new_free_claim_saves_one_real_reward_then_confirms_count_and_home():
    s,f,j=reward_flow();r=f.run()
    assert r['state']=='completed' and s.scene=='home' and f.attempted
    assert [n for _,n in s.calls]==['family_blessing_button','family_blessing_reward_confirm','family_blessing_back','family_return']
    assert len(j.receipts)==1
    assert any(e.get('currency')=='家族币' and e.get('amount')==20 for e in r['evidence'])


def test_existing_reward_recovery_never_claims_or_creates_new_reward_receipt():
    s,f,j=reward_flow(recover=True);r=f.run()
    assert r['state']=='completed' and s.scene=='home' and not f.attempted and not j.receipts
    assert [n for _,n in s.calls]==['family_blessing_reward_confirm','family_blessing_back','family_return']
    assert any(e.get('kind')=='reward_recovery' and e.get('confirmed') for e in r['evidence'])


def test_confirmation_can_wait_for_departing_reward_overlay_without_clicking_twice():
    s,f,j=reward_flow(recover=True);click=s.click;capture=s.capture;s.linger=0
    def dispatch(*a):
        was=s.scene;result=click(*a)
        if was=='reward':s.scene='reward';s.linger=3
        return result
    def next_frame():
        if s.linger:
            s.linger-=1
            if not s.linger:s.scene='paid'
        return capture()
    s.click=dispatch;s.capture=next_frame
    assert f.run()['state']=='completed'
    assert sum(n=='family_blessing_reward_confirm' for _,n in s.calls)==1


@pytest.mark.parametrize('missing',['family_blessing_reward_family_title','family_blessing_count_one','family_blessing_reward_title',
    'family_blessing_reward_currency','family_blessing_reward_amount','family_blessing_reward_confirm_text'])
def test_incomplete_existing_reward_never_confirms(missing):
    s,f,j=reward_flow(recover=True);s.proofs['reward'].remove(missing)
    with pytest.raises(FlowStopped):f.run()
    assert not s.calls and not j.receipts and not f.attempted


@pytest.mark.parametrize('amount',['x0','x-20','x20 x30','20?',''])
def test_reward_amount_must_be_one_complete_positive_integer(amount):
    s,f,j=reward_flow(recover=True);s.amount=amount
    with pytest.raises(FlowStopped):f.run()
    assert not s.calls and not j.receipts


def test_reward_requires_two_consecutive_complete_frames():
    s,f,j=reward_flow(recover=True);capture=s.capture
    def alternating():
        if s.captures%2:s.proofs['reward'].discard('family_blessing_reward_currency')
        else:s.proofs['reward'].add('family_blessing_reward_currency')
        return capture()
    s.capture=alternating
    with pytest.raises(FlowStopped):f.run()
    assert not s.calls and not j.receipts and s.clock<=12.4


@pytest.mark.parametrize('defect',['count','currency','amount','danger','stale'])
def test_new_confirmation_frame_must_keep_full_reward_and_safety(defect):
    s,f,j=reward_flow(recover=True);act=f.act
    def changed(target,*a,**kw):
        if target=='family_blessing_reward_confirm':
            if defect in ('count','currency'):s.proofs['reward'].remove('family_blessing_count_one' if defect=='count' else 'family_blessing_reward_currency')
            elif defect=='amount':s.amount='x21'
            elif defect=='danger':
                reco=f.recognize;f.recognize=lambda n,i:SimpleNamespace(hit=True) if n=='玩法_pve_navigation_guard' else reco(n,i)
            else:
                ready=s.ready
                def old(gesture=False):
                    if gesture:s.clock+=1.75
                    ready(gesture)
                s.ready=old
        return act(target,*a,**kw)
    f.act=changed
    with pytest.raises((FlowStopped,RuntimeError)):f.run()
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('defect',['count','free','overlay'])
def test_after_confirm_requires_one_of_five_nonfree_and_no_reward_overlay(defect):
    s,f,j=reward_flow(recover=True);click=s.click
    def dispatch(*a):
        was=s.scene;result=click(*a)
        if was=='reward':
            if defect=='count':s.after_count=2
            elif defect=='free':s.proofs['paid'].add('family_blessing_free')
            else:s.proofs['paid'].add('family_blessing_reward_title')
        return result
    s.click=dispatch
    with pytest.raises(FlowStopped):f.run()
    assert s.calls==[('reward','family_blessing_reward_confirm')] and not j.receipts
