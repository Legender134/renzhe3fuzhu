"""Actual October full runner HUD and ready ninjutsu, fake input only."""
from types import SimpleNamespace
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.duel_modes import GameplayFlow
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context, probe


def test_actual_ready_runner_dispatches_skill_once_without_boss(native):
    image=frame('oct03_r146_retry_c_05.png')
    class Done(RuntimeError):pass
    def check(recognize):
        calls=[]
        def capture():
            if calls:raise Done()
            return image
        session=SimpleNamespace(ready=lambda *a:None,capture=capture,
            click=lambda *a:calls.append(a) or True,block_gestures=lambda r:None)
        # Fixed clock tests visual authorization separately from device latency.
        flow=GameplayFlow(session,recognize,now=lambda:0.,pause=lambda:None)
        with pytest.raises(Done):BattleFlow(flow).run('arena',seconds=15)
        assert calls==[(80,330)]
        record=next(row for row in flow.evidence if row.get('kind')=='basic_attempts')
        assert record['attempts']=={'ultimate':1} and record['activated'] is False
        assert record['phases']==['runner']
    in_native_context(native,image,check)


@pytest.mark.parametrize('field',['ultimate_weili_gold','ultimate_weili_red','ultimate_ready_ring'])
def test_actual_runner_skill_requires_all_ready_parts(native,graph,field):
    image=frame('oct03_r146_retry_c_05.png').copy()
    x,y,w,h=graph['玩法_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    assert not probe(native,'arena_ultimate_ready',image)


def test_actual_partially_filled_top_portrait_is_not_a_ready_runner_skill(native):
    assert not probe(native,'arena_ultimate_ready',frame('oct03_r146_retry_b_00.png'))
