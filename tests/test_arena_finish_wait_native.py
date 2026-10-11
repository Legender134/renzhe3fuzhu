"""Actual r145 delayed-score/loading/lobby frames; host input is simulated."""
import time
from types import SimpleNamespace
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_recorded_delayed_score_is_known_until_complete_lobby(native):
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    images=[frame(n) for n in (
        'ea422fc8d2d84c45a1671d036cebf0be-2f13c0bb38e547ad8f7dd1ad174578bb.png',
        'oct03_r145_a_03.png','oct03_r145_a_04.png')]
    def run(reco):
        assert reco('玩法_arena_settlement',images[0]).hit
        assert not reco('玩法_arena',images[0]).hit
        assert reco('玩法_loading',images[1]).hit
        assert reco('玩法_arena',images[2]).hit
        # Repeat the actual score after the sole acknowledgement, then load.
        sequence=iter([images[0],images[0],images[0],images[1],images[2]])
        calls=[]
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(sequence),
                          click=lambda *a:(calls.append(a) or True),deadline=time.monotonic()+15)
        f=GameplayFlow(s,reco,pause=lambda:None)
        BattleFlow(f).finish_arena_result()
        assert len(calls)==1 and not f.starts and not f.completed
        assert f.evidence[-1]==dict(name='竞技场结算返回大厅',kind='navigation',success=True,
            confirmation_acknowledged=True,score_wait_frames=2,loading_frames=1)
    in_native_context(native,images[0],run)
