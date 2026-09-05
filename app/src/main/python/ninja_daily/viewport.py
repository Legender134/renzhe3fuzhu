from dataclasses import dataclass
import math

@dataclass(frozen=True)
class Viewport:
    x:int
    y:int
    width:int
    height:int
    frame_width:int
    frame_height:int

    @classmethod
    def resolve(cls,width,height,rect=None):
        if width<=height or height<360: raise ValueError('需要横屏且有效截图高度至少360')
        x,y,w,h = rect if rect is not None else (0,0,width,height)
        if any(type(v) is not int for v in (x,y,w,h)) or min(x,y)<0 or w<=0 or h<=0 or x+w>width or y+h>height:
            raise ValueError('视口越界')
        if abs(w/h-16/9)>0.003: raise ValueError('需要校准16:9游戏视口；禁止拉伸长屏')
        return cls(x,y,w,h,width,height)

    def point(self,x,y):
        if not all(isinstance(v,(int,float)) and math.isfinite(v) for v in (x,y)) or not (0<=x<1280 and 0<=y<720):
            raise ValueError('动作坐标越界')
        return (self.x+min(self.width-1,int(x*self.width/1280)), self.y+min(self.height-1,int(y*self.height/720)))
