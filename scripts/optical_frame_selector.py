"""Causal CPU Lucas–Kanade frame gate, an ablation rather than StreamChat reproduction.
Scores are fractions of image diagonal per second, NOT StreamChat threshold units.
All input timestamps must increase. No labels, future frames or questions are used.
"""
from dataclasses import dataclass
import math
import cv2
import numpy as np

@dataclass(frozen=True)
class FlowConfig:
    threshold: float = 0.003
    max_gap_seconds: float = 3.0
    chunk_seconds: float = 10.0
    max_frames_per_chunk: int = 4
    long_edge: int = 448
    min_tracks: int = 12

class OpticalFrameSelector:
    def __init__(self, config=FlowConfig()):
        if not (math.isfinite(config.threshold) and config.threshold>=0 and config.max_gap_seconds>0 and config.chunk_seconds>0 and config.max_frames_per_chunk>=1 and config.long_edge>=32):
            raise ValueError('Invalid selection configuration')
        self.config=config;self.previous=None;self.previous_time=None;self.last_kept=None;self.chunk=None;self.used=0;self.origin=None;self.slots=set()

    def observe(self, rgb, seconds):
        if not math.isfinite(seconds) or seconds<0 or (self.previous_time is not None and seconds<=self.previous_time):
            raise ValueError('Timestamps must be finite, nonnegative and strictly increasing')
        if rgb.ndim!=3 or rgb.shape[2]!=3 or rgb.dtype!=np.uint8:raise ValueError('Expected RGB uint8 image')
        c=self.config;h,w=rgb.shape[:2];scale=min(1,c.long_edge/max(h,w))
        gray=cv2.cvtColor(cv2.resize(rgb,(max(1,round(w*scale)),max(1,round(h*scale)))),cv2.COLOR_RGB2GRAY)
        if self.origin is None:self.origin=seconds
        chunk=int((seconds-self.origin)//c.chunk_seconds)
        if chunk!=self.chunk:self.chunk=chunk;self.used=0;self.slots=set()
        score=global_motion=residual=0.;tracks=0;reason='below_threshold'
        if self.previous is None:reason='first_frame'
        elif gray.shape!=self.previous.shape:reason='resolution_change'
        else:
            pts=cv2.goodFeaturesToTrack(self.previous,maxCorners=400,qualityLevel=.01,minDistance=5,blockSize=7)
            if pts is not None:
                nxt,ok,_=cv2.calcOpticalFlowPyrLK(self.previous,gray,pts,None,winSize=(21,21),maxLevel=3)
                if nxt is not None:
                    back,backok,_=cv2.calcOpticalFlowPyrLK(gray,self.previous,nxt,None,winSize=(21,21),maxLevel=3)
                    if back is not None:
                        mask=(ok.ravel()==1)&(backok.ravel()==1)&(np.linalg.norm(back-pts,axis=2).ravel()<1.5)
                        vectors=(nxt-pts).reshape(-1,2)[mask];tracks=len(vectors)
                        if tracks>=c.min_tracks:
                            median=np.median(vectors,axis=0);den=math.hypot(*gray.shape)*(seconds-self.previous_time)
                            global_motion=float(np.linalg.norm(median)/den)
                            residual=float(np.quantile(np.linalg.norm(vectors-median,axis=1),.9)/den)
                            # Preserve genuine global changes while recording pan sensitivity.
                            score=max(global_motion,residual)
            if tracks<c.min_tracks:reason='unreliable_flow'
            elif score>c.threshold:reason='motion_threshold'
            elif self.last_kept is None or seconds-self.last_kept>=c.max_gap_seconds:reason='max_gap'
        selected=reason!='below_threshold'
        slot=min(c.max_frames_per_chunk-1,int(((seconds-self.origin)%c.chunk_seconds)/(c.chunk_seconds/c.max_frames_per_chunk)))
        if selected and (self.used>=c.max_frames_per_chunk or slot in self.slots):selected=False;reason='chunk_budget'
        if selected:self.used+=1;self.last_kept=seconds;self.slots.add(slot)
        self.previous=gray;self.previous_time=seconds
        return dict(seconds=seconds,selected=selected,reason=reason,score=score,global_motion=global_motion,residual_motion=residual,valid_tracks=tracks,chunk=chunk)
