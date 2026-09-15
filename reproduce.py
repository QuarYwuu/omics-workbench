"""Rerun a recorded search or training job from a project export."""
import argparse,json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import engine as E
p=argparse.ArgumentParser();p.add_argument('--matrix',required=True);p.add_argument('--job',required=True);p.add_argument('--output',required=True);p.add_argument('--target',default='Group');p.add_argument('--sample',default='sample');p.add_argument('--metadata');p.add_argument('--group-field',default='');a=p.parse_args()
j=E.read(a.job);o=j['options'];x,l,g=E.import_matrix(a.matrix,target=a.target,sample=a.sample,metadata=a.metadata,group_field=a.group_field);y=E.binary(l,o['positive']);out=Path(a.output);out.mkdir(exist_ok=True,parents=True)
for name in o['models']:
    for seed in o['seeds']:
        dest=out/f'{name}_{seed}';dest.mkdir(exist_ok=True)
        if j['kind']=='selection':
            tr,te=E.split(y,seed,o['test_size'],g);forced=[f for f,v in j['decisions'].items() if v=='include'];excluded=[f for f,v in j['decisions'].items() if v=='exclude'];fs,h,s=E.ga_search(x.iloc[tr],y[tr],name,seed,j['preprocessing'],o,forced,excluded,np.asarray(g)[tr] if g is not None else None);E.write(dest/'features.json',{'features':fs,'stats':s});pd.DataFrame(h).to_csv(dest/'evolution.csv',index=False)
        else:
            r,pipe,pred,_=E.train_run(x,y,j['set']['features'] if j.get('set') else [],name,seed,j['preprocessing'],o,g);E.write(dest/'run.json',r);joblib.dump(pipe,dest/'model.joblib');pred.to_csv(dest/'predictions.csv',index=False)
