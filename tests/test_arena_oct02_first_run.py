"""One proved classic run can precede the October reset's challenge panel."""
import pytest

from ninja_daily import arena_daily
from test_arena_objective_integration import route
from test_arena_panel_loading import loading
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_complete_first_run_page_returns_a_distinct_readonly_outcome(tmp_path):
    s,f,j=loading(tmp_path)
    s.scenes['loading']['arena_daily_first_run_page']=True
    assert arena_daily.wait_page(f) is False
    assert not s.calls


def test_first_battle_counts_against_the_configured_total(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[False],runs=1)
    pages=iter([False,None])
    monkeypatch.setattr(arena_daily,'wait_page',lambda flow:next(pages))
    result=f.run(p)
    assert result['state']=='checked_unverified' and s.scene=='home'
    assert f.starts==f.completed==len(j.receipts)==1
    assert ledger.snapshot()['reserved']['rice']==1
    assert len(calls)==1


def test_second_identical_notice_cannot_authorize_another_start(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[False],runs=3)
    monkeypatch.setattr(arena_daily,'wait_page',lambda flow:False)
    result=f.run(p)
    assert result['state']=='checked_unverified' and result['continuation_blocked']
    assert f.starts==f.completed==len(j.receipts)==1 and not calls
    assert ledger.snapshot()['reserved']['rice']==1


def test_first_notice_cannot_bypass_zero_rice_budget(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[False],runs=1,budget=0)
    monkeypatch.setattr(arena_daily,'wait_page',lambda flow:False)
    result=f.run(p)
    assert result['continuation_blocked'] and not j.receipts
    assert not ledger.snapshot()['actions'] and f.starts==f.completed==0
    assert not any(target=='arena_start' for _,target in s.calls)


def test_pending_reward_skips_the_first_notice_path(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[True],pending=True,budget=0)
    monkeypatch.setattr(arena_daily,'wait_page',lambda flow:pytest.fail('pending reward recovery must precede first run'))
    result=f.run(p)
    assert result['state']=='completed' and not j.receipts and not ledger.snapshot()['actions']


def test_first_notice_checks_the_existing_daily_ledger_before_preparation(monkeypatch):
    s,f,p,j,ledger,calls=route(monkeypatch,[False],runs=1)
    monkeypatch.setattr(arena_daily,'wait_page',lambda flow:False)
    def no_daily_budget(*args):raise ValueError('daily rice exhausted')
    j.available=no_daily_budget
    result=f.run(p)
    assert result['continuation_blocked'] and not j.receipts
    assert f.starts==f.completed==0 and not ledger.snapshot()['actions']
    assert not any(target in ('arena_classic','arena_start') for _,target in s.calls)


def test_actual_reset_announcement(native):
    img=frame('oct02_r119_progress3.png')
    assert in_native_context(native,img,lambda reco:reco('玩法_arena_daily_first_run_page',img).hit)


@pytest.mark.parametrize('roi',[(1038,68,110,33),(1168,68,99,33),(440,354,404,66),(302,430,705,62),(500,590,350,110)])
def test_every_recorded_identity_field_is_required(native,roi):
    img=frame('oct02_r119_progress3.png');x,y,w,h=roi
    img[y:y+h,x:x+w]=0
    assert not in_native_context(native,img,lambda reco:reco('玩法_arena_daily_first_run_page',img).hit)


@pytest.mark.parametrize('file',['oct02_r119_progress2.png','oct02_r118_battle1.png','oct02_r117_cold_progress2.png'])
def test_non_arena_pages_cannot_authorize_the_first_run(native,file):
    img=frame(file)
    assert not in_native_context(native,img,lambda reco:reco('玩法_arena_daily_first_run_page',img).hit)
