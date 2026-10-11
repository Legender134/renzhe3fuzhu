"""Fixed full-frame blood cut-in predicate, with no gesture or OCR fallback."""
from pathlib import Path
import threading
import numpy as np
import pytest

NAMES=('极刃血影大招狂刃.png','极刃血影大招轮斩.png')


@pytest.fixture
def matcher(tmp_path):
    import cv2
    from ninja_daily.blood_cut_in import BloodCutIn
    folder=tmp_path/'image';folder.mkdir()
    for index,name in enumerate(NAMES):
        template=np.full((3,4,3),40+index,np.uint8)
        template[0,0]=(0,255,0)
        template[0,1]=(0,254,0)
        (folder/name).write_bytes(cv2.imencode('.png',template)[1].tobytes())
    return BloodCutIn(tmp_path)


def image():return np.zeros((720,1280,3),np.uint8)


def responses(monkeypatch,values):
    import cv2
    counts=[0,0];calls=[];lock=threading.Lock()
    def match(frame,template,method,mask=None):
        # Associate responses with fixed templates, independent of worker start order.
        index=int(template[1,1,0])-40
        with lock:
            calls.append((frame,template,method,mask.copy() if mask is not None else None))
            value=values[counts[index]*2+index];counts[index]+=1
        if isinstance(value,Exception):raise value
        return np.array(value,dtype=np.float32)
    monkeypatch.setattr(cv2,'matchTemplate',match)
    return calls


@pytest.mark.parametrize('bad',[None,[],np.zeros((720,1280),np.uint8),np.zeros((720,1280,4),np.uint8),
    np.zeros((719,1280,3),np.uint8),np.zeros((720,1279,3),np.uint8),np.zeros((720,1280,3),np.float32)])
def test_invalid_current_frame_is_an_error_before_template_loading(matcher,bad):
    with pytest.raises(ValueError):matcher.match(bad)


def test_bgr_original_method_exact_green_mask_and_entire_current_frame(matcher,monkeypatch):
    import cv2
    calls=responses(monkeypatch,[[[.1]],[[.2]]]);current=image()
    assert matcher.match(current) is None
    assert len(calls)==2
    for frame,template,method,mask in calls:
        assert frame is current and frame.shape==(720,1280,3)
        assert template.shape==(3,4,3) and method==cv2.TM_CCOEFF_NORMED==5
        assert mask[0,0]==0 and mask[0,1]==255
        assert np.count_nonzero(mask==0)==1


def test_highest_finite_score_returns_its_positive_full_template_box(matcher,monkeypatch):
    responses(monkeypatch,[[[.81,.9],[.4,.2]],[[.1,.2],[.3,.99]]])
    result=matcher.match(image())
    assert result.box==(1,1,4,3) and result.score==float(np.float32(.99))


def test_float32_value_above_double_point8_is_not_rounded_down(matcher,monkeypatch):
    # C++ compares the float result converted to double against literal .8.
    assert float(np.float32(.8))>.8
    responses(monkeypatch,[[[np.float32(.8)]],[[.1]]])
    assert matcher.match(image()).score==float(np.float32(.8))


def test_next_float_below_threshold_does_not_hit(matcher,monkeypatch):
    below=np.nextafter(np.float32(.8),np.float32(0))
    responses(monkeypatch,[[[below]],[[.1]]])
    assert matcher.match(image()) is None


def test_nonfinite_values_are_ignored_without_hiding_finite_positive(matcher,monkeypatch):
    responses(monkeypatch,[[[np.nan,np.inf],[-np.inf,.91]],[[np.inf]]])
    result=matcher.match(image())
    assert result.box==(1,1,4,3) and result.score==float(np.float32(.91))


def test_all_nonfinite_is_a_completed_negative_like_native(matcher,monkeypatch):
    responses(monkeypatch,[[[np.nan,np.inf]],[[np.nan,-np.inf]]])
    assert matcher.match(image()) is None


def test_templates_are_lazy_cached_but_each_new_frame_is_recomputed(matcher,monkeypatch):
    import cv2
    decode=cv2.imdecode;decoded=[]
    def read(*a):decoded.append(True);return decode(*a)
    monkeypatch.setattr(cv2,'imdecode',read)
    assert decoded==[]
    calls=responses(monkeypatch,[[[.9]],[[.1]],[[.1]],[[.2]]])
    first=image();second=image()
    assert matcher.match(first) is not None
    assert matcher.match(second) is None
    assert len(decoded)==2 and len(calls)==4
    assert calls[0][0] is first and calls[2][0] is second


def test_match_exception_propagates_even_after_an_earlier_positive(matcher,monkeypatch):
    error=RuntimeError('native match failed')
    responses(monkeypatch,[[[.99]],error])
    with pytest.raises(RuntimeError,match='native match failed'):matcher.match(image())


@pytest.mark.parametrize('problem',['missing','corrupt'])
def test_unavailable_fixed_template_is_an_error_not_a_negative(tmp_path,problem):
    from ninja_daily.blood_cut_in import BloodCutIn
    (tmp_path/'image').mkdir()
    if problem=='corrupt':(tmp_path/'image'/NAMES[0]).write_bytes(b'not PNG')
    with pytest.raises((FileNotFoundError,ValueError)):BloodCutIn(tmp_path).match(image())


def test_matching_never_changes_global_opencv_threads(matcher,monkeypatch):
    import cv2
    def forbidden(*a):raise AssertionError('global threading mutation')
    monkeypatch.setattr(cv2,'setNumThreads',forbidden)
    responses(monkeypatch,[[[.1]],[[.2]]])
    assert matcher.match(image()) is None


def test_both_fixed_matches_overlap_on_two_workers_and_borrow_the_same_unchanged_frame(matcher,monkeypatch):
    import cv2
    main=threading.get_ident();barrier=threading.Barrier(2,timeout=1);seen=[];loaded=[]
    before=set(threading.enumerate());current=image();load=matcher._load
    def load_on_caller(*args):loaded.append(threading.get_ident());return load(*args)
    def match(frame,template,method,mask=None):
        seen.append((threading.get_ident(),frame,template,method,mask))
        barrier.wait()
        return np.array([[.1]],dtype=np.float32)
    monkeypatch.setattr(matcher,'_load',load_on_caller);monkeypatch.setattr(cv2,'matchTemplate',match)
    assert matcher.match(current) is None
    assert loaded==[main] and len({row[0] for row in seen})==2
    assert all(worker!=main and frame is current and method==cv2.TM_CCOEFF_NORMED
               for worker,frame,_,method,_ in seen)
    assert {(id(row[2]),id(row[4])) for row in seen}=={(id(t),id(m)) for t,m in matcher._templates}
    assert not current.any() and current.flags.writeable
    assert set(threading.enumerate())==before


def test_out_of_order_completion_keeps_first_template_tie_and_first_argmax(matcher,monkeypatch):
    import cv2
    second_finished=threading.Event();order=[]
    def match(frame,template,method,mask=None):
        if int(template[1,1,0])==40:
            assert second_finished.wait(1)
            order.append('first');return np.array([[.1,.92,.92]],dtype=np.float32)
        order.append('second');second_finished.set();return np.array([[.92]],dtype=np.float32)
    monkeypatch.setattr(cv2,'matchTemplate',match)
    result=matcher.match(image())
    assert order==['second','first']
    assert result.box==(1,0,4,3) and result.score==float(np.float32(.92))


def test_two_match_errors_preserve_first_template_exception_identity(matcher,monkeypatch):
    import cv2
    second_finished=threading.Event();first=ValueError('first');second=RuntimeError('second')
    def match(frame,template,method,mask=None):
        if int(template[1,1,0])==40:
            assert second_finished.wait(1)
            raise first
        second_finished.set();raise second
    monkeypatch.setattr(cv2,'matchTemplate',match)
    with pytest.raises(ValueError) as caught:matcher.match(image())
    assert caught.value is first


def test_first_error_does_not_return_until_other_match_releases_its_frame(matcher,monkeypatch):
    import cv2
    second_started=threading.Event();release=threading.Event();second_done=threading.Event()
    returned=threading.Event();errors=[];failure=RuntimeError('first failure')
    def match(frame,template,method,mask=None):
        if int(template[1,1,0])==40:raise failure
        second_started.set()
        assert release.wait(2)
        second_done.set();return np.array([[.1]],dtype=np.float32)
    def call():
        try:matcher.match(image())
        except BaseException as error:errors.append(error)
        finally:returned.set()
    monkeypatch.setattr(cv2,'matchTemplate',match);caller=threading.Thread(target=call)
    caller.start()
    try:
        assert second_started.wait(1)
        assert not returned.wait(.02)
    finally:release.set();caller.join(2)
    assert not caller.is_alive() and second_done.is_set() and returned.is_set()
    assert errors==[failure]
