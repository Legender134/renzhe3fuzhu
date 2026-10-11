"""Actual #99 chest opening to complete loot and final; all input is fake."""
import time
from types import SimpleNamespace

from test_arena_free_chest import OPENING, READY, FINAL
from test_gameplay_visuals import frame, in_native_context
from test_narrow_result_visuals import native, base_native, graph


def test_native_actual_pending_expands_then_records_complete_chest_and_final_once(
        native, tmp_path):
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.combat import BattleFlow
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.journal import Journal

    images={name:frame(file) for name,file in (
        ('pending',OPENING),('chest',READY),('final',FINAL))}

    def check(reco):
        class Session:
            def __init__(self):
                self.state='pending';self.calls=[];self.captures=[]
                self.deadline=time.monotonic()+18
            def ready(self,*args):
                if time.monotonic()>=self.deadline:raise RuntimeError('deadline')
            def capture(self):
                self.captures.append(self.state);return images[self.state]
            def click(self,x,y):
                self.calls.append((self.state,x,y))
                assert self.state=='chest'
                self.state='final';return True
            def block_gestures(self,reason):raise RuntimeError(reason)

        session=Session();journal=Journal(tmp_path/'journal')
        journal.start_run({'tasks':['arena']})
        context=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        def pause():
            if session.state=='pending':session.state='chest'
        flow=GameplayFlow(session,context.run_recognition,journal=journal,pause=pause)

        assert BattleFlow(flow)._arena_results(session.deadline,battle_seen=True)==1
        assert session.captures[0]=='pending' and session.captures[-2:]==['final','final']
        assert len(session.calls)==1 and session.calls[0][0]=='chest'
        assert [row['label'] for row in journal.data['receipts']]==['reward','settlement']
        assert [row['attempted'] for row in flow.evidence
                if row.get('kind')=='postbattle_steps']==[['chest']]
        print('arena-chest-pending-native',dict(captures=session.captures,
              calls=session.calls,receipts=['reward','settlement']),flush=True)

    in_native_context(native,images['pending'],check)
