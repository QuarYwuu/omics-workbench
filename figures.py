from pathlib import Path
import textwrap
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from scipy.stats import gaussian_kde
import engine as E

def training_figures(q,job,x,labels,annotations):
    plt.rcParams.update({'font.family':['Arial','DejaVu Sans'],'font.size':9,'axes.spines.top':False,'axes.spines.right':False,'axes.linewidth':.7,'svg.fonttype':'none','pdf.fonttype':42})
    out=q/'figures';out.mkdir(exist_ok=True);positive=job['options']['positive'];group=labels.eq(positive).to_numpy()
    cmap=LinearSegmentedColormap.from_list('value',['#527fbd','#e6e3dd','#c97964'])
    def save(fig,name):
        for ext in ['png','svg','pdf']:fig.savefig(out/(name+'.'+ext),dpi=300,bbox_inches='tight',pad_inches=.2)
        plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(10,4));grid=np.linspace(0,1,201)
    completed=[r for r in job['runs'] if r['status']=='completed'];names=list(dict.fromkeys(r['model'] for r in completed))
    for i,name in enumerate(names):
        runs=[r for r in completed if r['model']==name];curves=[]
        for r in runs:
            p=pd.read_csv(q/f"{name}_{r['seed']}"/'predictions.csv');f,t,_=E.roc_curve(p.y_true,p.score);curves.append(np.interp(grid,f,t));axes[0].plot(f,t,color=E.COLORS[name],alpha=.15,lw=.7)
        avg=np.mean(curves,axis=0);avg[0]=0;avg[-1]=1;aucs=[r['metrics']['AUC'] for r in runs]
        axes[0].plot(grid,avg,color=E.COLORS[name],lw=1.7,label=f'{E.LABELS[name]} ({np.mean(aucs):.3f})')
        axes[1].errorbar(np.mean(aucs),i,xerr=np.std(aucs,ddof=1) if len(aucs)>1 else 0,fmt='o',color=E.COLORS[name],capsize=3)
    axes[0].plot([0,1],[0,1],color='#c1c8ce',ls='--',lw=.7);axes[0].set(xlim=(0,1),ylim=(0,1.01),xlabel='1 − Specificity',ylabel='Sensitivity');axes[0].legend(frameon=False,fontsize=8)
    axes[1].set_yticks(range(len(names)),[E.LABELS[n] for n in names]);axes[1].set(xlim=(0,1),xlabel='Hold-out AUC · mean ± SD');axes[1].invert_yaxis();fig.tight_layout(w_pad=4);save(fig,'model_performance')
    for name in names:
        runs=[r for r in completed if r['model']==name];blocks=[];features=sorted({f for r in runs for f in r['features']});importance={f:[] for f in features};signed={f:[] for f in features};zs={f:[] for f in features}
        for r in runs:
            b=np.load(q/f"{name}_{r['seed']}"/'shap.npz')
            for j,f in enumerate(b['features']):
                importance[f].append(float(np.abs(b['values'][:,j]).mean()));signed[f].append(b['values'][:,j]);zs[f].append(b['z'][:,j])
        features=sorted(features,key=lambda f:(-np.mean(importance[f]),f))[:20];n=len(features)
        pd.DataFrame([{'feature':f,'mean_abs_SHAP':np.mean(importance[f]),'runs_present':len(importance[f])} for f in importance]).to_csv(q/(name+'_shap_importance.csv'),index=False)
        fig,ax=plt.subplots(1,3,figsize=(13.6,max(4.5,.31*n+1.3)),gridspec_kw={'width_ratios':[1.3,.8,1.2]});rng=np.random.default_rng(32)
        labels_y=[]
        for i,f in enumerate(features):
            v=np.mean(signed[f],axis=0);z=np.mean(zs[f],axis=0);ax[0].scatter(v,i+rng.uniform(-.21,.21,len(v)),c=z,s=5,cmap=cmap,vmin=-2.5,vmax=2.5,alpha=.65,linewidth=0,rasterized=True)
            ax[1].barh(i,np.mean(importance[f]),height=.6,color=E.COLORS[name],alpha=.88)
            raw=x[f].to_numpy();sd=np.nanstd(raw);raw=(raw-np.nanmean(raw))/(sd if sd else 1.)
            for g,color,off in [(False,'#7b9dbb',.17),(True,'#d69b87',-.17)]:
                vals=raw[group==g];vals=vals[np.isfinite(vals)]
                if len(vals)>2 and np.std(vals)>1e-12:
                    support=np.linspace(vals.min(),vals.max(),160);density=gaussian_kde(vals)(support);density*=.15/density.max();ax[2].fill_between(support,i+off-density,i+off+density,color=color,alpha=.6,lw=.5)
                    q1,md,q3=np.quantile(vals,[.25,.5,.75]);ax[2].plot([q1,q3],[i+off]*2,lw=1,color=color);ax[2].plot(md,i+off,'|',ms=4,color='#434950')
            label=annotations.get(f,{}).get('name') or f;labels_y.append(textwrap.fill(label.replace('（','(').replace('）',')'),28))
        for i,a in enumerate(ax):
            a.set_ylim(n-.5,-.6);a.set_yticks(range(n),labels_y if i==0 else []);a.grid(axis='x',color='#eceff1',lw=.6);a.set_axisbelow(True);a.text(-.12,1.035,chr(65+i),transform=a.transAxes,fontsize=14,fontweight='bold')
        ax[0].axvline(0,color='#9ca6b1',lw=.8);ax[2].axvline(0,color='#9ca6b1',lw=.8);ax[0].set_xlabel('Mean SHAP · '+runs[0]['shap']['scale']);ax[1].set_xlabel('Mean |SHAP|');ax[2].set_xlabel('Abundance (feature-wise z-score)')
        from matplotlib.lines import Line2D
        ax[2].legend(handles=[Line2D([0],[0],color='#7b9dbb',lw=5,label=' / '.join(c for c in labels.unique() if c!=positive)),Line2D([0],[0],color='#d69b87',lw=5,label=positive)],frameon=False,ncol=2,fontsize=8,loc='lower center',bbox_to_anchor=(.5,1.01))
        fig.tight_layout(w_pad=3);save(fig,name+'_SHAP_aligned')
