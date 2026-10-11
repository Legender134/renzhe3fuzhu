"""A public count excludes the people icon without weakening room eligibility."""
import re

import pytest

from test_weekly_summon_current import graph


def test_public_size_reads_only_the_observed_number_area_with_original_ocr_contract(graph):
    node=graph['玩法_summon_public_size']
    assert node['recognition']==dict(type='OCR',param=dict(
        roi=[398,202,50,40],expected=[r'^[1-4]/5$'],threshold=.8,only_rec=False))
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


def test_public_size_rejects_icon_prefix_full_room_and_malformed_count(graph):
    pattern=graph['玩法_summon_public_size']['recognition']['param']['expected'][0]
    assert all(re.fullmatch(pattern,text) for text in ('1/5','2/5','3/5','4/5'))
    assert all(not re.fullmatch(pattern,text) for text in ('24/5','0/5','5/5','4/50','4','/5','4/5人'))


@pytest.mark.parametrize('grade',['S','SS+'])
def test_public_row_still_requires_grade_size_plus_and_lobby(graph,grade):
    assert graph['玩法_summon_row_summon_'+grade]['recognition']==dict(type='And',param=dict(
        all_of=['玩法_'+n for n in ('summon_lobby','summon_grade_'+grade,'summon_public_size','summon_plus')],box_index=0))
