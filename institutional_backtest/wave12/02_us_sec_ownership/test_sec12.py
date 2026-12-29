"""Offline invariants. Only artificial inputs and published aggregate counts."""
import io
import json
import unittest
from datetime import date
from zipfile import ZipFile
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from sec12 import (PLAN, DIRECTOR, KEY, classify_plan, classify_director, coverage,
                   sale, linked, records, positive, cik, read_quarter)
from verify_sec12 import cross_check, gates


class Parsing(unittest.TestCase):
    def test_no_coercion(self):
        self.assertEqual(classify_plan('1'),'flagged')
        self.assertEqual(classify_plan('0'),'control')
        for value in ('true','false','','00',None):
            self.assertEqual(classify_plan(value),'unknown')

    def test_identity(self):
        self.assertEqual(cik('000003'),'3')
        for v in ('0','00','١٢٣','-1','12345678901',''):
            self.assertIsNone(cik(v))

    def test_conflicting_no_holdings(self):
        self.assertEqual(classify_director('1',True,False),'unknown')
        self.assertEqual(classify_director('0',False,False),'unknown')
        self.assertEqual(classify_director('0',True,True),'flagged')
        self.assertEqual(classify_director('1',False,False),'control')
        self.assertEqual(classify_director('',False,False),'unknown')

    def test_sale(self):
        r = dict(SECURITY_TITLE='Class A Common Stock',DIRECT_INDIRECT_OWNERSHIP='D',
                 TRANS_CODE='S',TRANS_ACQUIRED_DISP_CD='D',TRANS_PRICEPERSHARE='28.10',
                 TRANS_SHARES='3')
        self.assertTrue(sale(r))
        for changes in [dict(TRANS_CODE='G'),dict(TRANS_ACQUIRED_DISP_CD='A'),
                        dict(DIRECT_INDIRECT_OWNERSHIP='I'),dict(SECURITY_TITLE='Preferred'),
                        dict(TRANS_SHARES='0'),dict(TRANS_PRICEPERSHARE='NaN')]:
            self.assertFalse(sale(dict(r,**changes)))
        for bad in ('','sNaN','Infinity','-1','0'):
            self.assertFalse(positive(bad))

    def test_link_never_cross_accession(self):
        r = {KEY:'a','PRICE_FN':'F1,F3','TITLE':'F2'}
        self.assertFalse(linked(r,{('b','F1'),('a','F2'),('a','F10')}))
        self.assertTrue(linked(r,{('a','F3')}))

    def test_ragged_input(self):
        with ZipFile(io.BytesIO(),'w') as z:
            z.writestr('X.tsv',KEY+'\tB\na\n')
            with self.assertRaises(ValueError):
                list(records(z,'X'))

    def test_accession_conflict(self):
        k = '0000000001-26-000001'
        header = KEY+'\tDOCUMENT_TYPE\tFILING_DATE\tISSUERCIK\tAFF10B5ONE\tNO_SECURITIES_OWNED\n'
        with ZipFile(io.BytesIO(),'w') as z:
            z.writestr('SUBMISSION.tsv',header+''.join(
                k+'\t4\t01-APR-2026\t'+c+'\t1\t\n' for c in ('1','2')))
            with self.assertRaisesRegex(ValueError,'conflicting'):
                read_quarter(z,'Q2',{})


class Cohorts(unittest.TestCase):
    def setUp(self):
        self.events = [(PLAN,'1',date(2026,4,1),'1'),(PLAN,'1',date(2026,4,1),'0'),
                       (PLAN,'1',date(2026,4,2),'0'),(PLAN,'1',date(2026,4,3),'1'),
                       (PLAN,'1',date(2026,7,1),'1'),(PLAN,'2',date(2026,7,1),'1'),
                       (PLAN,'3',date(2026,7,2),'true'),(PLAN,'3',date(2026,7,2),'1')]
        self.output = {PLAN:coverage(self.events,PLAN)}

    def test_isolation(self):
        q2,q3 = self.output[PLAN].values()
        self.assertEqual(q2['unclassified']['mixed'],1)
        self.assertEqual(q2['control']['first_issuers'],1)
        self.assertEqual(q2['flagged']['first_issuers'],0)
        self.assertEqual(q3['unclassified']['unknown'],1)
        self.assertEqual(q3['flagged']['disjoint_issuers'],1)
        self.assertEqual(cross_check(self.events,self.output,{'1','2'})[PLAN]['flagged'],0)
        self.assertEqual(coverage(reversed(self.events),PLAN),self.output[PLAN])

    def test_tampered_count(self):
        self.output[PLAN]['Q2']['control']['first_issuers'] += 1
        with self.assertRaises(ValueError):
            cross_check(self.events,self.output,{'1'})

    def test_blocked(self):
        self.assertIn('Q3_flagged_BELOW_100',gates(self.output)[PLAN]['reasons'])

    def test_aggregate_regression(self):
        initial = json.loads((HERE/'initial.json').read_text())
        final = json.loads((HERE/'results.json').read_text())
        for key in initial:
            self.assertEqual(initial[key],final[key])
        self.assertTrue(final['sql_agreement'])
        for m in (PLAN,DIRECTOR):
            self.assertIsNone(final['gates'][m]['performance'])
            self.assertLess(final['coverage'][m]['Q3']['flagged']['disjoint_issuers'],100)


class Clock(unittest.TestCase):
    def setUp(self):
        from datetime import datetime,timedelta
        from sec12_clock import ET
        self.sessions = []
        day = date(2026,6,25)
        for i in range(45):
            d = day+timedelta(days=i)
            if d.weekday()<5 and d!=date(2026,7,3):
                self.sessions.append((datetime(d.year,d.month,d.day,9,30,tzinfo=ET),
                                      datetime(d.year,d.month,d.day,16,tzinfo=ET)))
        self.event = ('synthetic',day,datetime(2026,6,25,17,tzinfo=ET),
                      datetime(2026,6,25,18,tzinfo=ET),self.sessions[1][1],
                      self.sessions[2][0],self.sessions[22][0])

    def test_calendar(self):
        from sec12_clock import check_sequence
        self.assertEqual(check_sequence([self.event],self.sessions),1)
        for sessions in (self.sessions[1:],self.sessions[:22],self.sessions[:1]+self.sessions):
            with self.assertRaises(ValueError):
                check_sequence([self.event],sessions)

    def test_bad_clocks(self):
        from sec12_clock import check_sequence
        for i,value in [(2,None),(2,self.event[2].replace(tzinfo=None)),
                        (3,self.sessions[2][0]),(5,self.sessions[1][0]),
                        (6,self.sessions[21][0]),(1,date(2026,6,24))]:
            event = list(self.event)
            event[i] = value
            with self.assertRaises(ValueError):
                check_sequence([event],self.sessions)
        with self.assertRaises(ValueError):
            check_sequence([self.event]*2,self.sessions)


class Archive(unittest.TestCase):
    def test_full_join(self):
        keys = ['0000000001-26-'+str(i).zfill(6) for i in range(1,7)]
        a,b,c,d,e,f = keys
        def tsv(z,table,fields,rows):
            text = KEY+'\t'+fields.replace(' ','\t')+'\n'
            text += ''.join(k+'\t'+v+'\n' for k,v in rows)
            z.writestr(table+'.tsv',text)
        with ZipFile(io.BytesIO(),'w') as z:
            tsv(z,'SUBMISSION','DOCUMENT_TYPE FILING_DATE ISSUERCIK AFF10B5ONE NO_SECURITIES_OWNED',
                [(a,'4\t01-APR-2026\t1\t1\t'), (b,'4/A\t01-APR-2026\t1\t0\t'),
                 (c,'3\t02-APR-2026\t2\t\t1'),(d,'3\t03-APR-2026\t3\t\t0'),
                 (e,'3\t04-APR-2026\t4\t\t1'),(f,'4\t05-APR-2026\t5\t1\t')])
            tsv(z,'REPORTINGOWNER','RPTOWNERCIK RPTOWNER_RELATIONSHIP',
                [(k,'10\tDirector') for k in keys]+[(f,'11\tDirector')])
            tsv(z,'DERIV_HOLDING','SECURITY_TITLE',[(e,'option')])
            tsv(z,'NONDERIV_HOLDING','SECURITY_TITLE DIRECT_INDIRECT_OWNERSHIP SHRS_OWND_FOLWNG_TRANS',
                [(d,'Common Stock\tD\t7')])
            tsv(z,'FOOTNOTES','FOOTNOTE_ID FOOTNOTE_TXT',[(a,'F1\t10b5-1')])
            tsv(z,'DERIV_TRANS','TRANS_CODE',[(a,'M')])
            tsv(z,'NONDERIV_TRANS','SECURITY_TITLE DIRECT_INDIRECT_OWNERSHIP TRANS_CODE TRANS_ACQUIRED_DISP_CD TRANS_SHARES TRANS_PRICEPERSHARE TRANS_SHARES_FN',
                [(k,'Common Stock\tD\tS\tD\t5\t2\tF1') for k in (a,b,f)])
            stats,events,diag = read_quarter(z,'Q2',{})
            self.assertEqual(stats['excluded_4/A'],1)
            self.assertEqual(stats['ambiguous_owner_4'],1)
            self.assertEqual(diag['flagged_multi_transaction_forms'],1)
            self.assertEqual(diag['flagged_rows_linked_mention'],1)
            self.assertEqual([(x[1],x[-1]) for x in events],
                             [('1','1'),('2','control'),('3','flagged'),('4','unknown')])
