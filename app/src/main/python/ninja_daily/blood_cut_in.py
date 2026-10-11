"""Boolean existence equivalent of the two pinned masked blood templates.

MaaFramework 5.12.2 TemplateMatcher uses BGR TM_CCOEFF_NORMED, excludes
exact (0,255,0) pixels, skips nonfinite scores and accepts score > .8.
Its descending-score NMS retains the finite global maximum. This predicate
needs only that existence result; its returned box must never be a tap target.
"""
from dataclasses import dataclass
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor


@dataclass(frozen=True)
class BloodCutInMatch:
    box: tuple
    score: float


class BloodCutIn:
    """Load only fixed packaged images; cache templates, never frame results."""

    _NAMES=('极刃血影大招狂刃.png','极刃血影大招轮斩.png')

    def __init__(self,resource_root):
        self._image_root=Path(resource_root)/'image'
        self._templates=None

    def _load(self,cv2,np):
        templates=[]
        for name in self._NAMES:
            data=np.frombuffer((self._image_root/name).read_bytes(),np.uint8)
            template=cv2.imdecode(data,cv2.IMREAD_COLOR)
            if (template is None or template.ndim!=3 or template.shape[2]!=3
                or not 0<template.shape[0]<=720 or not 0<template.shape[1]<=1280):
                raise ValueError('血影固定模板无法解码：'+name)
            mask=cv2.bitwise_not(cv2.inRange(template,(0,255,0),(0,255,0)))
            # Maa also releases a mask when every pixel is valid.
            templates.append((template,None if np.all(mask) else mask))
        self._templates=tuple(templates)

    def match(self,image):
        import cv2
        import numpy as np
        if not isinstance(image,np.ndarray) or image.dtype!=np.uint8 or image.shape!=(720,1280,3):
            raise ValueError('血影识别必须使用当前1280×720三通道uint8截图。')
        if self._templates is None:self._load(cv2,np)
        # Only the two independent native computations run on workers. The
        # context waits for both even on errors, before releasing this frame.
        with ThreadPoolExecutor(max_workers=2,thread_name_prefix='blood-cut-in') as pool:
            futures=[pool.submit(cv2.matchTemplate,image,template,cv2.TM_CCOEFF_NORMED,mask=mask)
                     for template,mask in self._templates]
            best=None
            for (template,mask),future in zip(self._templates,futures):
                matched=future.result()  # Original template order, including ties/errors.
                finite=np.isfinite(matched)
                if not np.any(finite):continue
                values=np.where(finite,matched,-np.inf)
                index=int(np.argmax(values))
                # Convert before comparing: numpy float32 .8 rounds differently
                # from the native double threshold, including at its boundary.
                score=float(values.flat[index])
                if score>.8 and (best is None or score>best.score):
                    y,x=divmod(index,values.shape[1]);h,w=template.shape[:2]
                    best=BloodCutInMatch((x,y,w,h),score)
        return best
