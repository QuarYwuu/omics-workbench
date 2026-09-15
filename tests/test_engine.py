import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline
import engine as E

class WorkbenchContracts(unittest.TestCase):
    def setUp(self):
        rng=np.random.default_rng(12);self.y=np.tile([0,1],30);x=rng.normal(12,1,(60,10));x[:,0]+=self.y*1.5
        self.x=pd.DataFrame(x,index=[f'S{i}' for i in range(60)],columns=[f'F{i}' for i in range(10)])
        self.o=dict(candidate_limit=8,min_features=3,max_features=5,population=4,generations=1,folds=2,budget='test',test_size=.2,strategy='fixed',feature_count=4)
    def test_frequency_counts_final_subsets_once_and_separates_forced(self):
        runs=[dict(model='rf',seed=1,status='completed',features=['A','A','B'],forced=['B']),dict(model='rf',seed=2,status='failed',features=[]),dict(model='linear_svm',seed=1,status='completed',features=['B'],forced=[])]
        counts,den=E.summarize_frequency(runs,['A','B','C']);self.assertEqual(den['rf'],1);self.assertEqual(counts['A']['rf']['count'],1);self.assertEqual(counts['B']['rf']['forced'],1);self.assertEqual(counts['B']['rf']['count'],0);self.assertEqual(den['xgb'],0)
    def test_guided_search_and_determinism(self):
        a=E.ga_search(self.x,self.y,'logistic',42,E.DEFAULT_PREP,self.o,['F0'],['F1'])
        b=E.ga_search(self.x,self.y,'logistic',42,E.DEFAULT_PREP,self.o,['F0'],['F1'])
        self.assertEqual(a,b);self.assertIn('F0',a[0]);self.assertNotIn('F1',a[0])
    def test_test_labels_do_not_influence_fixed_model_or_threshold(self):
        tr,te=E.split(self.y,42);a,pipe,pred,_=E.train_run(self.x,self.y,['F0','F2','F3'],'logistic',42,E.DEFAULT_PREP,self.o)
        np.testing.assert_allclose(pred.score,pipe.predict_proba(self.x.iloc[te][a['features']])[:,1]);self.assertFalse(set(a['train_samples'])&set(a['test_samples']));self.assertTrue(np.isfinite(a['threshold']))
        from unittest.mock import patch
        flipped=self.y.copy();flipped[te]=1-flipped[te]
        with patch('engine.split',return_value=(tr,te)):
            b,_,other,_=E.train_run(self.x,flipped,['F0','F2','F3'],'logistic',42,E.DEFAULT_PREP,self.o)
        self.assertEqual(a['threshold'],b['threshold']);np.testing.assert_allclose(pred.score,other.score)
    def test_grouped_outer_and_inner_partitions(self):
        g=np.repeat(np.arange(20),3);tr,te=E.split(self.y,42,groups=g);self.assertFalse(set(g[tr])&set(g[te]))
        for a,b in E.folds(self.y[tr],42,2,g[tr]):self.assertFalse(set(g[tr][a])&set(g[tr][b]))
    def test_train_local_preprocessing(self):
        x=self.x.copy();x.iloc[0,1]=np.nan;prep=E.Preprocess(E.DEFAULT_PREP).fit(x.iloc[:40]);fill=prep.fill_.copy();mean=prep.mean_.copy();prep.transform(x.iloc[40:]*100);np.testing.assert_array_equal(fill,prep.fill_);np.testing.assert_array_equal(mean,prep.mean_)
    def test_new_labels_and_both_matrix_orientations(self):
        with tempfile.TemporaryDirectory() as td:
            a=self.x.copy();a.insert(0,'Response',np.where(self.y,'Responder','Control'));a.to_csv(Path(td)/'a.csv',index_label='patient');b=a.T;b.to_csv(Path(td)/'b.csv',index_label='feature')
            xa,ya,_=E.import_matrix(Path(td)/'a.csv',target='Response',sample='patient');xb,yb,_=E.import_matrix(Path(td)/'b.csv',target='Response');pd.testing.assert_frame_equal(xa,xb,check_names=False);np.testing.assert_array_equal(E.binary(ya,'Responder'),self.y)
    def test_all_five_shap_outputs_add_up(self):
        for name in E.MODELS:
            p=Pipeline([('preprocess',E.Preprocess(E.DEFAULT_PREP)),('model',E.model(name,42,'test'))]).fit(self.x,self.y);phi,z,m=E.explain(p,self.x,self.x);self.assertEqual(phi.shape,self.x.shape);self.assertLess(m['additivity_error'],1e-4)
    def test_fold_local_automatic_selection(self):
        o={**self.o,'strategy':'anova'};r,p,_,_=E.train_run(self.x,self.y,[],'rf',42,E.DEFAULT_PREP,o)
        self.assertEqual(len(r['features']),4);self.assertTrue(all(len(f)==4 for f in r['fold_features']))
    def test_invalid_log_input_is_rejected(self):
        with self.assertRaisesRegex(ValueError,'nonnegative'):E.Preprocess({**E.DEFAULT_PREP,'transform':'log2'}).fit(self.x-30)
    def test_one_sample_prediction_import(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'one.csv';self.x.iloc[:1,:1].to_csv(p,index_label='sample');x,_,_=E.import_matrix(p,target='',prediction=True);self.assertEqual(x.shape,(1,1))

if __name__=='__main__':unittest.main(verbosity=2)
