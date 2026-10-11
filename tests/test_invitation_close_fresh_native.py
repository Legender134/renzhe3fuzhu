"""Current failed close frame must retain the complete settings identity."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import native,frame,in_native_context
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped

ROOT=Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('mask',[None,'玩法_dnd_title','玩法_dnd_music'])
def test_current_close_reproves_full_settings_before_one_input(native,mask):
    file='oct04_invitation_close_stale.png'
    assert (ROOT/'.local/expanded-gameplay-20260907'/file).is_file()
    image=frame(file).copy();calls=[]
    if mask:
        x,y,w,h=native.resource.get_node_data(mask)['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:image,
                      click=lambda *p:(calls.append(p) or True),deadline=None)
    def check(reco):
        f=GameplayFlow(s,reco,pause=lambda:None);ui=InvitationUI(f);ui.opened=True
        # Destination navigation has separate recorded HOME coverage. Here
        # expose exactly the fresh close dispatch using the current pixels.
        f.wait=lambda *a,**kw:None
        if mask:
            with pytest.raises(FlowStopped):ui.close()
        else:ui.close();assert ui.opened is False
    in_native_context(native,image,check)
    assert calls==([] if mask else [(1167,79)])
