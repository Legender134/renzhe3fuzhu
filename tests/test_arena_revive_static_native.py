"""Recorded #94 digit-animation miss; static proof remains read-only."""
import json
from test_arena_revive_static import CURRENT, PARTS
from test_arena_revive_countdown import graph
from test_narrow_result_visuals import native, base_native
from test_gameplay_visuals import frame, in_native_context
import test_arena_revive_small_green_native as existing_chain


def test_native_actual_unreadable_digit_has_all_static_proofs_and_needs_each(native, graph):
    image = frame(CURRENT)
    def check(reco):
        digit = reco('玩法_arena_revive_countdown', image)
        print('revive-static-countdown-diagnostic', digit.hit, json.dumps(digit.raw_detail, ensure_ascii=False), flush=True)
        assert digit.hit is False
        for part in PARTS:
            name = '玩法_arena_revive_' + part
            result = reco(name, image)
            print('revive-static-actual', name, result.hit, json.dumps(result.raw_detail, ensure_ascii=False), flush=True)
            assert result.hit is True
        assert reco('玩法_arena_revive_wait', image).hit is True
        for part in PARTS:
            x, y, w, h = graph['玩法_arena_revive_' + part]['recognition']['param']['roi']
            masked = image.copy(); masked[y:y+h, x:x+w] = 0
            assert reco('玩法_arena_revive_wait', masked).hit is False, part
        no_digit = image.copy(); no_digit[95:185, 595:690] = 0
        assert reco('玩法_arena_revive_countdown', no_digit).hit is False
        assert reco('玩法_arena_revive_wait', no_digit).hit is True
    in_native_context(native, image, check)


def test_native_static_wait_rejects_other_pages_and_partial_identity(native):
    from test_arena_revive_small_green import NEGATIVES
    image = frame(CURRENT)
    def check(reco):
        for file in NEGATIVES:
            assert reco('玩法_arena_revive_wait', frame(file)).hit is False, file
        only_green = image.copy(); only_green[:] = 0
        only_green[565:620, 535:750] = image[565:620, 535:750]
        assert reco('玩法_arena_revive_wait', only_green).hit is False
    in_native_context(native, image, check)


def test_native_actual_unreadable_digit_waits_for_two_final_reads_with_zero_ack(native, monkeypatch):
    # The final is the existing recorded successor, not a claim of live #94
    # completion. The production helper checks guards, receipts and budgets.
    monkeypatch.setattr(existing_chain, 'CURRENT', CURRENT)
    monkeypatch.setattr(existing_chain, 'OLD', (CURRENT,))
    existing_chain.test_native_production_arena_scope_waits_without_input_until_two_final_frames(native)
