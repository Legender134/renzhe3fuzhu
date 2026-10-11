from test_quiz_weekly_native import native,base_native
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.quiz_weekly import QuizWeeklyFlow


def test_recorded_season_arena_returns_with_original_guard_and_age_limit(native):
    im=frame('sep26_r33_quiz_last.png');calls=[]
    class Session:
        def ready(self,*a):pass
        def capture(self):return im
        def click(self,x,y):calls.append((x,y));return True
    def check(reco):
        f=QuizWeeklyFlow(Session(),reco,pause=lambda:None)
        assert f.return_step('arena','back')
        assert 1<=f.frame_epoch<=3
    in_native_context(native,im,check)
    assert len(calls)==1 and 20<=calls[0][0]<=100 and 10<=calls[0][1]<=85
