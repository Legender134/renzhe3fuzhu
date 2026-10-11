"""The second observed stage-50 reward has its own complete exact layout."""
from types import SimpleNamespace
import pytest
from test_village_reward_recovery import SOURCE,PARTS,resource_graphs,case,recovery_frames

TWO_PARTS=['trial_title','village_reward_level','village_reward_title',
           'village_reward_two_water','village_reward_two_water_count',
           'village_reward_two_wind','village_reward_two_wind_count','village_reward_confirm']

def test_receipt_keeps_old_exact_combo_and_adds_only_complete_two_item_combo():
    graph=resource_graphs(SOURCE)['预算资源']
    assert graph['预算_village_receipt']['recognition']==dict(type='Or',param=dict(
        any_of=['预算_village_receipt_four','预算_village_random_3','预算_village_random_2','预算_village_receipt_three','预算_village_receipt_two']))
    for name,parts in [('village_receipt_three',PARTS),('village_receipt_two',TWO_PARTS)]:
        node=graph['预算_'+name]
        assert node['recognition']==dict(type='And',param=dict(all_of=['预算_'+n for n in parts],box_index=len(parts)-1))
        assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
    for item,x,amount in [('water',465,3),('wind',710,1)]:
        name='预算_village_reward_two_'+item
        assert graph[name]['recognition']==dict(type='OCR',param=dict(
            roi=[x,419,116,42],expected=['^'+{'water':'水纹石','wind':'风纹石'}[item]+'$'],threshold=.8))
        assert graph[name+'_count']['recognition']==dict(type='OCR',param=dict(
            roi=[x+74,348,50,40],expected=['^[xX×]'+str(amount)+'$'],threshold=.8,only_rec=True,model='pve_navigation'))

def graph_case(frames):
    """Evaluate real composite edges with synthetic OCR leaf observations."""
    s,flow,ledger,journal=case(frames);original=flow.recognize
    graph=resource_graphs(SOURCE)['预算资源']
    def recognize(name,image):
        if name not in ('预算_village_receipt','预算_village_receipt_three','预算_village_receipt_two'):
            return original(name,image)
        node=graph[name]['recognition'];param=node['param']
        if node['type']=='Or':
            for child in param['any_of']:
                result=recognize(child,image)
                if result.hit:return result
            return SimpleNamespace(hit=False,box=None)
        hits=[part.removeprefix('预算_') in image for part in param['all_of']]
        # Reuse the original confirmation dispatch identity only after all leaves.
        return original('预算_village_receipt',{'village_receipt'} if all(hits) else set())
    flow.recognize=recognize
    return s,flow,ledger,journal

def two_recovery_frames():return [set(TWO_PARTS)]*4+recovery_frames()[4:]

def test_observed_two_item_recovery_confirms_once_returns_home_and_creates_no_new_receipt():
    s,flow,ledger,journal=graph_case(two_recovery_frames())
    result=flow.run('village',recovery_only=True)
    assert result['state']=='checked_unverified'
    assert s.calls==['village_receipt','village_back','hall_back']
    assert not ledger.snapshot()['actions'] and not journal.receipts
    assert journal.diagnostics==[set(TWO_PARTS)]

@pytest.mark.parametrize('lost',TWO_PARTS)
def test_missing_either_source_item_amount_or_confirm_never_authorizes_recovery(lost):
    s,flow,ledger,journal=graph_case([set(TWO_PARTS)-{lost}])
    result=flow.run('village',recovery_only=True)
    assert result['state']=='skipped' and not s.calls and not ledger.snapshot()['actions'] and not journal.receipts

@pytest.mark.parametrize('index',[1,2,3])
def test_complete_two_item_layout_must_survive_each_stable_and_action_frame(index):
    frames=two_recovery_frames();frames[index]={'village_reward_title','village_reward_confirm'}
    s,flow,ledger,journal=graph_case(frames)
    with pytest.raises(RuntimeError):flow.run('village',recovery_only=True)
    assert not s.calls and not ledger.snapshot()['actions'] and not journal.receipts

def test_acknowledged_current_sweep_saves_two_item_reward_from_second_stable_frame_once():
    frames=[{'village_sweep'}]*2+[set(TWO_PARTS)]*3+[
        {'village_back'},{'village_back'},{'hall_back'},{'hall_back'},{'home'}]
    s,flow,ledger,journal=graph_case(frames)
    result=flow.run('village')
    assert result['state']=='completed' and ledger.snapshot()['reserved']['rice']==5
    assert s.calls==['village_sweep','village_receipt','village_back','hall_back']
    assert len(journal.receipts)==1 and journal.receipts[0]['image']==set(TWO_PARTS)
