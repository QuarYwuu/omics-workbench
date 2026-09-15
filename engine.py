"""General binary-classification workbench; all transformations fit on training data."""
import json,hashlib,re,traceback
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import ttest_ind
from sklearn.base import BaseEstimator,TransformerMixin
from sklearn.impute import SimpleImputer
from sklearn.decomposition import PCA
from sklearn.feature_selection import f_classif
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.svm import SVC
from sklearn.pipeline import Pipeline
from sklearn.model_selection import StratifiedKFold,StratifiedGroupKFold,train_test_split,GroupShuffleSplit
from sklearn.metrics import roc_auc_score,roc_curve,balanced_accuracy_score,recall_score,f1_score,confusion_matrix,brier_score_loss,average_precision_score
from xgboost import XGBClassifier
import joblib

MODELS=['elasticnet','linear_svm','logistic','rf','xgb']
LABELS=dict(zip(MODELS,['Elastic Net','Linear SVM','Logistic Regression','Random Forest','XGBoost']))
COLORS=dict(zip(MODELS,['#627bba','#ca9b43','#bc7871','#528a78','#9a79ad']))
DEFAULT_PREP=dict(missing_limit=.3,imputation='median',normalization='none',transform='none',scaling='standard',zero_missing=False)

def versions():
    import platform,importlib.metadata
    return {'python':platform.python_version(),**{n:importlib.metadata.version(n) for n in ['numpy','pandas','scipy','scikit-learn','xgboost','shap','matplotlib','flask']}}

def write(path,obj):
    p=Path(path);p.parent.mkdir(exist_ok=True,parents=True);tmp=p.with_suffix(p.suffix+'.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False,default=lambda x:x.item() if isinstance(x,np.generic) else list(x)),encoding='utf-8');tmp.replace(p)
def read(path,default=None):
    p=Path(path);return json.loads(p.read_text(encoding='utf-8')) if p.exists() else default
def load_table(path):
    p=Path(path)
    raw=pd.read_excel(p,header=None) if p.suffix.lower()=='.xlsx' else pd.read_csv(p,header=None,low_memory=False,encoding='utf-8-sig')
    if len(raw)<2:raise ValueError('The file is empty or contains no data rows.')
    headers=raw.iloc[0].fillna('sample').astype(str).str.strip().tolist()
    if len(set(headers))!=len(headers):raise ValueError('Duplicate column headers. Sample and feature identifiers must be unique.')
    d=raw.iloc[1:].copy();d.columns=headers;return d

def import_matrix(path,orientation='auto',target='Group',sample='sample',metadata=None,group_field='',prediction=False):
    d=load_table(path);target=target.strip();first=d.columns[0]
    mask=d[first].astype(str).str.strip().str.casefold().eq(target.casefold()) if target else np.zeros(len(d),bool)
    labelcol=next((c for c in d if c.casefold()==target.casefold()),None) if target else None
    if orientation=='auto':orientation='feature_rows' if np.any(mask) else 'sample_rows'
    labels=None;groups=None
    if orientation=='feature_rows':
        if np.sum(mask)>1:raise ValueError('The target row must be unique.')
        if np.any(mask):labels=d.loc[mask].iloc[0,1:].astype(str)
        x=d.loc[~mask].set_index(first).T
        if labels is not None:labels.index=x.index
    else:
        samplecol=next((c for c in d if c.casefold()==sample.casefold()),first)
        ids=d[samplecol].astype(str)
        if labelcol:labels=d[labelcol].copy();labels.index=ids
        drops=[samplecol]+([labelcol] if labelcol else [])
        if group_field and group_field in d:
            groups=d[group_field].astype(str);groups.index=ids;drops.append(group_field)
        x=d.drop(columns=list(set(drops)));x.index=ids
    x.index=x.index.astype(str).str.strip();x.columns=x.columns.astype(str).str.strip()
    if x.index.duplicated().any() or x.columns.duplicated().any():raise ValueError('Duplicate sample or feature identifiers.')
    if metadata:
        meta=load_table(metadata);idcol=sample if sample in meta else meta.columns[0];meta=meta.set_index(idcol);meta.index=meta.index.astype(str).str.strip()
        if meta.index.duplicated().any():raise ValueError('Duplicate sample IDs in metadata.')
        if not set(x.index)<=set(meta.index):raise ValueError('Metadata is missing samples present in the matrix.')
        if target and target in meta:labels=meta.loc[x.index,target]
        if group_field:
            if group_field not in meta:raise ValueError('The grouping field is absent from metadata.')
            groups=meta.loc[x.index,group_field]
    original=x.replace(r'^\s*$',np.nan,regex=True);x=original.apply(pd.to_numeric,errors='coerce')
    bad=original.notna()&x.isna()
    if bad.any().any():raise ValueError('Nonnumeric abundance values found. Move sample metadata to the metadata file, or specify the target/group fields.')
    x=x.replace([np.inf,-np.inf],np.nan).astype(float)
    if prediction:
        if len(x)<1 or x.shape[1]<1:raise ValueError('Prediction requires at least one sample and one numeric feature.')
    elif len(x)<4 or x.shape[1]<2:raise ValueError('At least four samples and two numeric features are required.')
    if labels is not None:
        labels=labels.reindex(x.index).astype(str).str.strip()
        if labels.isin(['','nan','None']).any():raise ValueError('Target labels are missing for one or more samples.')
    if groups is not None:
        groups=groups.reindex(x.index).astype(str).str.strip()
        if groups.isin(['','nan','None']).any():raise ValueError('Group identifiers are missing.')
    return x,labels,groups

def annotations(path):
    if not path:return {}
    d=load_table(path)
    if len(d.columns)==9 and 'feature' not in d:d.columns=['row','feature','count','mz','annotation','formula','adduct','ppm','context']
    lower={c.lower():c for c in d};f=lower.get('feature',lower.get('feature_id'))
    if not f:raise ValueError('Annotation table must contain feature or feature_id.')
    n=lower.get('annotation',lower.get('name'));mz=lower.get('mz')
    if d[f].duplicated().any():raise ValueError('Duplicate feature IDs in annotation table.')
    rows={}
    for _,r in d.iterrows():
        name=str(r[n]).strip() if n and pd.notna(r[n]) else ''
        if name in ['/','nan']:name=''
        compound=lower.get('compound_id',lower.get('kegg_id',lower.get('kegg')))
        rows[str(r[f]).strip()]={'name':name,'mz':float(r[mz]) if mz and pd.notna(r[mz]) else None,'compound_id':str(r[compound]).strip() if compound and pd.notna(r[compound]) else ''}
    return rows

def check_prep(p):
    p={**DEFAULT_PREP,**p}
    if not 0<=float(p['missing_limit'])<=1:raise ValueError('Missingness threshold must be between 0 and 1.')
    for k,opts in dict(imputation=['median','half_min'],normalization=['none','median','total'],transform=['none','log2','log1p'],scaling=['standard','pareto','none']).items():
        if p[k] not in opts:raise ValueError(f'Unsupported {k}.')
    if type(p['zero_missing']) is not bool:raise ValueError('zero_missing must be a boolean.')
    return p

class Preprocess(BaseEstimator,TransformerMixin):
    def __init__(self,settings=None):self.settings=settings
    def clean(self,X):
        a=np.asarray(X,float).copy();a[~np.isfinite(a)]=np.nan
        if self.settings.get('zero_missing',False):a[a==0]=np.nan
        return a
    def fill(self,X):return np.where(np.isnan(X),self.fill_,X)
    def normalize(self,a):
        kind=self.settings['normalization']
        if kind!='none':
            v=np.median(a,axis=1) if kind=='median' else np.sum(a,axis=1)
            if np.any(np.abs(v)<1e-12):raise ValueError('A sample has a zero normalization denominator. Use no sample normalization.')
            a=a/v[:,None]*self.reference_
        if self.settings['transform']!='none':
            if np.any(a<0):raise ValueError('Log transformation requires nonnegative input. Already logged data should not be transformed again.')
            if self.settings['transform']=='log2':a=np.log2(np.where(a>0,a,self.positive_floor_))
            else:a=np.log1p(a)
        return a
    def fit(self,X,y=None):
        self.settings=check_prep(self.settings or {});a=self.clean(X)
        with __import__('warnings').catch_warnings():
            __import__('warnings').simplefilter('ignore',RuntimeWarning)
            if self.settings['imputation']=='half_min':f=np.nanmin(np.where(a>0,a,np.nan),axis=0)/2
            else:f=np.nanmedian(a,axis=0)
            self.fill_=np.nan_to_num(f,nan=0.);positive=np.nanmin(np.where(a>0,a,np.nan),axis=0)/2
        self.positive_floor_=np.nan_to_num(positive,nan=1.)
        a=self.fill(a);kind=self.settings['normalization'];loc=np.median(a,axis=1) if kind=='median' else np.sum(a,axis=1)
        self.reference_=float(np.median(loc)) if kind!='none' else 1.
        a=self.normalize(a);self.mean_=a.mean(axis=0);sd=a.std(axis=0)
        self.scale_=np.where(sd>1e-12,np.sqrt(sd) if self.settings['scaling']=='pareto' else sd,1.)
        return self
    def transform(self,X):
        a=self.normalize(self.fill(self.clean(X)))
        return a if self.settings['scaling']=='none' else (a-self.mean_)/self.scale_

def qc(x,p):
    a=x.replace(0,np.nan) if p['zero_missing'] else x
    stats=pd.DataFrame({'feature':x.columns,'missing':a.isna().mean(),'variance':a.var(ddof=0),'mean':a.mean(),'zero_rate':x.eq(0).mean()}).reset_index(drop=True)
    stats['eligible']=(stats.missing<=p['missing_limit'])&(a.nunique(dropna=True).to_numpy()>1)
    return stats.replace([np.inf,-np.inf],np.nan).fillna(0.)

def model(name,seed,budget='standard'):
    trees={'test':12,'quick':80,'standard':200}[budget]
    if name=='elasticnet':return LogisticRegression(C=1.,penalty='elasticnet',l1_ratio=.5,solver='saga',max_iter=5000,class_weight='balanced',random_state=seed)
    if name=='linear_svm':return SVC(C=1.,kernel='linear',probability=True,class_weight='balanced',random_state=seed)
    if name=='logistic':return LogisticRegression(C=1.,max_iter=3000,class_weight='balanced',random_state=seed)
    if name=='rf':return RandomForestClassifier(n_estimators=trees,min_samples_leaf=2,class_weight='balanced_subsample',random_state=seed,n_jobs=2)
    if name=='xgb':return XGBClassifier(n_estimators=trees,max_depth=3,learning_rate=.05,subsample=.8,colsample_bytree=.8,eval_metric='logloss',random_state=seed,n_jobs=2)
    raise ValueError('Unsupported model.')

def binary(labels,positive):
    if labels is None or len(labels.unique())!=2:raise ValueError('Predictive modeling currently requires two target classes. Unlabeled and multiclass data can be explored.')
    if positive not in set(labels):raise ValueError('Choose the positive class from the target labels.')
    y=labels.eq(positive).astype(int).to_numpy()
    if np.bincount(y).min()<5:raise ValueError('At least five samples per class are required for model evaluation.')
    return y

def split(y,seed,test=.2,groups=None):
    if groups is None:tr,te=train_test_split(np.arange(len(y)),test_size=test,stratify=y,random_state=seed)
    else:
        tr,te=next(GroupShuffleSplit(n_splits=1,test_size=test,random_state=seed).split(np.zeros(len(y)),y,groups))
        if set(np.asarray(groups)[tr])&set(np.asarray(groups)[te]):raise RuntimeError('Group overlap.')
    if len(set(y[tr]))<2 or len(set(y[te]))<2:raise ValueError('A split has only one class. More groups/samples or a different seed are needed.')
    return tr,te

def folds(y,seed,k=3,groups=None):
    k=min(k,int(np.bincount(y).min()))
    if groups is not None:k=min(k,len(set(groups)))
    if k<2:raise ValueError('Insufficient training samples/groups for cross-validation.')
    splitter=StratifiedKFold(k,shuffle=True,random_state=seed) if groups is None else StratifiedGroupKFold(k,shuffle=True,random_state=seed)
    result=list(splitter.split(np.zeros(len(y)),y,groups))
    for a,b in result:
        if len(set(y[a]))<2 or len(set(y[b]))<2:raise ValueError('A validation fold has only one class. Reduce folds or revise the grouping design.')
    return result

def rank_candidates(x,y,p,limit,forced=(),excluded=()):
    eligible=qc(x,p);available=eligible[eligible.eligible].feature.tolist();available=[f for f in available if f not in excluded]
    if not set(forced)<=set(available):raise ValueError('A forced feature fails training-set quality filters. Review preprocessing or the forced list.')
    if len(available)<2:raise ValueError('Fewer than two eligible features remain.')
    a=Preprocess(p).fit_transform(x[available])
    with __import__('warnings').catch_warnings():
        __import__('warnings').simplefilter('ignore');scores,_=f_classif(a,y)
    order=np.argsort(-np.nan_to_num(scores,nan=0.),kind='stable');ranked=[available[i] for i in order]
    return list(forced)+[f for f in ranked if f not in forced][:max(0,limit-len(forced))]

def ga_search(x,y,name,seed,prep,options,forced=(),excluded=(),groups=None,check=lambda:None):
    pool=rank_candidates(x,y,prep,options['candidate_limit'],forced,excluded);n=len(pool);forced=set(forced);required={i for i,f in enumerate(pool) if f in forced}
    lo=max(options['min_features'],len(required));hi=min(options['max_features'],n)
    if lo>hi:raise ValueError('The forced list or minimum subset size exceeds the available search budget.')
    rng=np.random.default_rng(seed);cv=folds(y,seed,options['folds'],groups);cache={}
    # Each candidate subset is transformed within its training fold.
    def evaluate(key):
        check()
        if key not in cache:
            fs=[pool[i] for i in key];auc=[]
            for i,(a,b) in enumerate(cv):
                pipe=Pipeline([('preprocess',Preprocess(prep)),('model',model(name,seed+i,options['budget']))]);pipe.fit(x.iloc[a][fs],y[a]);auc.append(roc_auc_score(y[b],pipe.predict_proba(x.iloc[b][fs])[:,1]))
            # No manuscript-specific weighting. Maximize mean CV AUC; prefer smaller subsets on ties.
            cache[key]=(float(np.mean(auc)),float(np.std(auc,ddof=1)))
        return cache[key]
    def repair(ids):
        ids=set(ids)|required;removable=sorted(ids-required)
        if len(ids)>hi:ids-=set(rng.choice(removable,len(ids)-hi,replace=False).tolist())
        if len(ids)<lo:ids|=set(rng.choice(sorted(set(range(n))-ids),lo-len(ids),replace=False).tolist())
        return tuple(sorted(ids))
    population=[repair(range(lo))]+[repair(rng.choice(n,int(rng.integers(lo,hi+1)),replace=False)) for _ in range(options['population']-1)]
    best=None;history=[]
    for generation in range(options['generations']):
        ordered=sorted(population,key=lambda k:(-evaluate(k)[0],len(k),k))
        if best is None or (-evaluate(ordered[0])[0],len(ordered[0]),ordered[0])<(-evaluate(best)[0],len(best),best):best=ordered[0]
        history.append(dict(generation=generation+1,auc=evaluate(best)[0],sd=evaluate(best)[1],features=len(best),evaluated=len(cache)))
        children=ordered[:2]
        while len(children)<options['population']:
            def parent():return ordered[min(rng.choice(len(ordered),min(3,len(ordered)),replace=False))]
            mask=np.zeros(n,bool);mask[list(parent())]=True;other=np.zeros(n,bool);other[list(parent())]=True
            if rng.random()<.8:
                take=rng.random(n)<.5;mask[take]=other[take]
            mask^=rng.random(n)<.02;children.append(repair(np.flatnonzero(mask)))
        population=children
    return [pool[i] for i in best],history,{'cv_auc':evaluate(best)[0],'evaluated_subsets':len(cache),'candidates':len(pool)}

def summarize_frequency(runs,features):
    complete=[r for r in runs if r['status']=='completed'];denom={m:sum(r['model']==m for r in complete) for m in MODELS};lookup={f:{m:{'count':0,'forced':0,'total':denom[m]} for m in MODELS} for f in features}
    for r in complete:
        forced=set(r.get('forced',[]))
        for f in set(r['features']):
            if f in lookup:lookup[f][r['model']]['forced' if f in forced else 'count']+=1
    return lookup,denom

def metric(y,score,t):
    pred=score>=t;tn,fp,fn,tp=confusion_matrix(y,pred,labels=[0,1]).ravel()
    return {'AUC':float(roc_auc_score(y,score)),'Balanced accuracy':float(balanced_accuracy_score(y,pred)),'Specificity':float(tn/(tn+fp)),'Recall':float(recall_score(y,pred,zero_division=0)),'F1':float(f1_score(y,pred,zero_division=0)),'Average precision':float(average_precision_score(y,score)),'Brier score':float(brier_score_loss(y,score))}

def train_run(x,y,features,name,seed,prep,options,groups=None,check=lambda:None):
    tr,te=split(y,seed,options['test_size'],groups);xt=x.iloc[tr];yt=y[tr];gt=np.asarray(groups)[tr] if groups is not None else None
    strategy=options['strategy'];count=options['feature_count']
    def select(a,b,s,g=None):
        if strategy=='fixed':return list(features)
        if strategy=='anova':return rank_candidates(a,b,prep,count)
        fs,_,_=ga_search(a,b,name,s,prep,options,groups=g,check=check);return fs
    cv=folds(yt,seed,options['folds'],gt);oof=np.zeros(len(yt));fold_features=[]
    for k,(a,b) in enumerate(cv):
        check();fs=select(xt.iloc[a],yt[a],seed+k,np.asarray(gt)[a] if gt is not None else None);fold_features.append(fs)
        pipe=Pipeline([('preprocess',Preprocess(prep)),('model',model(name,seed+k,options['budget']))]);pipe.fit(xt.iloc[a][fs],yt[a]);oof[b]=pipe.predict_proba(xt.iloc[b][fs])[:,1]
    fs=select(xt,yt,seed,gt);pipe=Pipeline([('preprocess',Preprocess(prep)),('model',model(name,seed,options['budget']))]);pipe.fit(xt[fs],yt);score=pipe.predict_proba(x.iloc[te][fs])[:,1]
    fpr,tpr,threshold=roc_curve(yt,oof);valid=np.isfinite(threshold);t=float(threshold[np.flatnonzero(valid)[np.argmax((tpr-fpr)[valid])]])
    return dict(model=name,seed=seed,features=fs,threshold=t,metrics=metric(y[te],score,t),oof_metrics=metric(yt,oof,t),fold_features=fold_features,
                train_samples=x.index[tr].tolist(),test_samples=x.index[te].tolist()),pipe,pd.DataFrame({'sample':x.index[te],'y_true':y[te],'score':score,'threshold':t}),tr

def explain(pipe,x,xtrain):
    a=pipe.named_steps['preprocess'].transform(x);bg=pipe.named_steps['preprocess'].transform(xtrain);clf=pipe.named_steps['model']
    if hasattr(clf,'coef_'):
        coef=np.ravel(clf.coef_);values=(a-bg.mean(axis=0))*coef;base=float(clf.intercept_[0]+bg.mean(axis=0)@coef);output=clf.decision_function(a);scale='decision margin' if isinstance(clf,SVC) else 'log-odds'
    elif isinstance(clf,XGBClassifier):
        import xgboost as xgb
        v=clf.get_booster().predict(xgb.DMatrix(a),pred_contribs=True);values=v[:,:-1];base=v[:,-1];output=clf.get_booster().predict(xgb.DMatrix(a),output_margin=True);scale='log-odds'
    else:
        import shap
        e=shap.TreeExplainer(clf);v=e.shap_values(a);values=v[1] if isinstance(v,list) else v[:,:,1];base=e.expected_value[1];output=clf.predict_proba(a)[:,1];scale='probability'
    error=float(np.max(np.abs(values.sum(axis=1)+base-output)))
    if error>1e-4:raise ValueError('SHAP additivity check failed.')
    return values,a,{'scale':scale,'additivity_error':error}
