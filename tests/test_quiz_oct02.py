"""The recorded traditional glyph must resolve only the exact existing row."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import native, frame, in_native_context
from ninja_daily.quiz import load_bank, select_answer, make_recognition

VENDOR=Path(__file__).resolve().parents[1]/'vendor/mr3a'
QUESTION='小椒自带的廚具武器的名字是?'
TARGET=[828,351,165,36]


def test_exact_observed_glyph_alias_preserves_existing_bank():
    path=VENDOR/'resource/data/老板娘问答.json';before=path.read_bytes()
    bank=load_bank(VENDOR)
    assert select_answer('第1/10问:'+QUESTION,[('A.爆炎辣锅',TARGET)],bank)==TARGET
    assert path.read_bytes()==before
    assert select_answer(QUESTION,[('A.爆炎辣锅',TARGET)],
        [*bank,{'问题':QUESTION,'答案':'大肉叉'}]) is None


@pytest.mark.parametrize('question',[QUESTION.replace('小椒','小黑'),
    QUESTION.replace('自带','不是自带'),
    QUESTION.replace('廚具','兵器'),QUESTION[:-1]])
def test_observed_alias_does_not_enable_different_questions(question):
    assert select_answer(question,[('A.爆炎辣锅',TARGET)],load_bank(VENDOR)) is None


def test_actual_first_question_native_selects_exact_a_without_input(native):
    im=frame('oct02_r105_progress2.png')
    def check(reco):
        assert reco('玩法_quiz_page',im).hit
        answer=make_recognition(VENDOR)
        result=answer.analyze(SimpleNamespace(run_recognition=reco),SimpleNamespace(image=im))
        assert list(result.box)==TARGET and answer.answered_rounds=={1}
    in_native_context(native,im,check)


def test_invitation_recovery_returns_from_proved_quiz_then_arena(native):
    from ninja_daily.duel_modes import GameplayFlow
    order=['quiz_page','arena','duel','home']
    images={n:frame(file) for n,file in zip(order,['oct02_r105_progress2.png',
        'arena_stable.png','duel_hall.png','duel_back_home.png'])}
    s=SimpleNamespace(scene='quiz_page',calls=[],clock=0.,deadline=None)
    s.ready=lambda *a:None;s.capture=lambda:images[s.scene]
    s.pause=lambda:setattr(s,'clock',s.clock+.4)
    def click(x,y):
        assert x<125 and y<100
        s.calls.append(s.scene);s.scene=order[order.index(s.scene)+1];return True
    s.click=click
    def check(reco):
        from ninja_daily.duel_modes import GameplayFlow
        f=GameplayFlow(s,reco,pause=s.pause,now=lambda:s.clock)
        f.home('arena');assert f.hit('home')
    in_native_context(native,images['quiz_page'],check)
    assert s.calls==order[:-1] and s.deadline is None
