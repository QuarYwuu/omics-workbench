import os,io,json,threading,time,uuid,zipfile,shutil,traceback
from pathlib import Path
from functools import lru_cache
import numpy as np
import pandas as pd
import joblib
from flask import Flask,request,jsonify,render_template,send_file,abort
import engine as E

ROOT=Path(__file__).resolve().parent;WORK=Path(os.environ.get('OMICS_WORKSPACE',str(ROOT/'workspace'))).resolve();WORK.mkdir(parents=True,exist_ok=True)
app=Flask(__name__);app.config['MAX_CONTENT_LENGTH']=250*1024*1024
THREADS={};CANCEL={};LOCK=threading.RLock()
def ident():return uuid.uuid4().hex[:12]
def project(pid):
    if len(pid)!=12 or not all(c in '0123456789abcdef' for c in pid):abort(404)
    p=WORK/pid
    if not (p/'project.json').exists():abort(404)
    return p
def meta(p):return E.read(p/'project.json')
@lru_cache(maxsize=3)
def matrix(path):return pd.read_pickle(Path(path)/'matrix.pkl')
def inputs(p):return matrix(str(p))
def jobdir(p,jid):
    if len(jid)!=12 or not all(c in '0123456789abcdef' for c in jid):abort(404)
    q=p/'jobs'/jid
    if not q.exists():abort(404)
    return q
def jobstate(q):
    j=E.read(q/'job.json')
    if j['status']=='running' and q.name not in THREADS:j.update(status='interrupted',message='The server stopped. Completed runs are retained.')
    return j
def jobs(p):return [jobstate(q) for q in sorted((p/'jobs').glob('*'),key=lambda q:q.stat().st_mtime,reverse=True) if (q/'job.json').exists()]
def current_job(p,jid=''):
    if jid:return jobstate(jobdir(p,jid))
    return next((j for j in jobs(p) if j['kind']=='selection'),None)
def features(p,jid=''):
    m=meta(p);x,labels,groups=inputs(p);stats=E.qc(x,m['preprocessing']);job=current_job(p,jid);runs=job.get('runs',[]) if job else []
    frequency,denom=E.summarize_frequency(runs,x.columns);decisions=m.get('decisions',{});annotation=m['annotations']
    rows=[]
    for r in stats.to_dict('records'):
        f=r['feature'];freq=frequency[f];total=sum(v['count'] for v in freq.values());n=sum(denom.values())
        rows.append({**r,'name':annotation.get(f,{}).get('name',''),'mz':annotation.get(f,{}).get('mz'),
                     'decision':decisions.get(f,'auto'),'frequency':freq,'total':total,'denominator':n,'rate':total/n if n else None})
    return rows,denom,job
def filter_rows(rows,args):
    search=str(args.get('search','')).strip().lower();minimum=float(args.get('min_rate',0));minmodels=int(args.get('min_models',0));model=args.get('frequency_model','all');only=args.get('eligible','false')=='true'
    if model not in ['all',*E.MODELS]:raise ValueError('Unknown model filter.')
    out=[]
    for r in rows:
        if search and search not in (r['feature']+' '+r['name']).lower():continue
        if only and not r['eligible']:continue
        rates={m:(f['count']/f['total'] if f['total'] else None) for m,f in r['frequency'].items()}
        if minimum>0:
            if model=='all':
                if r['rate'] is None or r['rate']<minimum:continue
            elif rates[model] is None or rates[model]<minimum:continue
        if minmodels and sum(v is not None and v>=float(args.get('model_rate',.6)) for v in rates.values())<minmodels:continue
        out.append(r)
    key=args.get('sort','total');key=key if key in ['total','variance','missing','feature','name'] else 'total'
    out.sort(key=lambda r:(r[key],r['feature']),reverse=key not in ['missing','feature','name']);return out

@app.errorhandler(ValueError)
def invalid(e):return jsonify(error=str(e)),400
@app.errorhandler(413)
def too_large(e):return jsonify(error='Upload limit: 250 MB.'),413
@app.before_request
def origin():
    if request.method=='POST' and request.headers.get('Origin') and request.headers['Origin']!=request.host_url.rstrip('/'):
        return jsonify(error='Requests must originate from this workbench.'),403
@app.get('/api/health')
def health():return jsonify(application='omics-workbench',status='ok')
@app.get('/')
def index():return render_template('index.html')
@app.get('/api/projects')
def listing():return jsonify([{'id':p.name,**meta(p)} for p in sorted(WORK.glob('*'),key=lambda p:p.stat().st_mtime,reverse=True) if (p/'project.json').exists()])

@app.post('/api/projects')
def create():
    pid=ident();p=WORK/pid;p.mkdir();(p/'jobs').mkdir();example=request.form.get('example')=='true';paths={}
    if example:
        for key,name in [('matrix','matrix.csv'),('annotations','annotations.csv')]:shutil.copy2(ROOT/'example'/name,p/name);paths[key]=p/name
    for key in ['matrix','annotations','metadata']:
        f=request.files.get(key)
        if f and f.filename:
            suffix=Path(f.filename).suffix.lower()
            if suffix not in ['.csv','.xlsx']:raise ValueError('Use CSV or XLSX files.')
            target=p/(key+suffix);f.save(target);paths[key]=target
    if 'matrix' not in paths:raise ValueError('Upload a feature matrix or load the example dataset.')
    x,labels,groups=E.import_matrix(paths['matrix'],request.form.get('orientation','auto'),request.form.get('target','Group'),request.form.get('sample','sample'),paths.get('metadata'),request.form.get('group_field',''))
    annotation=E.annotations(paths.get('annotations'));pd.to_pickle((x,labels,groups),p/'matrix.pkl')
    m={'id':pid,'name':request.form.get('name','').strip() or ('Synthetic demonstration dataset' if example else Path(paths['matrix']).stem),
       'created':time.time(),'samples':len(x),'feature_count':x.shape[1],'classes':labels.value_counts().to_dict() if labels is not None else {},
       'has_groups':groups is not None,'group_count':len(set(groups)) if groups is not None else 0,'annotations':annotation,'preprocessing':E.DEFAULT_PREP,'revision':0,
       'decisions':{},'sets':[],'example':example,'sha256':__import__('hashlib').sha256(paths['matrix'].read_bytes()).hexdigest(),
       'input_schema':{'orientation':request.form.get('orientation','auto'),'target':request.form.get('target','Group'),'sample':request.form.get('sample','sample'),'group_field':request.form.get('group_field',''),'files':{k:v.name for k,v in paths.items()}},'software':E.versions()}
    E.write(p/'project.json',m)
    if example:
        for source in E.read(ROOT/'example'/'selection_history.json',[]):
            jid=ident();q=p/'jobs'/jid;q.mkdir();E.write(q/'job.json',{**source,'id':jid,'kind':'selection','status':'completed','origin':'imported','revision':0,'created':time.time(),'progress':100,'message':'Imported final GA subsets; frequencies calculated from original run records.'})
    return jsonify(id=pid),201

@app.get('/api/projects/<pid>')
def get_project(pid):
    p=project(pid);m=meta(p);x,_,_=inputs(p);qc=E.qc(x,m['preprocessing']);return jsonify(project={k:v for k,v in m.items() if k!='annotations'},jobs=jobs(p),quality={'eligible':int(qc.eligible.sum()),'missing_rate':float(qc.missing.mean()),'constant':int((qc.variance==0).sum()),'annotated':sum(bool(v['name']) for v in m['annotations'].values())})

@app.post('/api/projects/<pid>/preprocessing')
def preprocessing(pid):
    p=project(pid);settings=E.check_prep(request.json);x,_,_=inputs(p);q=E.qc(x,settings);fs=q[q.eligible].feature.tolist()
    if len(fs)<2:raise ValueError('Fewer than two features pass these filters.')
    E.Preprocess(settings).fit_transform(x[fs])
    with LOCK:
        m=meta(p)
        if m['preprocessing']!=settings:m['revision']+=1
        m['preprocessing']=settings;E.write(p/'project.json',m)
    return jsonify(ok=True,eligible=len(fs),revision=m['revision'])

@app.get('/api/projects/<pid>/explore')
def explore(pid):
    p=project(pid);m=meta(p);x,labels,groups=inputs(p);q=E.qc(x,m['preprocessing']);fs=q[q.eligible].sort_values('variance',ascending=False).head(500).feature.tolist()
    if len(fs)<2:raise ValueError('Not enough eligible features.')
    a=E.Preprocess(m['preprocessing']).fit_transform(x[fs]);pca=E.PCA(2,svd_solver='randomized',random_state=42).fit(a);coords=pca.transform(a)
    rng=np.random.default_rng(42);raw=x[fs].to_numpy().ravel();raw=raw[np.isfinite(raw)];after=a.ravel();raw=raw[rng.choice(len(raw),min(4000,len(raw)),replace=False)];after=after[rng.choice(len(after),min(4000,len(after)),replace=False)]
    return jsonify(samples=x.index.tolist(),labels=labels.tolist() if labels is not None else ['All samples']*len(x),pc1=coords[:,0].tolist(),pc2=coords[:,1].tolist(),variance=pca.explained_variance_ratio_.tolist(),raw=raw.tolist(),processed=after.tolist(),missing=q.missing.tolist(),scope=f'Descriptive PCA of {len(fs)} eligible features with highest variance; not predictive validation.')

@app.get('/api/projects/<pid>/features')
def get_features(pid):
    p=project(pid);rows,denom,j=features(p,request.args.get('job',''));rows=filter_rows(rows,request.args);page=max(1,int(request.args.get('page',1)));size=min(100,max(1,int(request.args.get('size',12))))
    return jsonify(rows=rows[(page-1)*size:page*size],total=len(rows),page=page,size=size,denominators=denom,job=j,heatmap=rows[:20])

@app.get('/api/projects/<pid>/features/<feature>')
def detail(pid,feature):
    p=project(pid);x,l,_=inputs(p)
    if feature not in x:abort(404)
    j=current_job(p,request.args.get('job',''));runs=[]
    for r in (j.get('runs',[]) if j else []):
        selected=feature in r.get('features',[]);forced=feature in r.get('forced',[])
        runs.append({'model':r['model'],'seed':r['seed'],'status':r['status'],'selected':selected,'forced':forced,'message':r.get('error','')})
    return jsonify(feature=feature,runs=runs,values=[None if pd.isna(v) else float(v) for v in x[feature]],labels=l.tolist() if l is not None else ['All samples']*len(x))

@app.post('/api/projects/<pid>/decisions')
def decisions(pid):
    p=project(pid);x,_,_=inputs(p);d=request.json
    if not set(d)<=set(x):raise ValueError('Unknown feature IDs.')
    if not set(d.values())<=set(['include','exclude','auto']):raise ValueError('Invalid feature decision.')
    with LOCK:m=meta(p);m['decisions'].update(d);E.write(p/'project.json',m)
    return jsonify(ok=True)

@app.post('/api/projects/<pid>/auto-select')
def auto_select(pid):
    p=project(pid);opts=request.json;rows,_,j=features(p,opts.get('job',''));rows=filter_rows(rows,opts);m=meta(p);forced=[f for f,v in m['decisions'].items() if v=='include'];excluded={f for f,v in m['decisions'].items() if v=='exclude'}
    count=int(opts.get('count',15))
    if not 1<=count<=5000:raise ValueError('Choose between 1 and 5,000 features.')
    if len(forced)>count:raise ValueError('The number of forced features exceeds the target count.')
    ranked=[r['feature'] for r in rows if r['eligible'] and r['feature'] not in excluded and r['feature'] not in forced]
    if not j and opts.get('sort','total')=='total':raise ValueError('Run or import GA first, or sort by variance for a label-free shortlist.')
    return jsonify(features=forced+ranked[:count-len(forced)],available=len(ranked)+len(forced))

@app.post('/api/projects/<pid>/sets')
def save_set(pid):
    p=project(pid);x,_,_=inputs(p);d=request.json;fs=list(dict.fromkeys(d.get('features',[])))
    if not fs or not set(fs)<=set(x):raise ValueError('Select at least one valid feature.')
    name=d.get('name','').strip()
    if not name:raise ValueError('Give this feature set a name.')
    with LOCK:
        m=meta(p);excluded={f for f,v in m['decisions'].items() if v=='exclude'}
        if excluded&set(fs):raise ValueError('The feature set contains excluded features.')
        q=E.qc(x,m['preprocessing']);eligible=set(q[q.eligible].feature)
        if not set(fs)<=eligible:raise ValueError('Some selected features do not pass current quality filters.')
        item={'id':ident(),'name':name,'features':fs,'created':time.time(),'revision':m['revision'],'source':d.get('source','manual'),'selection_job':d.get('selection_job',''),'decisions':m['decisions'].copy()}
        m['sets'].append(item);E.write(p/'project.json',m)
    return jsonify(item),201

@app.post('/api/projects/<pid>/resolve-features')
def resolve_features(pid):
    p=project(pid);x,_,_=inputs(p);fs=list(dict.fromkeys(request.json.get('features',[])));m=meta(p)
    unknown=sorted(set(fs)-set(x))
    if unknown:raise ValueError('Unknown feature IDs: '+', '.join(unknown[:20]))
    q=E.qc(x,m['preprocessing']);eligible=set(q[q.eligible].feature);excluded={f for f,v in m['decisions'].items() if v=='exclude'}
    invalid=set(fs)-eligible | (set(fs)&excluded)
    if invalid:raise ValueError('Excluded or quality-filtered features: '+', '.join(sorted(invalid)[:20]))
    return jsonify(features=fs)

@app.post('/api/projects/<pid>/enrichment')
def enrich(pid):
    p=project(pid);m=meta(p);setid=request.form.get('set_id');chosen=next((s for s in m['sets'] if s['id']==setid),None)
    if not chosen:raise ValueError('Choose a saved feature set for enrichment.')
    jid=ident();q=p/'jobs'/jid;q.mkdir();files={}
    for key in ['background','custom']:
        f=request.files.get(key)
        if f and f.filename:
            if Path(f.filename).suffix.lower()!='.csv':raise ValueError('Background and custom libraries must be CSV.')
            f.save(q/(key+'.csv'));files[key]=q/(key+'.csv')
    from pathways import run
    result,rows=run(chosen['features'],m['annotations'],q,**files)
    j={'id':jid,'kind':'enrichment','name':'Enrichment · '+chosen['name'],'status':'completed','origin':'computed','revision':m['revision'],'created':time.time(),'progress':100,'message':'Enrichment completed','runs':[],'set':chosen,'result':result,'rows':rows};E.write(q/'job.json',j)
    return jsonify(j)

def options(data,kind):
    d={'models':['linear_svm','rf','xgb'],'seeds':[42,110,220],'positive':'','candidate_limit':60,'min_features':5,'max_features':15,'population':10,'generations':5,'folds':3,'budget':'quick','test_size':.2,'strategy':'fixed','feature_count':15,**data}
    if isinstance(d['seeds'],str):d['seeds']=[int(s.strip()) for s in d['seeds'].split(',') if s.strip()]
    if not d['seeds'] or len(set(d['seeds']))!=len(d['seeds']) or any(type(s)!=int or not 0<=s<2**31-1000 for s in d['seeds']):raise ValueError('Use unique nonnegative integer seeds.')
    if not d['models'] or not set(d['models'])<=set(E.MODELS) or len(set(d['models']))!=len(d['models']):raise ValueError('Select valid, nonduplicate models.')
    for k,lo,hi in [('candidate_limit',2,2000),('min_features',2,500),('max_features',2,500),('population',4,100),('generations',1,200),('folds',2,10),('feature_count',1,5000)]:
        if type(d[k])!=int or not lo<=d[k]<=hi:raise ValueError(f'{k}: use an integer from {lo} to {hi}.')
    if d['min_features']>d['max_features']:raise ValueError('Minimum features cannot exceed maximum features.')
    if d['budget'] not in ['test','quick','standard']:raise ValueError('Invalid compute budget.')
    if d['strategy'] not in ['fixed','anova','ga']:raise ValueError('Invalid feature-selection strategy.')
    if not .1<=float(d['test_size'])<=.4:raise ValueError('Test proportion must be 0.1–0.4.')
    if len(d['seeds'])>100:raise ValueError('Maximum 100 repeated runs per model.')
    return d

def launch(p,kind,opts):
    m=meta(p);x,labels,groups=inputs(p);y=E.binary(labels,opts['positive']);chosen=None
    if kind=='training' and opts['strategy']=='fixed':
        chosen=next((s for s in m['sets'] if s['id']==opts.get('set_id')),None)
        if not chosen:raise ValueError('Save and choose a feature set first.')
        if chosen['revision']!=m['revision']:raise ValueError('Preprocessing changed after this feature set was saved. Review it and save a new version.')
    with LOCK:
        if any(t.is_alive() for t in THREADS.values()):raise ValueError('Another job is running. Wait for it to finish or stop it first.')
        jid=ident();q=p/'jobs'/jid;q.mkdir();job={'id':jid,'kind':kind,'name':opts.get('name') or ('GA search' if kind=='selection' else (chosen['name'] if chosen else 'Fold-local selection')),
          'status':'running','progress':0,'message':'Preparing analysis','created':time.time(),'revision':m['revision'],'preprocessing':m['preprocessing'],'options':opts,'runs':[],
          'set':chosen,'origin':'computed','decisions':m['decisions'].copy(),'software':E.versions()};E.write(q/'job.json',job);event=threading.Event();CANCEL[jid]=event
        def worker():
            def check():
                if event.is_set():raise InterruptedError('Stopped by user; completed runs retained.')
            try:
                total=len(opts['models'])*len(opts['seeds']);forced=[f for f,v in m['decisions'].items() if v=='include'];excluded=[f for f,v in m['decisions'].items() if v=='exclude']
                for name in opts['models']:
                    for seed in opts['seeds']:
                        check();job['message']=f'{E.LABELS[name]} · seed {seed}';E.write(q/'job.json',job);dest=q/f'{name}_{seed}';dest.mkdir()
                        try:
                            if kind=='selection':
                                tr,te=E.split(y,seed,opts['test_size'],groups);fs,history,stats=E.ga_search(x.iloc[tr],y[tr],name,seed,m['preprocessing'],opts,forced,excluded,np.asarray(groups)[tr] if groups is not None else None,check)
                                r={'model':name,'seed':seed,'status':'completed','features':fs,'forced':forced,'train_samples':x.index[tr].tolist(),'test_samples':x.index[te].tolist(),**stats};pd.DataFrame(history).to_csv(dest/'evolution.csv',index=False)
                            else:
                                fs=chosen['features'] if chosen else []
                                r,pipe,pred,tr=E.train_run(x,y,fs,name,seed,m['preprocessing'],opts,groups,check);r['status']='completed';joblib.dump({'pipeline':pipe,'features':r['features'],'threshold':r['threshold'],'positive':opts['positive'],'negative':next(c for c in labels.unique() if c!=opts['positive'])},dest/'model.joblib');pred.to_csv(dest/'predictions.csv',index=False)
                                phi,z,sm=E.explain(pipe,x[r['features']],x.iloc[tr][r['features']]);np.savez_compressed(dest/'shap.npz',values=phi,z=z,features=np.asarray(r['features'],str));r['shap']=sm
                            E.write(dest/'run.json',r)
                        except InterruptedError:raise
                        except Exception as error:
                            r={'model':name,'seed':seed,'status':'failed','features':[],'forced':[],'error':str(error)};E.write(dest/'run.json',r);(dest/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
                        job['runs'].append(r);job['progress']=round(90*len(job['runs'])/total);E.write(q/'job.json',job)
                if not any(r['status']=='completed' for r in job['runs']):raise ValueError('All model runs failed. Open run details for the recorded errors.')
                check();job['message']='Exporting figures and reproducible methods';job['progress']=94;E.write(q/'job.json',job)
                if kind=='training':
                    from figures import training_figures
                    training_figures(q,job,x,labels,m['annotations'])
                from reports import export_methods
                export_methods(q,job,m)
                job['status']='completed' if all(r['status']=='completed' for r in job['runs']) else 'partial';job['message']='Analysis complete' if job['status']=='completed' else 'Completed with failed runs; denominators include successful runs only.';job['progress']=100
            except InterruptedError as e:job.update(status='cancelled',message=str(e))
            except Exception as e:job.update(status='failed',message=str(e));(q/'error.txt').write_text(traceback.format_exc(),encoding='utf-8')
            finally:E.write(q/'job.json',job)
        t=threading.Thread(target=worker,daemon=True);THREADS[jid]=t;t.start()
    return jid

@app.post('/api/projects/<pid>/jobs')
def start_job(pid):
    data=request.json;kind=data.pop('kind','selection')
    if kind not in ['selection','training']:raise ValueError('Unknown job kind.')
    return jsonify(id=launch(project(pid),kind,options(data,kind))),202
@app.post('/api/projects/<pid>/jobs/<jid>/cancel')
def cancel_job(pid,jid):
    jobdir(project(pid),jid)
    if jid in CANCEL:CANCEL[jid].set()
    return jsonify(ok=True)

@app.get('/api/projects/<pid>/training/<jid>')
def training_result(pid,jid):
    q=jobdir(project(pid),jid);j=jobstate(q);records=[];roc=[]
    for r in j.get('runs',[]):
        if r['status']!='completed':continue
        for k,v in r['metrics'].items():records.append({'model':r['model'],'metric':k,'value':v,'seed':r['seed']})
        d=pd.read_csv(q/f"{r['model']}_{r['seed']}"/'predictions.csv');f,t,_=E.roc_curve(d.y_true,d.score);roc.append({'model':r['model'],'seed':r['seed'],'fpr':f.tolist(),'tpr':t.tolist(),'auc':r['metrics']['AUC']})
    return jsonify(job=j,metrics=records,roc=roc,figures=[p.name for p in (q/'figures').glob('*.png')])

@app.get('/api/projects/<pid>/jobs/<jid>/files/<path:name>')
def files(pid,jid,name):
    base=jobdir(project(pid),jid).resolve();p=(base/name).resolve()
    if not p.is_relative_to(base) or not p.is_file():abort(404)
    return send_file(p,as_attachment=request.args.get('download')=='1')

@app.get('/api/projects/<pid>/export')
def export(pid):
    p=project(pid)
    if any(j['status']=='running' for j in jobs(p)):raise ValueError('Stop or finish running jobs before exporting a consistent snapshot.')
    rows,_,_=features(p,request.args.get('job',''));flat=[]
    for r in rows:
        flat.append({'feature':r['feature'],'annotation':r['name'],'total_selected':r['total'],'total_completed_runs':r['denominator'],**{m+'_'+k:v for m,f in r['frequency'].items() for k,v in f.items()}})
    pd.DataFrame(flat).to_csv(p/'selection_frequency.csv',index=False);buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
        for f in p.rglob('*'):
            if f.is_file() and f.suffix!='.pkl':z.write(f,f.relative_to(p))
        for f in [ROOT/'engine.py',ROOT/'reproduce.py',ROOT/'requirements.txt']:z.write(f,'code/'+f.name)
    buf.seek(0);return send_file(buf,mimetype='application/zip',as_attachment=True,download_name='omics_project_'+pid+'.zip')

@app.post('/api/projects/<pid>/training/<jid>/predict')
def predict(pid,jid):
    q=jobdir(project(pid),jid);j=jobstate(q);name=request.form.get('model','');f=request.files.get('matrix')
    if not f or name not in E.MODELS:raise ValueError('Choose a model and a prediction matrix.')
    suffix=Path(f.filename).suffix.lower()
    if suffix not in ['.csv','.xlsx']:raise ValueError('Use CSV or XLSX.')
    p=q/('prediction_'+ident()+suffix);f.save(p);x,_,_=E.import_matrix(p,target='',orientation='sample_rows',prediction=True);rows=[]
    for r in j['runs']:
        if r['model']!=name or r['status']!='completed':continue
        b=joblib.load(q/f"{name}_{r['seed']}"/'model.joblib')
        if not set(b['features'])<=set(x):raise ValueError('Prediction data is missing required features: '+', '.join(sorted(set(b['features'])-set(x))))
        scores=b['pipeline'].predict_proba(x[b['features']])[:,1]
        for sample,s in zip(x.index,scores):rows.append({'sample':sample,'model':name,'seed':r['seed'],'probability':float(s),'threshold':b['threshold'],'prediction':b['positive'] if s>=b['threshold'] else b['negative']})
    if not rows:raise ValueError('No completed model runs available.')
    return send_file(io.BytesIO(pd.DataFrame(rows).to_csv(index=False).encode('utf-8-sig')),as_attachment=True,download_name='predictions.csv',mimetype='text/csv')

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8767);args=p.parse_args();app.run(host='127.0.0.1',port=args.port,debug=False,use_reloader=False)
