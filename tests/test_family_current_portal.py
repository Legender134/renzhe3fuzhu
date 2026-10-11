"""Closed preparation weeks keep a clickable, unlabeled family portal."""
from pathlib import Path
import shutil
import pytest
from test_gameplay_visuals import native as base_native, frame, in_native_context

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope='module')
def native(base_native,tmp_path_factory):
    from ninja_daily.runtime import bounded
    overlay=tmp_path_factory.mktemp('family-portal')
    (overlay/'image').mkdir()
    shutil.copyfile(ROOT/'vendor/mr3a/resource/image/local-family-portal-pillar.png',
                    overlay/'image/local-family-portal-pillar.png')
    bounded(base_native.resource.post_bundle(overlay),30)
    with pytest.MonkeyPatch.context() as patch:
        patch.syspath_prepend(str(ROOT/'scripts'))
        from pve_graphs import pve_graphs
        graph=pve_graphs(ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['公共周常']
    assert base_native.resource.override_pipeline(graph)
    return base_native


@pytest.mark.parametrize('file',['sep26_family_portal_stable2.png','sep26_weekly_r45_last.png',
                                 'sep26_weekly_r45_last-5.png','family_revisit_right_stable.png'])
def test_recorded_portal_with_and_without_ready_label(native,file):
    from ninja_daily.pve_modes import PveFlow
    im=frame(file);calls=[]
    class Session:
        def ready(self,*args):pass
        def capture(self):return im
        def click(self,*args):calls.append(args);return True
    in_native_context(native,im,lambda reco:PveFlow(Session(),reco,pause=lambda:None).act('family_portal'))
    assert len(calls)==1


@pytest.mark.parametrize('roi',[[950,480,65,140],[1130,677,150,43],[1000,677,165,43],[0,0,155,130]])
def test_unlabeled_portal_requires_pillar_and_courtyard(native,roi):
    im=frame('sep26_family_portal_stable2.png');x,y,w,h=roi;im[y:y+h,x:x+w]=0
    assert not in_native_context(native,im,lambda r:r('玩法_family_portal',im).hit)


@pytest.mark.parametrize('file',['sep26_family_inspect_ready.png','sep26_family_portal_clicked2.png',
                                 'sep26_weekly_inspect_home.png','shop_d_dialog.png'])
def test_other_pages_cannot_authorize_portal(native,file):
    im=frame(file)
    assert not in_native_context(native,im,lambda r:r('玩法_family_portal',im).hit)


def test_recorded_closed_prepare_preserves_independent_open_abyss(native):
    im=frame('sep26_family_portal_clicked2.png')
    def check(r):
        assert r('玩法_prepare_closed',im).hit
        assert not r('玩法_prepare_entry',im).hit
        assert r('玩法_abyss_open',im).hit
        masked=im.copy();masked[566:601,310:520]=0
        assert not r('玩法_prepare_closed',masked).hit
    in_native_context(native,im,check)


def test_closed_prepare_returns_home_without_claiming_completion():
    from test_pve_modes import family
    s,f,p,j=family();s.scenes['main'].add('prepare_closed')
    s.scenes['main'].remove('prepare_entry')
    result=f.run(p)
    assert result['state']=='skipped' and s.scene=='home'
    assert not j.receipts
    assert not any(n in ('prepare_entry','prepare_challenge') for _,n in s.calls)


def test_recorded_abyss_details_override_main_open_label(native):
    im=frame('sep26_abyss_manual_entry.png')
    def check(r):
        assert r('玩法_abyss_ended',im).hit
        masked=im.copy();masked[480:532,750:1055]=0
        assert not r('玩法_abyss_ended',masked).hit
        assert not r('玩法_abyss_ended',frame('sep26_family_portal_clicked2.png')).hit
    in_native_context(native,im,check)


def test_closed_abyss_details_return_without_join():
    from test_pve_modes import family
    s,f,p,j=family('weekly_abyss',1)
    s.scenes['main'].remove('abyss_closed');s.scenes['main'].add('abyss_open')
    s.scenes['ended']={'abyss_lobby','abyss_ended','back'}
    s.transitions[('main','abyss_entry')]='ended';s.transitions[('ended','back')]='main'
    result=f.run(p)
    assert result['state']=='skipped' and s.scene=='home' and not j.receipts
    assert not any('join' in n or 'prepare' in n for _,n in s.calls)
