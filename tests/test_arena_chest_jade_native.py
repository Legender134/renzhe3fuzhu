"""Observed jade20 chest and dynamic quantities versus purchases; fake input."""
import json
import pytest
import test_arena_classic_chest_native as chest_cases
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

CURRENT='goal_arena_whole_current_1306.png'

def test_native_observed_jade20_chest_all_fields_and_masks(native,graph,monkeypatch):
    monkeypatch.setattr(chest_cases,'CURRENT',CURRENT)
    chest_cases.test_native_classic_chest_requires_all_five_fields_and_rejects_other_pages(native,graph)

def test_native_observed_jade20_chest_fresh_confirm_and_two_final_reads(native,tmp_path,monkeypatch):
    monkeypatch.setattr(chest_cases,'CURRENT',CURRENT)
    # The existing final is an explicit replay successor, not a claim that the
    # two frames came from one automatic device run.
    chest_cases.test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native,tmp_path)

def test_native_jade_positive_quantities_are_dynamic_but_purchase_is_rejected(native):
    import numpy as np
    from PIL import Image,ImageDraw,ImageFont
    font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28)
    original=frame(CURRENT)
    def check(reco):
        rows=[]
        for text in ('勾玉×2','勾玉×200','购买勾玉×20'):
            synthetic=original.copy()
            image=Image.fromarray(synthetic[:,:,::-1]);draw=ImageDraw.Draw(image)
            draw.rectangle((520,485,764,539),fill=(11,16,26))
            # The real item line is centered in its complete OCR crop.
            x=642-font.getlength(text)/2
            draw.text((round(x),490),text,font=font,fill=(255,255,255))
            synthetic=np.asarray(image)[:,:,::-1].copy()
            item=reco('玩法_arena_result_classic_chest_item',synthetic)
            rows.append(dict(text=text,hit=item.hit,detail=item.raw_detail))
            observed=''.join(r['text'] for r in item.raw_detail['all']).replace(' ','').replace('x','×').replace('X','×')
            assert observed==text,rows[-1]  # Rejection must not rely on unreadable text.
            expected=not text.startswith('购买')
            assert item.hit is expected,text
            assert reco('玩法_arena_result_classic_chest',synthetic).hit is expected,text
        assert not reco('玩法_arena_result_classic_chest',frame('shop_d_dialog.png')).hit
        print('jade-chest-dynamic-and-purchase',json.dumps(rows,ensure_ascii=False),flush=True)
    in_native_context(native,original,check)
