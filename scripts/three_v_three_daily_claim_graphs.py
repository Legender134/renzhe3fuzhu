"""S29 participation row with an observed free claim button."""
from copy import deepcopy


def claim_nodes(s29, existing):
    prefix='玩法_3v3_daily_';graph={}
    def add(name,kind,**param):
        graph[prefix+name]=dict(recognition=dict(type=kind,param=param),action=dict(type='DoNothing'),
            next=[],on_error=[],timeout=1000,pre_delay=0,post_delay=0)
    def text(name,roi,expected):
        add(name,'OCR',roi=roi,expected=[expected],threshold=.8,only_rec=True,model='pve_navigation')
    def all_(name,*parts,box=0):
        add(name,'And',all_of=[prefix+p for p in parts],box_index=box)
    row='s29_top_participate'
    text(row+'_claim_text',[1007,211,78,35],r'^领取$')
    add(row+'_claim_gold','ColorMatch',roi=[989,216,16,24],lower=[[225,150,25]],upper=[[255,225,95]],
        count=350,connected=False)
    all_(row+'_claimable','panel',row+'_label',row+'_claim_text',row+'_claim_gold',box=2)
    # A completed fraction by itself does not authorize a claim.
    add(row+'_state','Or',any_of=[prefix+row+'_value',prefix+row+'_claimable'])
    graph[prefix+'s29_top']=deepcopy(s29[prefix+'s29_top'])
    parts=graph[prefix+'s29_top']['recognition']['param']['all_of']
    parts[parts.index(prefix+row+'_value')]=prefix+row+'_state'
    graph[prefix+'top_legacy']=deepcopy(existing[prefix+'top'])
    add('top','Or',any_of=[prefix+'top_legacy',prefix+'s29_top'])
    text('participation_reward_title',[550,85,178,58],r'^恭喜获得$')
    for side,x in [('left',450),('right',694)]:
        text('participation_reward_'+side+'_name',[x,418,138,42],r'^彩虹鱼币$')
        text('participation_reward_'+side+'_amount',[x+65,348,69,43],r'^[xX×]?35$')
    text('participation_reward_bonus',[713,201,101,33],r'^额外奖励$')
    text('participation_reward_confirm_text',[601,621,82,44],r'^确定$')
    add('participation_reward_gold','ColorMatch',roi=[548,625,23,27],
        lower=[[230,170,30]],upper=[[255,240,135]],count=580,connected=False)
    all_('participation_reward','lobby_title','participation_reward_title',
         'participation_reward_left_name','participation_reward_right_name',
         'participation_reward_left_amount','participation_reward_right_amount',
         'participation_reward_bonus','participation_reward_gold','participation_reward_confirm_text',box=8)
    all_('participation_reward_confirm','participation_reward')
    # After claiming, the game sorts this row below the remaining objectives.
    for page,ids,label_y,value_y in [('top',('boss','goldfish','damage'),212,190),
                                    ('bottom',('goldfish','damage','participate'),289,267)]:
        parts=['panel']
        for index,ident in enumerate(ids):
            oldpage='top' if ident=='participate' else 'bottom'
            old=prefix+'s29_'+oldpage+'_'+ident+'_label'
            name='s29_claimed_'+page+'_'+ident
            expected=s29[old]['recognition']['param']['expected'][0]
            text(name+'_label',[535,label_y+index*110,270,38],expected)
            if ident=='participate':
                text(name+'_claimed',[970,500,165,65],r'^已领取$')
                parts.extend((name+'_label',name+'_claimed'))
            else:
                old=prefix+'s29_'+oldpage+'_'+ident+'_value'
                text(name+'_value',[1020,value_y+index*110,125,33],s29[old]['recognition']['param']['expected'][0])
                parts.extend((name+'_label',name+'_value'))
        all_('s29_claimed_'+page,*parts)
    graph[prefix+'top']['recognition']['param']['any_of'].append(prefix+'s29_claimed_top')
    graph[prefix+'bottom']=deepcopy(s29[prefix+'bottom'])
    graph[prefix+'bottom']['recognition']['param']['any_of'].append(prefix+'s29_claimed_bottom')
    return graph
