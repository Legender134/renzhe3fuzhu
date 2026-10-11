"""The actual S29 fade can be observed but cannot authorize preparation."""
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_actual_fade_then_ready_requires_unchanged_complete_button(native,graph):
    fade=frame('oct02_r127_ready_fade.png')
    ready=[frame(f'oct02_r127_trace_a_{i:02}.png') for i in (1,2,3,4,5)]
    def check(reco):
        assert reco('玩法_3v3_confirmation',fade).hit
        assert not reco('玩法_3v3_prepare',fade).hit
        # Actual one, three and five confirmed players. The slash in 3/6
        # previously read as 1 when the crop included excess padding.
        for image in ready:
            assert reco('玩法_3v3_prepare',image).hit
        for name in ('3v3_ready_title','3v3_ready_count'):
            x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
            masked=fade.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_3v3_confirmation',masked).hit
    in_native_context(native,fade,check)
