"""Arena-only menu mapping and the recorded right-hand classic button."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from gameplay_graphs import gameplay_graphs
from pve_graphs import pve_graphs
from ninja_daily.visual_flow import FlowStopped
from test_duel_modes import make

SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
MAP={'friend_overlay':'pve_navigation_friend_overlay',
     'pause_dialog':'pve_navigation_pause_dialog',
     'unknown_dialog':'pve_navigation_unknown_dialog',
     'navigation_revive':'pve_navigation_pve_revive'}

def test_right_classic_requires_green_and_both_exact_words_preserving_old_branches():
 g=gameplay_graphs(SOURCE)['扩展玩法']
 def p(n):return g['玩法_'+n]['recognition']['param']
 assert p('arena_classic')['any_of']==['玩法_classic_right','玩法_classic_large','玩法_classic_small']
 assert p('classic_right')==dict(all_of=['玩法_classic_right_green','玩法_classic_right_text','玩法_classic_right_mode'],box_index=1)
 for n,roi,text in [('classic_right_text',[990,584,148,85],'^经典$'),('classic_right_mode',[1130,613,65,50],'^模式$')]:
  assert p(n)==dict(roi=roi,expected=[text],threshold=.8,only_rec=True)
 assert p('classic_mode_text')['roi']==[710,615,100,50]
 assert p('classic_small')['roi']==[555,530,270,70]
 assert p('arena_classic_selected')['all_of']==['玩法_arena','玩法_classic_large']

def test_four_menu_clones_change_only_model():
 g=gameplay_graphs(SOURCE)['扩展玩法'];p=pve_graphs(SOURCE)['公共周常']
 for original,mapped in MAP.items():
  old=deepcopy(g['玩法_'+original]['recognition']);new=deepcopy(p['玩法_'+mapped]['recognition'])
  assert new['param'].pop('model')=='pve_navigation'
  old['param'].setdefault('only_rec',False);new['param'].setdefault('only_rec',False)
  assert new==old

def test_arena_menu_mapping_is_closed_and_restored_with_empty_frame_cache():
 s,f,*_=make();seen=[];original=f.recognize
 def reco(n,image):seen.append(n);return SimpleNamespace(hit=False,box=None)
 f.recognize=reco
 def operation():
  f.capture()
  for n in (*MAP,'revive','hud'):f.hit(n)
 f._arena_menu_call(operation)
 # The known weekly information badge is checked once before invitation
 # recovery. A miss must not run its title/button proofs or alter menu clones.
 assert seen[0]=='玩法_arena_previous_badge'
 assert seen[1]=='玩法_arena_trophy_title'
 assert seen[2]=='玩法_arena_downgrade_title'
 assert seen[3]=='玩法_arena_previous_coins_title'
 assert seen[4:]==['玩法_'+n for n in (*MAP.values(),'revive','hud')]
 assert f.recognize is reco and f.cache=={} and f.details=={}

@pytest.mark.parametrize('name',MAP)
@pytest.mark.parametrize('result',[None,SimpleNamespace(hit=None,box=None),SimpleNamespace(hit=True,box=None),SimpleNamespace(hit=True,box=[1279,0,5,5])])
def test_menu_hazard_or_malformed_detail_stops_and_restores(name,result):
 s,f,*_=make();original=lambda n,image:result;f.recognize=original
 with pytest.raises(FlowStopped):f._arena_menu_call(lambda:(f.capture(),f.hit(name)))
 assert f.recognize is original and not f.cache and not f.details and not s.calls

@pytest.mark.parametrize('task',['arena','narrow'])
def test_arena_and_narrow_enter_use_menu_scope(task):
 s,f,*_=make(task);calls=[];original=f.recognize
 def reco(n,image):calls.append(n);return original(n,image)
 f.recognize=reco;f.enter(task)
 expected='pve_navigation_friend_overlay'
 assert '玩法_'+expected in calls
 assert f.recognize is reco

def test_arena_prepare_scope_ends_before_combat_and_reservation_is_once():
 s,f,*_=make();s.scene='arena';calls=[];original=f.recognize
 def reco(n,image):calls.append(n);return original(n,image)
 f.recognize=reco;f.arena_prepare()
 assert '玩法_arena_menu_dialog_guard' in calls
 assert f.recognize is reco and f.starts==1
 assert sum(target=='arena_start' for _,target in s.calls)==1
