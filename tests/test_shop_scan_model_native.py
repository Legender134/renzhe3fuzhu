"""Recorded eight-card proof and fresh actions; every host gesture is fake."""
import json,re,time
from types import SimpleNamespace
import pytest
from test_shop_discount_native import native,base_native,graph
from test_shop_flow import image,ROOT,Session,JournalSink,SHOP_OPTIONS
from test_gameplay_visuals import in_native_context

ACTUAL=(
    ('goal_shop_discount_apk_failure.png','goal_shop_discount_dialog.png','2700',
     ('水纹石','雷纹石','随机D级宝物','D级悬赏奖册','经验点','火锤','火锤','银钥匙')),
    ('shop_mystery.png','shop_d_dialog.png','3000',
     ('火纹石','雷纹石','随机C级宝物','D级悬赏奖册','复活人偶','水锤','火锤','神乐·琳碎片')),
)


def isolated_callback(reco,picture):
    # A bad OCR record stops its own real wrapper/session. Each negative gets
    # a new one, so a prior failure cannot make later masks trivially negative.
    from ninja_daily.callbacks import register_callbacks
    class Resource:
        def __init__(self):self.recognitions={}
        def register_custom_action(self,name,value):return True
        def register_custom_recognition(self,name,value):self.recognitions[name]=value;return True
    resource=Resource();session=Session([picture]);calls=[]
    retained=register_callbacks(resource,session,ROOT/'vendor/mr3a')
    def scan(name,actual):
        assert name=='玩法_shop_availability_scan' and actual is picture
        calls.append(name);return reco(name,actual)
    result=resource.recognitions['ShopNoSoldout'].analyze(SimpleNamespace(run_recognition=scan),
        SimpleNamespace(image=picture,custom_recognition_param='{"slot":3}'))
    assert calls==['玩法_shop_availability_scan'] and not session.calls and retained
    return result


@pytest.mark.parametrize('file,dialog,price,titles',ACTUAL)
def test_actual_fast_scan_keeps_all_eight_complete_titles_and_counts(native,file,dialog,price,titles):
    picture=image(file)
    def check(reco):
        detail=reco('玩法_shop_availability_scan',picture)
        assert detail.hit is True
        rows=detail.all_results
        for slot,title in enumerate(titles):
            x=(20,258,496,733)[slot%4];y=112 if slot<4 else 382
            for roi,expected in (((x,y,225,43),title),
                                 ((x+20,y+34,195,55),'剩余次数：'+('3/3' if slot<2 else '1/1'))):
                rx,ry,rw,rh=roi
                found=[r for r in rows if rx<=r.box[0] and ry<=r.box[1]
                       and r.box[0]+r.box[2]<=rx+rw and r.box[1]+r.box[3]<=ry+rh
                       and r.text!='9折']
                assert len(found)==1 and re.sub(r'\s+','',found[0].text)==expected,(slot,expected,found)
                assert .8<=found[0].score<=1
        assert isolated_callback(reco,picture) is not None
        print('full-grid',json.dumps(dict(file=file,rows=len(rows),raw=detail.raw_detail),ensure_ascii=False),flush=True)
    in_native_context(native,picture,check)


def test_each_of_sixteen_fields_and_duplicate_d_book_is_independently_required(native,graph):
    original=image(ACTUAL[0][0]);tested=[]
    def check(reco):
        assert isolated_callback(reco,original) is not None
        for slot in range(8):
            for field in ('title','soldout_count'):
                name=f'玩法_shop_{field}_{slot}'
                x,y,w,h=graph[name]['recognition']['param']['roi']
                changed=original.copy();changed[y:y+h,x:x+w]=0
                assert isolated_callback(reco,changed) is None,name
                tested.append(name)
        changed=original.copy();changed[112:155,496:721]=original[112:155,733:958]
        assert isolated_callback(reco,changed) is None
        assert isolated_callback(reco,original) is not None
        print('independent-grid-masks',tested,'duplicate rejected; final clean wrapper positive',flush=True)
    in_native_context(native,original,check)


@pytest.mark.parametrize('file,dialog,price,titles',ACTUAL)
def test_complete_actual_open_and_purchase_keep_original_fresh_gate(native,file,dialog,price,titles):
    from ninja_daily.shop import ShopFlow
    from ninja_daily.callbacks import GuardedContext
    from ninja_daily.budget import BudgetLedger,resolve_resource_plan
    pictures=[image(file),image(dialog)];events=[];ages=[]
    def check(reco):
        class Host(Session):
            def click(self,x,y):
                ages.append(flow.flow.now()-flow.flow.captured_at)
                assert ledger.snapshot()['reserved']['coins']==(0 if self.index==0 else 3000)
                return super().click(x,y)
        session=Host(pictures)
        ledger=BudgetLedger({'coins':3000},plan=resolve_resource_plan(SHOP_OPTIONS),
            reserve_callback=lambda task,resource,amount:events.append(('reserve',amount)))
        ctx=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        flow=ShopFlow(session,ctx.run_recognition,ledger=ledger,journal=JournalSink(events),pause=lambda:None)
        assert flow.flow.act('shop_open_3',text_guard=('shop_price_3',price))
        assert flow.flow.act('shop_purchase',text_guard=('shop_dialog_price',price),
                             reserve=lambda:ledger.reserve('shop','coins',3000))
        assert [c[1] for c in session.calls]==[0,1] and events==[('reserve',3000)]
        assert all(age<=1.7 for age in ages) and not flow.flow.evidence
        print('actual-card-dialog-fresh',json.dumps(dict(file=file,ages=ages,price=price,
            fake_acks=2,reserved=3000),ensure_ascii=False),flush=True)
    in_native_context(native,pictures[0],check)
