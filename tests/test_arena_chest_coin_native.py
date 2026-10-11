"""Second observed classic reward uses the same full chest and result proof."""
import test_arena_classic_chest_native as chest_cases
from test_narrow_result_visuals import native,base_native,graph


def select_coin_frames(monkeypatch):
    monkeypatch.setattr(chest_cases,'CURRENT','goal_arena_gray_classic_chest_current.png')
    monkeypatch.setattr(chest_cases,'FINAL','goal_arena_gray_classic_chest_manual_reward.png')


def test_native_recorded_coin_chest_full_proof_masks_and_other_pages(native,graph,monkeypatch):
    select_coin_frames(monkeypatch)
    chest_cases.test_native_classic_chest_requires_all_five_fields_and_rejects_other_pages(native,graph)


def test_native_recorded_coin_chest_fresh_confirmation_and_final_receipt(native,tmp_path,monkeypatch):
    select_coin_frames(monkeypatch)
    chest_cases.test_native_classic_chest_fresh_confirm_then_two_final_reads_and_lobby(native,tmp_path)
