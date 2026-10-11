"""Fixed geometry of the recorded narrow opponent's depleted health strip."""


def depleted_right_bar(image):
    import numpy as np
    if not isinstance(image,np.ndarray) or image.dtype!=np.uint8 or image.shape!=(720,1280,3):
        raise ValueError('狭路血条识别需要当前1280×720三通道uint8截图。')
    # Ten fixed inner columns, from the top through the last fully filled row.
    # Require an empty prefix and a continuous red suffix, rather than a lower
    # global count. Full bars remain covered by the original ColorMatch node.
    rgb=image[5:54,1266:1276,::-1]
    red=((rgb>=[130,0,0])&(rgb<=[220,100,100])).all(axis=2).all(axis=1)
    empty=(rgb<=30).all(axis=2).all(axis=1)
    indices=np.flatnonzero(red)
    if len(indices)<2:return False
    first=int(indices[0])
    if first<1 or not red[first:].all():return False
    if empty[:first].all():return True
    # One uniform anti-aliased boundary row may separate the two regions.
    boundary=rgb[first-1].astype(int)
    return bool(first>=2 and empty[:first-1].all() and
        ((boundary[:,0]>30)&(boundary[:,0]<130)
         &(boundary[:,1]<=100)&(boundary[:,2]<=100)
         &(boundary[:,0]>=2*boundary[:,1])
         &(boundary[:,0]>=2*boundary[:,2])).all())
