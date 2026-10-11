"""Required observed card/dialog identity, never a device purchase."""
from pathlib import Path
import importlib.util
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native as base_native,in_native_context

@pytest.fixture(scope='module')
def native(base_native):
    root=Path(__file__).resolve().parents[1]
    spec=importlib.util.spec_from_file_location('wind_candidate',root/'scripts/shop_wind_graphs.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    assert base_native.resource.override_pipeline(mod.shop_wind_graphs())
    return base_native

def actual(name):
    root=Path(__file__).resolve().parents[1]
    path=root/'.local/expanded-gameplay-20260907'/name
    assert path.is_file(),'mandatory wind shop evidence missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def test_actual_wind_card_and_fixed_purchase_identity(native):
    card=actual('oct04_wind_shop.png');dialog=actual('oct04_wind_dialog.png')
    def card_check(r):
        assert [i for i in range(8) if r('玩法_shop_wind_card_'+str(i),card).hit]==[5]
        assert r('玩法_shop_wind_open_5',card).hit
        assert not r('玩法_shop_wind_purchase',card).hit
    in_native_context(native,card,card_check)
    def dialog_check(r):
        for n in ('dialog','dialog_coin','dialog_price','dialog_buy','purchase'):
            d=r('玩法_shop_wind_'+n,dialog)
            print(n,d.hit,flush=True)
            assert d.hit,n
        assert not r('玩法_shop_purchase',dialog).hit
    in_native_context(native,dialog,dialog_check)

@pytest.mark.parametrize('roi',[(515,265,190,50),(515,320,230,38),(520,390,315,29),
    (450,445,550,45),(540,510,58,65),(600,508,100,65),(710,508,85,65)])
def test_wind_missing_product_quantity_currency_price_or_button_never_buys(native,roi):
    image=actual('oct04_wind_dialog.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    assert not in_native_context(native,image,lambda r:r('玩法_shop_wind_purchase',image).hit)

@pytest.mark.parametrize('roi',[(258,382,225,43),(283,418,185,45),(394,550,42,25),
    (313,567,85,60),(348,567,125,60)])
def test_missing_card_product_count_packet_currency_or_price_never_opens(native,roi):
    image=actual('oct04_wind_shop.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    assert not in_native_context(native,image,lambda r:r('玩法_shop_wind_open_5',image).hit)
