"""Only the observed four-item layout extends the stage-50 reward predicate."""
from types import SimpleNamespace
import pytest
from test_village_reward_recovery import SOURCE,resource_graphs,case,recovery_frames

FOUR_PARTS=[part for slot in range(4) for part in ('village_four_name_'+str(slot),'village_four_count_'+str(slot))]+['trial_title','village_reward_level','village_reward_title','village_reward_confirm']

def test_four_reward_preserves_complete_source_names_amounts_confirm_and_model_thresholds():
 graph=resource_graphs(SOURCE)['预算资源']
 assert graph['预算_village_receipt_four']['recognition']==dict(type='And',param=dict(all_of=['预算_'+n for n in FOUR_PARTS],box_index=11))
 assert graph['预算_village_four_outer_present']['recognition']==dict(type='Or',param=dict(any_of=['预算_village_four_name_0','预算_village_four_name_3']))
 for slot,(x,label) in enumerate(zip((220,465,710,955),('水纹石','风纹石','火纹石','雷纹石'))):
  for kind,roi,text,model in [('name',[x,419,116,42],'^'+label+'$','pve_navigation'),('count',[x+74,348,50,40],'^[xX×]1$','' if slot==1 else 'pve_navigation')]:
   node=graph['预算_village_four_'+kind+'_'+str(slot)]
   assert node['recognition']==dict(type='OCR',param=dict(roi=roi,expected=[text],threshold=.8,only_rec=True,model=model))
   assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]

def four_case(frames):
 s,flow,ledger,journal=case(frames);original=flow.recognize;graph=resource_graphs(SOURCE)['预算资源']
 def recognize(name,image):
  compounds={'预算_village_receipt','预算_village_receipt_four','预算_village_four_outer_present'}
  if name not in compounds:return original(name,image)
  node=graph[name]['recognition'];p=node['param']
  if node['type']=='Or':
   for child in p['any_of']:
    result=recognize(child,image)
    if result.hit:return result
   return SimpleNamespace(hit=False,box=None)
  return original('预算_village_receipt',{'village_receipt'} if all(recognize(n,image).hit for n in p['all_of']) else set())
 flow.recognize=recognize;return s,flow,ledger,journal

def test_existing_four_reward_confirms_once_without_new_budget_or_receipt():
 s,flow,ledger,journal=four_case([set(FOUR_PARTS)]*4+recovery_frames()[4:])
 result=flow.run('village',recovery_only=True)
 assert result['state']=='checked_unverified' and s.calls==['village_receipt','village_back','hall_back']
 assert not ledger.snapshot()['actions'] and not journal.receipts
 assert journal.diagnostics==[set(FOUR_PARTS)]

@pytest.mark.parametrize('lost',FOUR_PARTS)
def test_missing_four_reward_field_has_zero_input_budget_and_receipts(lost):
 s,flow,ledger,journal=four_case([set(FOUR_PARTS)-{lost}])
 result=flow.run('village',recovery_only=True)
 assert result['state']=='skipped' and not s.calls and not ledger.snapshot()['actions'] and not journal.receipts

@pytest.mark.parametrize('index',[1,2,3])
def test_four_reward_must_survive_two_stable_and_action_capture(index):
 frames=[set(FOUR_PARTS)]*4+recovery_frames()[4:];frames[index]={'village_reward_title','village_reward_confirm'}
 s,flow,ledger,journal=four_case(frames)
 with pytest.raises(RuntimeError):flow.run('village',recovery_only=True)
 assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts

@pytest.mark.parametrize('detail',[None,SimpleNamespace(hit=None),SimpleNamespace(hit=1)])
def test_unavailable_layout_observation_blocks_without_any_input(detail):
 s,flow,ledger,journal=four_case([set(FOUR_PARTS)])
 original=flow.recognize
 flow.recognize=lambda name,im:detail if name=='预算_village_four_outer_present' else original(name,im)
 with pytest.raises(RuntimeError,match='布局识别未能执行'):flow.run('village',recovery_only=True)
 assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts
