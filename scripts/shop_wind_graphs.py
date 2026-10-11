"""Recognition-only closure for the observed fixed wind-hammer packet."""
from copy import deepcopy
from arena_rank_graphs import arena_rank_graphs
def _hammer_graphs(product,sku,p):
    graph={}
    def add(n,r):graph[p+n]=dict(recognition=r,action={'type':'DoNothing'},next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    def ocr(n,roi,text,only=False):add(n,{'type':'OCR','param':{'roi':roi,'expected':[text],'threshold':.8,'only_rec':only,'model':'pve_navigation'}})
    def both(n,*parts,box=0):add(n,{'type':'And','param':{'all_of':[p+x for x in parts],'box_index':box}})
    def alias(n,node):add(n,{'type':'And','param':{'all_of':[node]}})
    def target(n,roi,*parts):
        add(n+'_target',{'type':'DirectHit','param':{'roi':roi}});both(n,*parts,n+'_target',box=len(parts))
    def template(n,roi,file):add(n,{'type':'TemplateMatch','param':{'roi':roi,'template':[file],'green_mask':True,'threshold':.8}})
    alias('page','玩法_shop_mystery_page')
    # This verified enclosing crop covers the original pause/unknown/revive
    # crops and their stop vocabulary, including the observed expiry overlay.
    dialogs=deepcopy(arena_rank_graphs()['竞技场排名奖励']['玩法_arena_rank_dialog_guard']['recognition'])
    add('navigation_dialog_guard',dialogs)
    purchase_dialogs=deepcopy(dialogs)
    expression=purchase_dialogs['param']['expected'][0]
    assert '|购买|确认购买' in expression
    purchase_dialogs['param']['expected']=[expression.replace('|购买|确认购买','')]
    add('purchase_dialog_guard',purchase_dialogs)
    for n,dialog in (('navigation_guard','navigation_dialog_guard'),('purchase_guard','purchase_dialog_guard')):
        add(n,{'type':'Or','param':{'any_of':['玩法_pve_navigation_friend_overlay',
            p+dialog,'玩法_narrow_fast_relay_selector']}})
    xs=(20,258,496,733)
    for slot in range(8):
        x=xs[slot%4];y=112 if slot<4 else 382;s=str(slot)
        ocr('title_'+s,[x,y,225,43],'^'+product+'$',only=True)
        ocr('remaining_'+s,[x+25,y+36,185,45],r'^剩余次数[:：]?\s*1/1$')
        ocr('soldout_count_'+s,[x+20,y+34,195,55],r'^剩余次数[:：]?\s*0/1$')
        ocr('pack_'+s,[x+136,y+168,42,25],r'^[xX×]3$',only=True)
        template('coin_'+s,[x+55,y+185,85,60],'神秘商店忍币.png')
        ocr('price_'+s,[x+90,y+185,125,60],r'^6000$')
        target('card_'+s,[x+25,y+85,185,150],'page','title_'+s,'remaining_'+s,'pack_'+s,'coin_'+s,'price_'+s)
        add('unique_'+s,{'type':'Custom','param':{'custom_recognition':'ShopNoSoldout','custom_recognition_param':{'slot':slot,'sku':sku}}})
        both('open_'+s,'card_'+s,'unique_'+s)
        both('soldout_'+s,'page','title_'+s,'soldout_count_'+s)
    ocr('dialog_title',[515,265,190,50],'^'+product+r'[xX×]3$')
    ocr('dialog_limit',[515,320,230,38],r'^限购数量[(（]1/1[)）]$')
    ocr('dialog_description',[520,390,315,29],r'^武器强化材料[，,]\s*\+10000经验$',only=True)
    add('fixed_packet_empty',{'type':'ColorMatch','param':{'roi':[450,445,550,45],
        'lower':[[170,180,180]],'upper':[[255,255,255]],'count':23000,'connected':False}})
    both('dialog','dialog_title','dialog_limit','dialog_description','fixed_packet_empty')
    template('dialog_coin',[540,510,58,65],'神秘商店忍币1.png')
    ocr('dialog_price',[600,508,100,65],r'^6000$')
    ocr('dialog_buy',[710,508,85,65],r'^购买$')
    target('purchase',[540,508,255,65],'dialog','dialog_coin','dialog_price','dialog_buy')
    alias('reward_title','玩法_shop_reward_title');alias('reward_confirm','玩法_shop_reward_confirm')
    ocr('reward_name',[560,410,180,75],'^'+product+'$')
    ocr('reward_quantity',[610,350,110,50],r'^[xX×]?3$',only=True)
    both('reward','reward_title','reward_name','reward_quantity','reward_confirm')
    both('reward_close','reward','reward_confirm',box=1)
    return graph

def shop_wind_graphs():
    # Two observed fixed packets, never an arbitrary title or price option.
    return {**_hammer_graphs('风锤','shop_wind_hammer','玩法_shop_wind_'),
            **_hammer_graphs('雷锤','shop_thunder_hammer','玩法_shop_thunder_')}
