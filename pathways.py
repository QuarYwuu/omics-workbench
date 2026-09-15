"""Audited compound-set over-representation; no invented topology impact."""
import re,unicodedata,json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.stats import hypergeom
import engine as E
ROOT=Path(__file__).resolve().parent
def normal(s):
    return re.sub(r'[^a-z0-9]','',unicodedata.normalize('NFKC',str(s)).lower().replace('α','alpha').replace('β','beta').replace('γ','gamma'))
def run(features,annotations,out,background=None,custom=None):
    out=Path(out);out.mkdir(parents=True,exist_ok=True);synonyms={}
    for line in ((ROOT/'resources'/'compound_names.tsv').read_text(encoding='utf-8').splitlines() if (ROOT/'resources'/'compound_names.tsv').exists() else []):
        cid,names=line.split('\t',1)
        for name in names.split(';'):synonyms.setdefault(normal(name),set()).add(cid.replace('cpd:',''))
    alias={'Tetrahydrocortisol（THF）':'Tetrahydrocortisol','Tetrahydrocortisol(THF)':'Tetrahydrocortisol','Taurochenodesoxycholic acid':'Taurochenodeoxycholic acid'}
    if custom:
        d=pd.read_csv(custom,dtype=str)
        if not {'pathway','compound_id'}<=set(d):raise ValueError('Custom sets need pathway and compound_id columns.')
        library=[{'id':name,'name':name,'compounds':sorted(set(g.compound_id.dropna().str.strip()))} for name,g in d.groupby('pathway')];label='User-supplied compound sets'
    else:
        raise ValueError('Upload a custom pathway CSV with pathway and compound_id columns. External reference databases are not bundled.')
    members=set().union(*(set(p['compounds']) for p in library));rows=[]
    for f in features:
        a=annotations.get(f,{});name=a.get('name','');provided=a.get('compound_id','')
        ids=[provided] if provided else sorted(synonyms.get(normal(alias.get(name,name)),set())) if name else []
        rows.append({'feature':f,'annotation':name,'compound_id':ids[0] if len(ids)==1 else '', 'candidates':';'.join(ids),
                     'mapping':'supplied ID' if provided else 'exact synonym' if len(ids)==1 else 'ambiguous' if ids else 'unmapped'})
    audit=pd.DataFrame(rows);mapped=set(audit.compound_id)-{''};universe=members
    if background:
        b=pd.read_csv(background,dtype=str)
        if 'compound_id' not in b:raise ValueError('Background CSV must contain a compound_id column.')
        universe=set(b.compound_id.dropna().str.strip())&members
        missing=(mapped&members)-universe
        if missing:raise ValueError('Experimental background is missing query compounds: '+', '.join(sorted(missing)))
    query=mapped&universe;n=len(query);N=len(universe)
    if not N:raise ValueError('No background compounds map to this library.')
    audit['used']=audit.compound_id.isin(query);results=[]
    for p in library:
        bg=set(p['compounds'])&universe;hits=query&bg;K=len(bg);k=len(hits)
        if not K:continue
        results.append({'pathway':p['name'],'pathway_id':p['id'],'hits':k,'query_size':n,'pathway_size':K,'background_size':N,'p':float(hypergeom.sf(k-1,N,K,n)) if n else 1.,'fold_enrichment':(k/n)/(K/N) if n else 0.,'hit_ids':';'.join(sorted(hits))})
    d=pd.DataFrame(results);order=np.argsort(d.p.to_numpy());q=np.empty(len(d));q[order]=np.clip(np.minimum.accumulate((d.p.to_numpy()[order]*len(d)/np.arange(1,len(d)+1))[::-1])[::-1],0,1);d['q']=q;d=d.sort_values(['q','p','pathway'])
    d.to_csv(out/'enrichment.csv',index=False);audit.to_csv(out/'mapping_audit.csv',index=False)
    with pd.ExcelWriter(out/'enrichment.xlsx') as writer:d.to_excel(writer,index=False,sheet_name='All tested pathways');audit.to_excel(writer,index=False,sheet_name='Mapping audit')
    meta={'library':label,'input_features':len(features),'mapped_compounds':len(mapped),'query_compounds':n,'background_compounds':N,'tested_pathways':len(d),'significant_fdr':int((d.q<.05).sum()),'background':'measured compound background' if background else 'library background (exploratory)',
          'method':'Right-tailed hypergeometric test; BH adjustment across all tested pathways, including zero hits. One count per unique compound. Generic histidine is not replaced by L-histidine. Fold enrichment is not topology impact.'}
    E.write(out/'enrichment_metadata.json',meta)
    from docx import Document
    text=f"Pathway over-representation used {label}, {meta['background']}, {n} mapped query compounds and {N} background compounds. {len(d)} pathways were tested. {meta['method']} Tentative annotations remain subject to chemical identification review. {meta['significant_fdr']} pathways passed FDR < 0.05."
    (out/'methods.md').write_text('# Pathway enrichment methods\n\n'+text,encoding='utf-8');doc=Document();doc.add_heading('Pathway enrichment methods',0);doc.add_paragraph(text);doc.save(out/'methods.docx')
    return meta,d[d.hits>0].head(15).to_dict('records')
