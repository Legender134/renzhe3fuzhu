"""Mandatory current Oct04 packet; Wind/Fire may not authorize Thunder."""
import pytest
from test_shop_wind_native import native,base_native,actual
from test_gameplay_visuals import in_native_context

def test_actual_thunder_card_and_detail_are_complete_and_distinct(native):
    card=actual('oct04_thunder_shop.png');dialog=actual('oct04_thunder_dialog.png')
    def check(r):
        assert [i for i in range(8) if r('玩法_shop_thunder_card_'+str(i),card).hit]==[5]
        assert r('玩法_shop_thunder_open_5',card).hit
        assert not any(r('玩法_shop_wind_card_'+str(i),card).hit for i in range(8))
        assert not r('玩法_shop_thunder_purchase',card).hit
    in_native_context(native,card,check)
    def purchase(r):
        assert r('玩法_shop_thunder_purchase',dialog).hit
        assert not r('玩法_shop_wind_purchase',dialog).hit and not r('玩法_shop_purchase',dialog).hit
        assert not r('玩法_shop_thunder_purchase_guard',dialog).hit
    in_native_context(native,dialog,purchase)

@pytest.mark.parametrize('roi',[(515,265,190,50),(515,320,230,38),(520,390,315,29),
    (450,445,550,45),(540,510,58,65),(600,508,100,65),(710,508,85,65)])
def test_missing_thunder_quantity_currency_price_or_button_never_buys(native,roi):
    image=actual('oct04_thunder_dialog.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    assert not in_native_context(native,image,lambda r:r('玩法_shop_thunder_purchase',image).hit)

@pytest.mark.parametrize('roi',[(258,382,225,43),(283,418,185,45),(394,550,42,25),
    (313,567,85,60),(348,567,125,60)])
def test_missing_thunder_card_identity_never_opens(native,roi):
    image=actual('oct04_thunder_shop.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    assert not in_native_context(native,image,lambda r:r('玩法_shop_thunder_open_5',image).hit)
