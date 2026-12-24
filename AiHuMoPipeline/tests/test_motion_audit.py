import numpy as np
import pandas as pd
import pytest
from aihumo.features import validateMotion
from aihumo.storage import save_parquet_atomic

def testCircularMotion(tmp_path):
    # Constant speed does not imply zero acceleration on a curved path.
    t=np.arange(9)/4
    p=np.c_[np.cos(t),np.sin(t),np.zeros(len(t))]
    v=np.diff(p,axis=0,prepend=np.full((1,3),np.nan))*4
    a=np.diff(v,axis=0,prepend=np.full((1,3),np.nan))*4
    data={'timestamp_s':t,'frame_id':np.arange(len(t))}
    for prefix,values in [('',p),('v',v),('a',a)]:
        for j,axis in enumerate('xyz'):
            data['n0_'+prefix+axis]=values[:,j]
    data['n0_acceleration_magnitude']=np.linalg.norm(a,axis=1)
    data['n0_speed']=np.linalg.norm(v,axis=1)
    df=pd.read_parquet(save_parquet_atomic(pd.DataFrame(data),tmp_path/'motion.parquet'))
    validateMotion(df)
    assert np.ptp(df.n0_speed[1:])<1e-10 and np.min(df.n0_acceleration_magnitude[2:])>.9
    for col,bad in [('n0_ax',df.n0_vx),('n0_acceleration_magnitude',df.n0_speed),('timestamp_s',0)]:
        with pytest.raises(ValueError):
            validateMotion(df.assign(**{col:bad}))
    validateMotion(df.assign(**{k:0*df[k] for k in df if k.startswith('n0_')}))
