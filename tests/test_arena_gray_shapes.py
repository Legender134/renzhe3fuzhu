"""Complete arena shape alternatives; a score/pause surface is never a HUD."""
from pathlib import Path
import hashlib,json,struct,sys
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from gameplay_graphs import gameplay_graphs
SOURCE=ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
SURFACE=('arena_pause_left','arena_pause_right','arena_live_pause_left_edge',
         'arena_live_pause_right_edge','arena_live_pause_gap','arena_live_score')
SHAPES=('arena_gray_jump_shape','arena_gray_drop_shape','arena_gray_slide_shape')

@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']

def hit(graph,name,leaves):
    node=graph['玩法_'+name]['recognition'];p=node['param'];kind=node['type']
    if kind in ('And','Or'):
        values=(hit(graph,n.removeprefix('玩法_'),leaves) for n in p['all_of' if kind=='And' else 'any_of'])
        return (all if kind=='And' else any)(values)
    return kind=='DirectHit' or name in leaves

@pytest.mark.parametrize('movement',SHAPES[1:])
def test_complete_gray_glyphs_can_authorize_only_their_arena_slots(graph,movement):
    leaves=set(SURFACE)|{SHAPES[0],movement}
    assert hit(graph,'arena_live_hud',leaves)
    assert hit(graph,'arena_jump_ready',leaves)
    assert hit(graph,'arena_drop_ready',leaves)==movement.endswith('drop_shape')
    assert hit(graph,'arena_slide_ready',leaves)==movement.endswith('slide_shape')
    assert not hit(graph,'arena_flip_ready',leaves)
    assert not hit(graph,'hud',leaves) and not hit(graph,'narrow_hud',leaves)

@pytest.mark.parametrize('movement',SHAPES[1:])
@pytest.mark.parametrize('missing',(*SURFACE,SHAPES[0],'movement'))
def test_every_surface_and_both_distant_glyphs_are_required(graph,movement,missing):
    leaves=set(SURFACE)|{SHAPES[0],movement}
    leaves.remove(movement if missing=='movement' else missing)
    assert not hit(graph,'arena_live_hud',leaves)

def test_surface_or_two_shapes_alone_never_authorize_a_hud(graph):
    assert not hit(graph,'arena_live_hud',set(SURFACE))
    assert not hit(graph,'arena_live_hud',set(SHAPES))
    assert not hit(graph,'arena_live_hud',set(SURFACE)|{SHAPES[1],SHAPES[2]})

def test_old_white_conjunction_remains_first_and_white_thresholds_are_unchanged(graph):
    assert graph['玩法_arena_live_hud']['recognition']==dict(type='Or',param=dict(any_of=[
        '玩法_arena_white_full_hud','玩法_arena_gray_full_hud']))
    assert graph['玩法_arena_white_full_hud']['recognition']['param']['all_of']==[
        '玩法_arena_surface','玩法_family_movement_icon','玩法_jump_white']
    assert graph['玩法_arena_gray_full_hud']['recognition']['param']['all_of']==[
        '玩法_arena_surface','玩法_arena_gray_jump_shape','玩法_arena_gray_movement_shape']
    for name,count in [('jump_white',950),('flip_stem',300),('flip_wings',350),('flip_tip',80)]:
        p=graph['玩法_'+name]['recognition']['param']
        assert p['lower']==[[235,235,235]] and p['count']==count
    assert hit(graph,'arena_live_hud',set(SURFACE)|{'slide_icon','jump_white'})

@pytest.mark.parametrize('slot,old,shape,roi',[
    ('jump','jump_white',SHAPES[0],[1070,589,50,60]),
    ('drop','flip_icon',SHAPES[1],[176,585,60,60])])
def test_ready_or_retains_original_direct_target_and_own_shape(graph,slot,old,shape,roi):
    assert graph['玩法_arena_'+slot+'_ready_box']['recognition']==dict(type='DirectHit',param=dict(roi=roi))
    assert graph['玩法_arena_'+slot+'_ready']['recognition']['param']==dict(
        all_of=['玩法_arena_'+slot+'_proof','玩法_arena_'+slot+'_ready_box'],box_index=1)
    assert graph['玩法_arena_'+slot+'_proof']['recognition']==dict(type='Or',param=dict(any_of=['玩法_'+old,'玩法_'+shape]))

def test_slide_returns_original_icon_box_first_and_keeps_original_search_geometry(graph):
    assert graph['玩法_arena_slide_ready']['recognition']==dict(type='Or',param=dict(any_of=[
        '玩法_slide_icon','玩法_arena_gray_slide_shape']))
    assert graph['玩法_arena_gray_slide_shape']['recognition']['param']['roi']==graph['玩法_slide_icon']['recognition']['param']['roi']

@pytest.mark.parametrize('name',SHAPES)
def test_shape_templates_are_readonly_masked_complete_glyphs_with_frozen_origins(graph,name):
    node=graph['玩法_'+name];p=node['recognition']['param']
    assert node['recognition']['type']=='TemplateMatch'
    assert p['green_mask'] is True and p['threshold']==.85 and len(p['template'])==1
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
    file=p['template'][0];assert file.startswith('local-arena-')
    metadata=json.loads((ROOT/'vendor/mr3a/local-ui-origin.json').read_text('utf8'))[file]
    assert hashlib.sha256((ROOT/'vendor/mr3a/resource/image'/file).read_bytes()).hexdigest()==metadata['sha256']
    assert metadata['private_frame'] and metadata['normalized_roi']
    raw=(ROOT/'vendor/mr3a/resource/image'/file).read_bytes()
    assert list(struct.unpack('>II',raw[16:24]))==metadata['normalized_roi'][2:]
    if name.endswith('slide_shape'):
        old=(ROOT/'vendor/mr3a/resource/image/下滑.png').read_bytes()
        assert raw[16:24]==old[16:24]  # Both matchers return the same glyph-box size.

@pytest.mark.parametrize('side',['left','right'])
def test_independent_weapon_surface_route_and_original_target_are_unchanged(graph,side):
    assert graph['玩法_arena_weapon_'+side+'_surface_ready']['recognition']==dict(type='And',param=dict(
        all_of=['玩法_arena_surface','玩法_arena_weapon_'+side+'_ready'],box_index=1))
