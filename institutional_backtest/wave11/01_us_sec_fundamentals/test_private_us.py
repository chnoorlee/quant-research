import importlib.util
from pathlib import Path
import tempfile
import unittest


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name+'.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


p = load('private_panel')


class LocalSynthetic(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.src = Path(tmp.name)/'source'
        self.dst = self.src.parent/'batch'
        load('synthetic').make(self.src)

    def edit(self,table,old,new,append=False):
        path = self.src/(table+'.csv')
        text = path.read_text()
        self.assertIn(old,text)
        changed = text.replace(old,new)
        path.write_text(text+changed.splitlines()[-1]+'\n' if append else changed)

    def blocked(self,reason):
        self.assertTrue(p._run(self.src,self.dst)['blocked'])
        self.assertFalse((self.dst/'panel.csv').exists())
        self.assertIn(reason,(self.dst/'rejects.csv').read_text())

    def test_smoke(self):
        self.assertEqual(p._run(self.src,self.dst)['written'],1)
        self.assertTrue(p._verify(self.src,self.dst))
        (self.dst/'panel.csv').write_text('changed')
        self.assertFalse(p._verify(self.src,self.dst))

    def test_legacy(self):
        self.edit('market','CIZ','LEGACY')
        self.edit('events','CASH,,','CASH,-0.5,')
        self.assertFalse(p._run(self.src,self.dst)['blocked'])
        self.assertIn(',-0.60,',(self.dst/'panel.csv').read_text())

    def test_no_double(self):
        self.edit('events','CASH,,','CASH,-0.5,')
        self.blocked('unexpected_dlret')

    def test_event_date(self):
        self.edit('events','03-31','03-01')
        self.blocked('event_date')

    def test_swap(self):
        self.edit('events','CASH','SWAP')
        self.blocked('unresolved_exit')

    def test_missing_exit(self):
        self.edit('market','CIZ','LEGACY')
        self.blocked('missing_dlret')

    def test_tape(self):
        self.edit('market','CIZ','LEGACY',True)
        self.blocked('mixed_tapes')

    def test_link(self):
        self.edit('links','LC','LU',True)
        self.blocked('link_count')

    def test_company(self):
        self.edit('links','999992','999993')
        self.blocked('company_change')

    def test_late(self):
        self.edit('facts','02-10','03-31')
        self.blocked('no_visible_original')

    def test_amend(self):
        self.edit('facts','ORIGINAL,10-K','AMENDMENT,10-K/A',True)
        self.blocked('vintage_conflict')

    def test_future_amend(self):
        self.edit('facts','ORIGINAL,10-K','AMENDMENT,10-K/A',True)
        path = self.src/'facts.csv'
        lines = path.read_text().splitlines()
        lines[-1]=lines[-1].replace('02-10','04-01').replace('000001','000002')
        path.write_text('\n'.join(lines)+'\n')
        self.assertEqual(p._run(self.src,self.dst)['written'],1)

    def test_missing_column(self):
        self.edit('facts','accepted','rdq')
        self.blocked('schema')

    def test_proof(self):
        next((self.src/'proofs').iterdir()).write_bytes(b'bad')
        self.blocked('proof_hash')

    def test_sentinel(self):
        self.edit('market','-0.2','-55')
        self.blocked('return')


class SyntheticSQL(unittest.TestCase):
    def test_select(self):
        sql = load("offline_select")
        self.assertEqual(sql.synthetic_ciz(),[(1,2,"2020-01-31","CIZ",0)])
        with self.assertRaises(ValueError):
            sql.bind("ciz","2020-01-01","2019-01-01")
        with self.assertRaises(ValueError):
            sql.bind("unapproved","2020-01-01","2020-03-01")

    def test_post_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp)/'input'
            load('synthetic').make(src)
            for name in ['market','events']:
                file = src/(name+'.csv')
                raw = file.read_text()
                file.write_text(raw + raw.splitlines()[1].replace('03-31','04-30')+'\n')
            self.assertTrue(p._run(src, Path(tmp)/'batch')['blocked'])

    def test_original_only(self):
        for old,new in [('10-K','10-K/A'),('13:30:00','00:00:00'),('2020-02-10T','2019-10-01T')]:
            with tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp)/'input'
                load('synthetic').make(src)
                f = src/'facts.csv'
                f.write_text(f.read_text().replace(old,new))
                self.assertTrue(p._run(src,Path(tmp)/'batch')['blocked'])
