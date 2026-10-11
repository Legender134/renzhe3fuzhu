"""Draft: 180/300 are explicit 3v3 options; unrelated modes stay bounded."""
import pytest
from ninja_daily.gameplay import catalog_options,resolve_gameplay,validate_callback_plan
from ninja_daily.runtime import gameplay_task_cap


def test_only_3v3_adds_180_and_300_and_keeps_the_sixty_second_default():
 assert catalog_options('3v3')['匹配等待秒数']==['60','30','120','180','300']
 assert resolve_gameplay('3v3',{})['room_wait_seconds']==60
 assert catalog_options('narrow')['匹配等待秒数']==['60','30','120']
 for task in ('treasure','bounty','weekly_summon','weekly_summon_ssplus','weekly_abyss'):
  assert catalog_options(task)['等待队伍秒数']==['60','30','120']


@pytest.mark.parametrize('wait',[180,300])
def test_user_wait_survives_resolve_and_closed_callback_validation(wait):
 plan={'task':'3v3',**resolve_gameplay('3v3',{'匹配等待秒数':str(wait)})}
 assert validate_callback_plan(plan)['room_wait_seconds']==wait
 assert gameplay_task_cap(plan)==60+wait+660


@pytest.mark.parametrize('task',['narrow','treasure','bounty','weekly_summon','weekly_summon_ssplus','weekly_abyss'])
@pytest.mark.parametrize('wait',[180,300])
def test_other_task_callback_plans_still_reject_the_longer_3v3_wait(task,wait):
 plan={'task':task,**resolve_gameplay(task,{})};plan['room_wait_seconds']=wait
 with pytest.raises(ValueError):validate_callback_plan(plan)


@pytest.mark.parametrize('wait',[True,180.0,'180',181,301,0,-1])
def test_3v3_callback_wait_requires_one_exact_allowed_integer(wait):
 plan={'task':'3v3',**resolve_gameplay('3v3',{})};plan['room_wait_seconds']=wait
 with pytest.raises(ValueError):validate_callback_plan(plan)
