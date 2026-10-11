"""The actual 2700 coin card/dialog, never an actual purchase in these tests."""
import json
from types import SimpleNamespace
import pytest
from test_shop_flow import image,ROOT
from test_narrow_result_visuals import SOURCE
from test_gameplay_visuals import in_native_context,native as base_native
from shop_graphs import shop_graphs


@pytest.fixture(scope='module')
def graph():return shop_graphs(SOURCE)['预算商店']


@pytest.fixture(scope='module')
def native(base_native,tmp_path_factory,graph):
    from ninja_daily.runtime import bounded
    bundle=tmp_path_factory.mktemp('shop-discount-source');(bundle/'pipeline').mkdir()
    (bundle/'pipeline/current.json').write_text(json.dumps(graph,ensure_ascii=False),'utf8')
    assert base_native.resource.use_cpu()
    bounded(base_native.resource.post_bundle(bundle),15)
    assert base_native.resource.get_node_data('玩法_shop_dialog_price')['recognition']['param']['expected']==['^(?:3000|2700)$']
    return base_native


def test_actual_discount_card_dialog_and_exact_price_fields(native):
    listing=image('goal_capped_shop_one_failed.png')
    dialog=image('goal_shop_discount_dialog.png')
    def check(reco):
        scan=reco('玩法_shop_availability_scan',listing)
        print('discount-grid-ocr',scan.raw_detail,flush=True)
        rows=[]
        for pic,names in [(listing,('shop_title_3','shop_remaining_3','shop_pack_3','shop_coin_3','shop_price_3','shop_card_3','shop_open_3')),
                          (dialog,('shop_d_dialog','shop_dialog_coin','shop_dialog_price','shop_dialog_buy_text','shop_purchase'))]:
            for name in names:
                r=reco('玩法_'+name,pic)
                rows.append((name,r.hit,r.raw_detail))
        print('discount-actual',rows,flush=True)
        assert all(r[1] for r in rows)
        for pic,name in ((listing,'shop_price_3'),(dialog,'shop_dialog_price')):
            r=reco('玩法_'+name,pic)
            assert [v.text for v in r.filtered_results]==['2700']
    in_native_context(native,listing,check)


@pytest.mark.parametrize('file,target,fields',[
    ('goal_capped_shop_one_failed.png','shop_card_3',('shop_title_3','shop_remaining_3','shop_pack_3','shop_coin_3','shop_price_3')),
    ('goal_shop_discount_dialog.png','shop_purchase',('shop_dialog_title','shop_dialog_subtitle','shop_dialog_treasure','shop_dialog_blood','shop_dialog_single_pack','shop_dialog_coin','shop_dialog_price','shop_dialog_buy_text')),
])
def test_actual_discount_missing_components_never_authorize_purchase(native,graph,file,target,fields):
    original=image(file)
    def check(reco):
        assert reco('玩法_'+target,original).hit
        for field in fields:
            x,y,w,h=graph['玩法_'+field]['recognition']['param']['roi']
            changed=original.copy();changed[y:y+h,x:x+w]=0
            assert not reco('玩法_'+target,changed).hit,field
    in_native_context(native,original,check)


def test_recorded_discount_full_fresh_chain_reserves_ceiling_before_fake_purchase(native):
    from ninja_daily.shop import ShopFlow
    from ninja_daily.budget import BudgetLedger,resolve_resource_plan
    from test_shop_flow import SHOP_OPTIONS,Session,JournalSink
    pictures=[image(file) for file in ('before_shop.png','shop_stable.png',
        'goal_capped_shop_one_failed.png','goal_shop_discount_dialog.png',
        'expanded_shop_fix5_after.png','expanded_shop_reward_close_observed.png',
        'expanded_arena_home_observed.png')]
    def check(reco):
        events=[]
        class Host(Session):
            def click(self,x,y):
                if self.index==3:assert events==[('reserve',3000)]
                return super().click(x,y)
        s=Host(pictures)
        ledger=BudgetLedger({'coins':3000},plan=resolve_resource_plan(SHOP_OPTIONS),
            reserve_callback=lambda task,resource,amount:events.append(('reserve',amount)))
        flow=ShopFlow(s,reco,ledger=ledger,journal=JournalSink(events),pause=lambda:None)
        result=flow.run()
        assert result['state']=='completed',result['reason']
        assert [c[1] for c in s.calls]==[0,1,2,3,4,5]
        assert ledger.snapshot()['reserved']['coins']==3000
        assert next(e for e in result['evidence'] if e['kind']=='authorization_reservation')['displayed_price']==2700
    in_native_context(native,pictures[0],check)


@pytest.mark.parametrize('change',[None,'duplicate','wrong_slot','cross_region','low_score','other_discount'])
def test_only_one_high_confidence_badge_inside_selected_corner_can_be_separate_from_title(native,change):
    from maa.define import OCRResult
    from ninja_daily.callbacks import register_callbacks
    class Resource:
        def __init__(self):self.recognitions={}
        def register_custom_action(self,n,v):return True
        def register_custom_recognition(self,n,v):self.recognitions[n]=v;return True
    from test_shop_flow import Session,frames
    rows=[]
    for slot in range(8):
        x=(20,258,496,733)[slot%4];y=112 if slot<4 else 382
        rows.extend([OCRResult(box=[x+50,y+4,130,25],score=.95,text='D级悬赏奖册' if slot==3 else '火纹石'),
                     OCRResult(box=[x+40,y+42,140,25],score=.95,text='剩余次数：1/1')])
    badge=OCRResult(box=[729,111,53,43],score=.96,text='9折')
    if change=='wrong_slot':badge.box=[15,111,53,43]
    if change=='cross_region':badge.box=[728,111,90,43]
    if change=='low_score':badge.score=.79
    if change=='other_discount':badge.text='8折'
    rows.append(badge)
    if change=='duplicate':rows.append(badge)
    resource=Resource();s=Session(frames());retained=register_callbacks(resource,s,ROOT/'vendor/mr3a')
    result=resource.recognitions['ShopNoSoldout'].analyze(SimpleNamespace(
        run_recognition=lambda *a:SimpleNamespace(hit=True,all_results=rows)),SimpleNamespace(
        image=object(),custom_recognition_param='{"slot":3}'))
    assert (result is not None)==(change is None)
    assert not s.calls and retained
