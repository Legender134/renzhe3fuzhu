"""Mandatory recorded five-character title; source columns stay independent."""
from pathlib import Path
import cv2,numpy as np,pytest
from test_summon_room_current import native,base_native
from test_gameplay_visuals import in_native_context,REPO

def actual():
    p=REPO/'.local/expanded-gameplay-20260907/oct04_r181_prepare_spring_festival.png'
    assert p.exists(),'mandatory actual preparation title fixture missing'
    im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)
    assert im.shape==(720,1280,3)
    return im

def test_current_three_titles_are_unique_in_their_original_columns(native):
    im=actual()
    def check(r):
        for slot,expected in enumerate(('收集礼带','守护春日','收集金币')):
            found=[name for name in ('拯救神木','逃离森林','消灭蝙蝠','收集金币','消灭河豚','收集礼带','切西瓜','守护春日')
                   if r('玩法_prepare_slot_'+str(slot)+'_'+name,im).hit]
            assert found==[expected],(slot,found)
    in_native_context(native,im,check)

# The first four characters identify both supported complete spellings.
# Hiding 祭 alone may leave the valid legacy title and is not a negative.
@pytest.mark.parametrize('roi',[[609,575,29,35],[638,575,28,35],[666,575,29,35],[695,575,29,35]])
def test_current_title_needs_each_identity_character(native,roi):
    im=actual();x,y,w,h=roi;im[y:y+h,x:x+w]=0
    assert not in_native_context(native,im,lambda r:r('玩法_prepare_slot_1_守护春日',im).hit)

@pytest.mark.parametrize('target',[(20,200),(236,536),(976,536)])
def test_title_outside_original_column_cannot_prove_middle_level(native,target):
    im=actual();text=im[575:610,609:755].copy();im[536:636,604:796]=0
    x,y=target;im[y:y+text.shape[0],x:x+text.shape[1]]=text
    assert not in_native_context(native,im,lambda r:r('玩法_prepare_slot_1_守护春日',im).hit)
