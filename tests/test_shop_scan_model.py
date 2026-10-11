"""The full eight-card OCR must fit the original fresh authorization path."""
from test_narrow_hud import SOURCE
from shop_graphs import shop_graphs


def test_shop_full_grid_uses_existing_fast_model_without_shrinking_authority():
    graph=shop_graphs(SOURCE)['预算商店']
    assert graph['玩法_shop_availability_scan']['recognition']==dict(
        type='OCR',param=dict(roi=[0,100,970,360],expected=['.+'],threshold=.8,
                              model='pve_navigation'))
    for slot in range(8):
        assert graph[f'玩法_shop_open_{slot}']['recognition']['param']['all_of']==[
            f'玩法_shop_card_{slot}',f'玩法_shop_no_soldout_{slot}']
        assert graph[f'玩法_shop_no_soldout_{slot}']['recognition']['param']==dict(
            custom_recognition='ShopNoSoldout',custom_recognition_param={'slot':slot})
