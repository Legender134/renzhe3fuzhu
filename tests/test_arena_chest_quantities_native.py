"""Real hammer3 and whole-line quantity checks, all input/ACKs fake."""
import pytest
import test_arena_classic_chest_native as chest_cases
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context

CURRENT = 'goal_arena_r5_bounded_diagnostic.png'


def test_native_actual_hammer_three_chest_requires_all_original_fields(native, graph, monkeypatch):
    monkeypatch.setattr(chest_cases, 'CURRENT', CURRENT)
    chest_cases.test_native_classic_chest_requires_all_five_fields_and_rejects_other_pages(native, graph)


def test_native_actual_hammer_three_chest_fresh_confirm_and_two_final_reads(native, tmp_path, monkeypatch):
    monkeypatch.setattr(chest_cases, 'CURRENT', CURRENT)
    # The existing final is an explicit replay successor, not another claimed
    # automatic run or a statement about the current device page.
    chest_cases.test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native, tmp_path)


CASES = [
    ('铁锤×1', True), ('铁锤×999999', True), ('忍币×3', True), ('忍币×999999', True),
    ('勾玉×1', True), ('勾玉×999999', True), ('铁锤×0', False), ('铁锤×03', False),
    ('铁锤×-3', False), ('铁锤×1000000', False), ('购买铁锤×3', False),
    ('铁锤×3勾玉×20', False), ('勾玉×20购买', False), ('金币×3', False), ('铁锤', False),
]


@pytest.mark.parametrize('start', [0, 5, 10])
def test_native_whole_received_label_accepts_only_known_single_bounded_quantity(native, start):
    import numpy as np
    from PIL import Image, ImageDraw, ImageFont
    original = frame(CURRENT)
    font = ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', 28)

    def check(reco):
        rows = []
        for text, expected in CASES[start:start+5]:
            image = Image.fromarray(original[:, :, ::-1]); draw = ImageDraw.Draw(image)
            draw.rectangle((520, 485, 764, 539), fill=(11, 16, 26))
            # Keep repeated boundary digits visually separated; the test must
            # exercise the grammar, not depend on unreadable synthetic text.
            x = 526.
            for char in text:
                draw.text((round(x), 490), char, font=font, fill=(255, 255, 255))
                x += font.getlength(char) + 2
            assert x <= 765, text
            synthetic = np.asarray(image)[:, :, ::-1].copy()
            detail = reco('玩法_arena_result_classic_chest_item', synthetic)
            observed = ''.join(r['text'] for r in detail.raw_detail['all']).replace(' ', '').replace('x', '×').replace('X', '×')
            assert observed == text, (text, detail.raw_detail)
            if text == '金币×3':
                # The finite-name grammar permits this label, but these old
                # synthetic pixels score .784035: the original .8 still gates it.
                assert max(row['score'] for row in detail.raw_detail['all']) < .8
            assert detail.hit is expected, (text, detail.raw_detail)
            assert reco('玩法_arena_result_classic_chest', synthetic).hit is expected, text
            rows.append((text, detail.hit))
        print('classic-chest-dynamic-whole-label', rows, flush=True)
    in_native_context(native, original, check)
