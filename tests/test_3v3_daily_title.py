"""Keep the entire daily-lobby title while excluding the adjacent info icon."""
from pathlib import Path
import importlib.util
from test_duel_daily_objectives import native,base_native
from test_gameplay_visuals import frame,in_native_context

ROOT=Path(__file__).resolve().parents[1]
ACTUAL='goal_3v3_complete_arrival_failure.png'
NODE='玩法_3v3_daily_lobby_title'
ROI=[95,8,220,70]


def generated():
    spec=importlib.util.spec_from_file_location('daily_title_source',ROOT/'scripts/duel_daily_graphs.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.duel_daily_graphs()['决斗每日目标']


def test_title_roi_preserves_complete_anchored_text_threshold_and_action():
    node=generated()[NODE]
    assert node['recognition']==dict(type='OCR',param=dict(roi=ROI,expected=[r'^3[Vv]3决斗场$'],threshold=.8))
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


def test_native_current_source_recovers_actual_title(native):
    def check(reco):
        result=reco(NODE,frame(ACTUAL))
        print('actual-daily-title-source',result.hit,result.raw_detail,flush=True)
        assert result.hit is True
    in_native_context(native,frame(ACTUAL),check)


def test_native_exact_candidate_preserves_recorded_lobbies(native):
    override={NODE:{'recognition':{'param':{'roi':ROI}}}}
    files=(ACTUAL,'goal_day8_3v3_lobby.png','goal_day8_3v3_panel_closed.png',
           'goal_3v3_open_one_failure.png','goal_3v3_team_exit_lobby_stable.png',
           'goal_3v3_solo_fixed_failure.png')
    def check(reco):
        for file in files:
            result=reco(NODE,frame(file),override)
            print('daily-title-candidate',file,result.hit,result.raw_detail,flush=True)
            assert result.hit is True,file
        result=reco('玩法_3v3_daily_open',frame(ACTUAL),override)
        assert result.hit is True,result.raw_detail
    in_native_context(native,frame(ACTUAL),check)


def test_native_title_and_entry_masks_still_block_full_open(native):
    override={NODE:{'recognition':{'param':{'roi':ROI}}}}
    image=frame(ACTUAL)
    def check(reco):
        for label,(x,y,w,h) in (('entire_title',ROI),('first_3V3',(95,8,100,70)),
                ('final_character',(273,8,42,70)),('daily_label',(850,74,85,25))):
            masked=image.copy();masked[y:y+h,x:x+w]=0
            result=reco('玩法_3v3_daily_open',masked,override)
            assert result.hit is False,(label,result.raw_detail)
        for file in ('goal_3v3_return_team_research.png','expanded_arena_fix9_paused.png'):
            assert reco('玩法_3v3_daily_open',frame(file),override).hit is False,file
    in_native_context(native,image,check)
