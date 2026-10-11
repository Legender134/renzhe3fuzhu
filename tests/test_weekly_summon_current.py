"""The observed public S card keeps complete page, filter and count proofs."""
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys

import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from pve_graphs import pve_graphs

SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
TEMPLATE='local-summon-filter-s-tight.png'


@pytest.fixture(scope='module')
def graph():return pve_graphs(SOURCE)['公共周常']


@pytest.mark.parametrize('name,expected',[
    ('summon_grade_S',dict(type='OCR',param=dict(roi=[90,188,85,60],expected=['^S$'],threshold=.8,only_rec=False))),
    ('summon_cooldown',dict(type='OCR',param=dict(roi=[1130,150,65,40],expected=[r'^(?:0[0-5]秒|[1-5]s)$'],threshold=.8,only_rec=False))),
    ('summon_join_available',dict(type='OCR',param=dict(roi=[170,190,130,66],expected=[r'^(?:悬赏|【悬赏】)$'],threshold=.8,only_rec=False))),
    ('filter_label_S',dict(type='TemplateMatch',param=dict(roi=[897,151,52,42],template=[TEMPLATE],green_mask=False,threshold=.9))),
])
def test_recorded_s_card_changes_only_the_four_exact_recognition_contracts(graph,name,expected):
    node=graph['玩法_'+name]
    assert node['recognition']==expected
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


@pytest.mark.parametrize('name,accepted,rejected',[
    ('summon_join_available',('悬赏','【悬赏】'),('【悬赏','悬赏】','[悬赏]','（悬赏）','悬赏活动','【悬赏活动】')),
    ('summon_cooldown',('00秒','01秒','05秒','1s','5s'),('500秒','502秒','505秒','06秒','0','00','刷新','00秒后')),
    ('summon_grade_S',('S',),('s','SS','SS+','S+','S1')),
])
def test_labels_keep_exact_grade_timer_and_paired_decoration_grammar(graph,name,accepted,rejected):
    pattern=graph['玩法_'+name]['recognition']['param']['expected'][0]
    assert all(re.fullmatch(pattern,text) for text in accepted)
    assert all(re.fullmatch(pattern,text) is None for text in rejected)


def test_s_template_is_exact_static_letter_crop_with_local_provenance():
    path=ROOT/'vendor/mr3a/resource/image'/TEMPLATE
    assert path.is_file(),'missing observed S letter template'
    raw=path.read_bytes()
    assert raw[:8]==b'\x89PNG\r\n\x1a\n' and struct.unpack('>II',raw[16:24])==(22,28)
    assert sha256(raw).hexdigest()=='8b7c585898468e9a12e811a74e3cbe8916025bb7c670902ad632d7742ad003e6'
    origin=json.loads((ROOT/'vendor/mr3a/local-ui-origin.json').read_text('utf8'))[TEMPLATE]
    assert origin['sha256']==sha256(raw).hexdigest()
    assert origin['private_frame']=='goal_weekly_summon_night_failure.png'
    assert origin['normalized_roi']==[901,158,22,28]
    assert origin['normalization']=='1280x720 exact pixel crop; no resizing'


@pytest.mark.parametrize('grade,x,selected_threshold,off_threshold',[('S',870,170,165),('SS+',970,170,165)])
def test_original_filter_state_colors_and_target_boxes_remain_required(graph,grade,x,selected_threshold,off_threshold):
    prefix='玩法_'
    for state,leaf in (('on','dark'),('off','light')):
        assert graph[prefix+'filter_'+grade+'_'+state]['recognition']==dict(type='And',param=dict(
            all_of=[prefix+n for n in ('summon_lobby','filter_label_'+grade,'filter_'+leaf+'_'+grade)],box_index=0))
    assert graph[prefix+'filter_dark_'+grade]['recognition']['param']==dict(
        roi=[x,163,14,14],lower=[[60,20,0]],upper=[[130,90,45]],count=selected_threshold,connected=False)
    assert graph[prefix+'filter_light_'+grade]['recognition']['param']==dict(
        roi=[x,163,14,14],lower=[[160,110,55]],upper=[[255,225,180]],count=off_threshold,connected=False)
    assert graph[prefix+'filter_'+grade+'_box']['recognition']==dict(type='DirectHit',param=dict(roi=[x-3,157,22,22]))
    assert graph[prefix+'filter_'+grade]['recognition']['param']==dict(
        all_of=[prefix+n for n in ('summon_lobby','filter_label_'+grade,'filter_'+grade+'_box')],box_index=2)


@pytest.mark.parametrize('grade,cx,pattern',[('S',352,r'^[0-7]$'),('SS+',503,r'^[01]$')])
def test_complete_rows_counters_and_join_targets_preserve_their_proofs(graph,grade,cx,pattern):
    p='玩法_'
    assert graph[p+'summon_row_summon_'+grade]['recognition']['param']==dict(
        all_of=[p+n for n in ('summon_lobby','summon_grade_'+grade,'summon_public_size','summon_plus')],box_index=0)
    children=('summon_row_summon_S','summon_available','filter_label_S','filter_dark_S',
              'filter_label_SS+','filter_light_SS+','summon_plus') if grade=='S' else ('summon_plus',)
    assert graph[p+'summon_join_summon_'+grade]['recognition']['param']==dict(
        all_of=[p+n for n in children],box_index=6 if grade=='S' else 0)
    expected=dict(type='OCR',param=dict(roi=[cx,154,20,35],expected=[pattern],threshold=.8,only_rec=True))
    assert graph[p+'summon_'+grade+'_count']['recognition']==graph[p+'summon_'+grade+'_value']['recognition']==expected


def test_ssplus_grade_and_label_keep_their_original_exact_ocr(graph):
    assert graph['玩法_summon_grade_SS+']['recognition']==dict(type='OCR',param=dict(
        roi=[90,195,85,78],expected=[r'^SS\+$'],threshold=.8,only_rec=False))
    assert graph['玩法_filter_label_SS+']['recognition']==dict(type='OCR',param=dict(
        roi=[997,151,90,42],expected=[r'^SS\+$'],threshold=.78,only_rec=False))
