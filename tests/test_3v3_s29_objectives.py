"""Replay the actual S29 task table; ACKs below are explicit test doubles."""
import time
import pytest

from ninja_daily.daily_objectives import read_3v3_daily
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from test_duel_daily_objectives import native, base_native
from test_gameplay_visuals import frame, in_native_context

FILES = {'lobby':'oct02_r123_3v3_s29.png', 'top':'oct02_r124_s29_daily_probe.png',
         'bottom':'oct02_r124_s29_daily_bottom_probe.png',
         'repeat':'oct02_r124_s29_daily_bottom_repeat.png'}


def replay(native, *, missing=None):
    images = {key:frame(name) for key,name in FILES.items()}
    if missing:
        page, roi = missing
        x,y,w,h = roi
        images[page][y:y+h,x:x+w] = 0
    class Session:
        deadline = None
        def __init__(self): self.scene='lobby';self.calls=[];self.bottom_captures=0
        def ready(self, *args): pass
        def capture(self):
            if self.scene=='bottom':
                self.bottom_captures+=1
                return images['repeat' if self.bottom_captures>1 else 'bottom']
            return images[self.scene]
        def click(self,x,y):
            if self.scene=='lobby':
                assert 850<=x<=935 and 74<=y<=99
                self.calls.append('open');self.scene='top'
            else:
                assert self.scene=='bottom' and 1125<=x<=1200 and 95<=y<=165
                self.calls.append('close');self.scene='lobby'
            return True
        def swipe(self,x,y,x2,y2,duration):
            assert self.scene=='top' and y2<y
            self.calls.append('scroll');self.scene='bottom';return True
    session=Session()
    def operation(reco):
        flow=GameplayFlow(session,reco,pause=lambda:None)
        if missing:
            with pytest.raises(FlowStopped):read_3v3_daily(flow)
            assert not flow.evidence and flow.starts==flow.completed==0
        else:
            result=read_3v3_daily(flow)
            assert [(r['id'],r['current'],r['target']) for r in result['objectives']] == [
                ('participate',0,3),('boss',0,2),('goldfish',0,2000),('damage',0,100000)]
            assert all(r['claimed']=='unknown' and not r['reached'] for r in result['objectives'])
            assert session.calls==['open','scroll','close'] and session.scene=='lobby'
            assert flow.starts==flow.completed==0
    in_native_context(native,images['lobby'],operation)


def test_actual_s29_top_bottom_repeat_are_one_consistent_four_goal_read(native):
    replay(native)


@pytest.mark.parametrize('roi',[(535,322,270,38),(1020,300,125,33),
                               (535,432,270,38),(1020,410,125,33)])
def test_missing_new_top_goal_cannot_fall_back_to_old_season(native,roi):
    replay(native,missing=('top',roi))


def test_actual_new_damage_and_kill_fields_have_exact_denominators(native):
    image=frame(FILES['bottom'])
    def check(reco):
        for name in ('s29_bottom_boss_label','s29_bottom_boss_value',
                     's29_bottom_damage_label','s29_bottom_damage_value','s29_bottom','bottom'):
            result=reco('玩法_3v3_daily_'+name,image)
            print(name,result.hit,result.raw_detail)
            assert result.hit,name
        assert not reco('玩法_3v3_daily_bottom_legacy',image).hit
    in_native_context(native,image,check)
