"""Pinned Maa parity on recorded negatives and explicitly synthetic positives."""
import json
import time
from pathlib import Path
import numpy as np
import pytest
from test_gameplay_visuals import native,frame,in_native_context

ROOT=Path(__file__).resolve().parents[1]


def test_native_fixed_blood_maximum_matches_original_full_frame_predicate(native):
    import cv2
    from ninja_daily.blood_cut_in import BloodCutIn
    resource_root=ROOT/'vendor/mr3a/resource'
    matcher=BloodCutIn(resource_root)
    boss=frame('goal_narrow_results_observe_03.png')
    cases=[('boss',boss,False),('runner',frame('goal_narrow_results_observe_02.png'),False)]
    for name in BloodCutIn._NAMES:
        template=cv2.imdecode(np.frombuffer((resource_root/'image'/name).read_bytes(),np.uint8),1)
        for x,y in ((50,300),(1100,530)):
            current=boss.copy();h,w=template.shape[:2];current[y:y+h,x:x+w]=template
            cases.append((f'synthetic-{name}-{x}-{y}',current,True))
    def check(reco):
        rows=[]
        for name,current,expected in cases:
            start=time.monotonic();result=matcher.match(current);elapsed=time.monotonic()-start
            start=time.monotonic();original=reco('玩法_blood_active_icon',current);native_elapsed=time.monotonic()-start
            assert (result is not None)==original.hit==expected,(name,original.raw_detail,result)
            if result is not None:
                maximum=max(row['score'] for row in original.raw_detail['all'])
                assert abs(result.score-maximum)<1e-5
                x,y,w,h=result.box;assert 0<=x<x+w<=1280 and 0<=y<y+h<=720
            rows.append(dict(case=name,hit=expected,python_seconds=elapsed,maa_seconds=native_elapsed,
                             score=result.score if result else None))
            print('blood-maximum',json.dumps(rows[-1],ensure_ascii=False),flush=True)
        print('blood-maximum-version',cv2.__version__,flush=True)
    in_native_context(native,boss,check)
