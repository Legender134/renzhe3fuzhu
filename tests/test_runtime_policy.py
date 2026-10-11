import copy
import pytest
from ninja_daily.policy import prepare_task, validate_request, guard_overrides
from ninja_daily.catalog import load_catalog
from ninja_daily.viewport import Viewport
from ninja_daily.evidence import classify
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1] / "vendor/mr3a"

def test_catalog_preserves_all_thirteen_daily_tasks():
    items = load_catalog(ROOT)
    assert len([x for x in items if x["daily"] and x["imported"]]) == 13
    assert {x['id'] for x in items if x['daily'] and not x['imported']} == {'family_blessing'}
    assert {"mail", "rank", "battle_pass"} <= {x["id"] for x in items}

def test_options_are_isolated_and_unknown_rejected():
    a = prepare_task(ROOT, "summon", {}, {})
    a["overrides"]["使用钥匙召唤"]["enabled"] = True
    b = prepare_task(ROOT, "summon", {}, {})
    assert b["overrides"]["使用钥匙召唤"]["enabled"] is False
    with pytest.raises(ValueError): prepare_task(ROOT, "summon", {"made_up":True}, {})

def test_guards_win_over_nested_callback_overrides():
    result = guard_overrides({"使用钥匙召唤":{"enabled":True},"给特定好友送饭团":{"enabled":True}})
    assert result["使用钥匙召唤"]["enabled"] is False
    assert result["给特定好友送饭团"]["enabled"] is False
    assert result["花费忍币召唤"]["enabled"] is False

def test_zero_budget_skips_consuming_task():
    assert prepare_task(ROOT, "patrol", {}, {"rice":0})["state"] == "skipped"

def test_ordinary_budget_never_substitutes_for_special_patrol_rations():
    item=prepare_task(ROOT,'patrol',{},dict(rice=100,buns=100,coins=100))
    assert item['state']=='skipped' and '特制兵粮丸' in item['reason']
    assert prepare_task(ROOT,'village',{},dict(rice=5))['state']=='ready'
    assert prepare_task(ROOT,'shop',{},dict(coins=100))['state']=='skipped'


def test_request_rejects_unknown_fields_and_noninteger_budget():
    for r in [{"tasks":["rice"],"shell":"x"},{"tasks":["rice"],"budgets":{"rice":True}}]:
        with pytest.raises(ValueError): validate_request(r)

def test_viewport_maps_without_stretch_and_refuses_ambiguous_long_display():
    v = Viewport.resolve(2400,1080,[240,0,1920,1080])
    assert v.point(640,360) == (1200,540)
    assert v.point(0,0) == (240,0)
    with pytest.raises(ValueError): Viewport.resolve(2400,1080)
    with pytest.raises(ValueError): Viewport.resolve(1080,2400)
    with pytest.raises(ValueError): v.point(1280,720)
    with pytest.raises(ValueError): Viewport.resolve(2400,1080,[0,0,2400,1080])

def test_error_and_stop_override_success_and_reward_evidence():
    good = [{"name":"点击一键领取邮件","success":True},{"name":"一键领取点击确定","success":True}]
    assert classify("mail",good,True,False)["state"] == "completed"
    assert classify("mail",good+[{"name":"领取邮件任务出错","success":True}],True,False)["state"] == "failed"
    assert classify("mail",good,True,True)["state"] == "stopped"
    assert classify("mail",good,False,False)["state"] == "failed"
    assert classify("mail",[{"name":"一键领取点击确定","success":False}],True,False)["state"] == "failed"

def test_home_alone_and_upstream_success_are_unverified():
    assert classify("mail",[{"name":"领取邮件回到了主页面","success":True}],True,False)["state"] == "checked_unverified"

def test_confirmation_without_prior_claim_is_not_reward_evidence():
    assert classify('rice',[{'name':'确定','success':True}],True,False)['state']=='checked_unverified'
    reverse=[{'name':'一键领取点击确定','success':True},{'name':'点击一键领取邮件','success':True}]
    assert classify('mail',reverse,True,False)['state']=='checked_unverified'

def test_house_is_explicitly_claim_only_and_never_continues_training():
    item=prepare_task(ROOT,'house',{}, {})
    assert '仅领取已完成奖励' in item['name']
    assert item['overrides']['确定继续修炼']['enabled'] is False
    assert item['overrides']['确定碎片']['next']==['小屋取消继续修炼','小屋返回']
