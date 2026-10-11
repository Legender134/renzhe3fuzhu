"""October sweep quantities and recovery before invitation settings."""
from types import SimpleNamespace
import time
import pytest
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.journal import Journal
from ninja_daily.resource_actions import ResourceFlow
from test_village_reward_native import reward_native,base_native
from test_gameplay_visuals import frame,in_native_context


def test_current_whole_quantity_and_all_receipt_fields(reward_native):
    engine,graph=reward_native;im=frame('oct02_r110_progress1.png')
    def check(reco):
        name='预算_village_random_3_count_1_1'
        assert reco(name,im).hit
        assert reco('预算_village_receipt',im).hit
        assert reco('玩法_village_reward',im).hit
        for roi in ([0,0,350,100],[1100,209,130,49],[552,85,182,58],
                    [342,419,116,42],[587,419,116,42],[832,419,116,42],
                    [416,348,50,40],[661,348,50,40],[906,348,50,40],[546,617,194,51]):
            bad=im.copy();x,y,w,h=roi;bad[y:y+h,x:x+w]=0
            assert not reco('预算_village_receipt',bad).hit,roi
        fallback=graph[name+'_default']['recognition']['param']
        assert fallback['roi']==[661,348,50,40]
        assert fallback['expected']==['^[xX×]1$'] and fallback['threshold']==.8
        assert fallback['only_rec'] is True
    in_native_context(engine,im,check)


@pytest.mark.parametrize('amount',[0,2,3,10,11,100,1000])
def test_current_middle_quantity_rejects_wrong_and_multiple_digits(reward_native,amount):
    import cv2
    engine,_=reward_native;im=frame('oct02_r110_progress1.png')
    im[348:388,575:712]=(20,20,20)
    text='X'+str(amount)
    width=cv2.getTextSize(text,cv2.FONT_HERSHEY_SIMPLEX,.75,2)[0][0]
    cv2.putText(im,text,(707-width,379),cv2.FONT_HERSHEY_SIMPLEX,.75,
                (255,255,255),2,cv2.LINE_AA)
    def check(reco):
        assert not reco('预算_village_random_3_count_1_1',im).hit,amount
        assert not reco('预算_village_receipt',im).hit,amount
    in_native_context(engine,im,check)


def test_current_pending_receipt_confirms_with_fresh_proof(reward_native,tmp_path):
    engine,_=reward_native;im=frame('oct02_r110_progress1.png');calls=[]
    journal=Journal(tmp_path);journal.start_run({'tasks':['village']})
    class Session:
        captured=0
        def ready(self,gesture=False):
            if gesture:assert time.monotonic()-self.captured<1.7
        def capture(self):self.captured=time.monotonic();return im
        def click(self,*point):self.ready(True);calls.append(point);return True
        def block_gestures(self,reason):pytest.fail(reason)
    def check(reco):
        f=ResourceFlow(Session(),None,reco,pause=lambda:None,journal=journal)
        f.pending=True;f.receipt('village');f._navigate('village_receipt')
        assert not f.pending and len(journal.data['receipts'])==1
    in_native_context(engine,im,check)
    assert len(calls)==1


@pytest.mark.parametrize('failure',[False,True])
def test_invitation_recovery_must_finish_before_opening_settings(monkeypatch,failure):
    from ninja_daily import resource_actions
    calls=[]
    class Flow:
        session=object();journal=object();recognize=object();pause=object()
        evidence=[];page='reward'
        def capture(self):calls.append('capture')
        def hit(self,name):return name=='village_reward' and self.page=='reward' or name=='home' and self.page=='home'
        def require(self,name):assert name=='home' and self.page=='home'
        def home(self,*a):pytest.fail('reward cannot navigate through generic HOME')
        def _preproof(self,action):calls.append('open_settings')
        def wait(self,*a,**kw):calls.append('settings_arrived')
        def _arena_menu_call(self,operation):return operation()
    f=Flow();f.evidence=[]
    class Recovery:
        def __init__(self,session,ledger,recognize,**kw):
            assert session is f.session and ledger is None and recognize is f.recognize
            assert kw==dict(pause=f.pause,journal=f.journal)
            self.evidence=[dict(kind='reward_recovery',success=not failure)]
        def _recover_village_reward(self):
            calls.append('recover')
            if failure:raise RuntimeError('unknown destination')
            f.page='home'
    monkeypatch.setattr(resource_actions,'ResourceFlow',Recovery)
    ui=InvitationUI(f)
    if failure:
        with pytest.raises(RuntimeError,match='unknown'):ui.enter()
        assert calls==['capture','recover'] and not ui.opened
    else:
        ui.enter();assert calls==['capture','recover','capture','open_settings','settings_arrived']
        assert ui.opened
    assert f.evidence==[dict(kind='reward_recovery',success=not failure)]
