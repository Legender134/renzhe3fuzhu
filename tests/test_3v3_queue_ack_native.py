"""Current queue page must be recognized before changing wait semantics."""
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_current_estimated_queue_is_complete(native):
    image=frame('sep22-3v3-r15.png')
    def check(reco):
        result=reco('玩法_3v3_queue_beginner',image)
        print('current-queue',result.hit,result.raw_detail,flush=True)
        assert result.hit
        assert not reco('玩法_3v3_queue_difficult',image).hit
    in_native_context(native,image,check)
