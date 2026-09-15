import io
import os
import tempfile
import unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

class UploadContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        os.environ['OMICS_WORKSPACE'] = cls.temp.name
        import app
        cls.module = app
        cls.client = app.app.test_client()
        cls.root = Path(__file__).resolve().parents[1]

    @classmethod
    def tearDownClass(cls):
        cls.module.matrix.cache_clear()
        cls.temp.cleanup()
        os.environ.pop('OMICS_WORKSPACE', None)

    def test_synthetic_example_starts_without_imported_results(self):
        r = self.client.post('/api/projects', data={'example':'true'})
        self.assertEqual(r.status_code, 201, r.get_json())
        d = self.client.get('/api/projects/'+r.json['id']).json
        self.assertEqual(d['project']['samples'], 80)
        self.assertEqual(d['jobs'], [])
        self.assertEqual(set(d['project']['classes']), {'Case','Control'})

    def test_uploaded_csv_selection_and_custom_enrichment(self):
        ex = self.root/'example'
        r = self.client.post('/api/projects', data={
            'matrix':(io.BytesIO((ex/'matrix.csv').read_bytes()),'my_matrix.csv'),
            'annotations':(io.BytesIO((ex/'annotations.csv').read_bytes()),'annotations.csv'),
            'target':'Group','sample':'sample','name':'Uploaded example'})
        self.assertEqual(r.status_code, 201, r.get_json())
        pid = r.json['id']
        chosen = self.client.post(f'/api/projects/{pid}/sets',json={
            'name':'Small panel','features':['F001','F002','F003']})
        self.assertEqual(chosen.status_code, 201, chosen.get_json())
        result = self.client.post(f'/api/projects/{pid}/enrichment',data={
            'set_id':chosen.json['id'],
            'custom':(io.BytesIO((ex/'pathway_sets.csv').read_bytes()),'sets.csv'),
            'background':(io.BytesIO((ex/'background.csv').read_bytes()),'background.csv')})
        self.assertEqual(result.status_code, 200, result.get_json())
        self.assertEqual(result.json['result']['query_compounds'], 3)
        self.assertEqual(result.json['result']['tested_pathways'], 3)
        export = self.client.get(f'/api/projects/{pid}/export')
        self.assertEqual(export.status_code, 200)
        self.assertTrue(export.data.startswith(b'PK'))

    def test_xlsx_upload(self):
        import pandas as pd
        buffer = io.BytesIO()
        pd.read_csv(self.root/'example'/'matrix.csv').to_excel(buffer,index=False)
        buffer.seek(0)
        r = self.client.post('/api/projects',data={'matrix':(buffer,'own.xlsx'),'target':'Group','sample':'sample'})
        self.assertEqual(r.status_code, 201, r.get_json())

    def test_training_shap_and_prediction_download(self):
        r = self.client.post('/api/projects',data={'example':'true'})
        pid = r.json['id']
        chosen = self.client.post(f'/api/projects/{pid}/sets',json={
            'name':'Training panel','features':['F001','F002','F003','F004']}).json
        r = self.client.post(f'/api/projects/{pid}/jobs',json={
            'kind':'training','models':['rf','linear_svm','xgb'],'seeds':[42],
            'positive':'Case','folds':2,'budget':'test','set_id':chosen['id']})
        self.assertEqual(r.status_code,202,r.get_json())
        jid = r.json['id']
        thread = self.module.THREADS[jid]
        thread.join(timeout=180)
        if thread.is_alive():
            self.module.CANCEL[jid].set()
            thread.join(timeout=30)
            self.fail('Training did not complete within 180 seconds')
        result = self.client.get(f'/api/projects/{pid}/training/{jid}').json
        self.assertEqual(result['job']['status'],'completed',result['job'])
        self.assertEqual(len(result['roc']),3)
        self.assertTrue(result['figures'])
        import pandas as pd
        source = pd.read_csv(self.root/'example'/'matrix.csv').drop(columns='Group').head(1).to_csv(index=False)
        prediction = self.client.post(f'/api/projects/{pid}/training/{jid}/predict',data={
            'model':'rf','matrix':(io.BytesIO(source.encode()),'new.csv')})
        self.assertEqual(prediction.status_code,200,prediction.data[:300])
        self.assertIn(b'probability',prediction.data)

    def test_health_and_foreign_origin(self):
        self.assertEqual(self.client.get('/api/health').json['application'],'omics-workbench')
        r = self.client.post('/api/projects',data={'example':'true'},headers={'Origin':'https://unrelated.example'})
        self.assertEqual(r.status_code,403)
