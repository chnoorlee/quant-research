"""SQL template binding and synthetic SQLite dry run only. No provider connection."""
from datetime import date
from pathlib import Path
import sqlite3


def bind(label, lo, hi):
    """Return a template and named parameters only, never execute a query."""
    names = ['schema','ciz','history','legacy','names','exits','ccm','annual','quarter','ciz_events']
    sql = Path(__file__).with_name('extract.sql').read_text()
    clean = '\n'.join(s for s in sql.splitlines() if not s.lstrip().startswith('--'))
    parts = [s.strip() for s in clean.split(';') if s.strip()]
    if len(parts)!=len(names) or not date.fromisoformat(lo)<date.fromisoformat(hi):
        raise ValueError('check template or interval')
    statement = parts[names.index(label)]
    if not statement.upper().startswith("SELECT "):
        raise ValueError("unexpected template")
    return statement, {} if label == "schema" else {"lo":lo,"hi":hi}


def synthetic_ciz():
    from contextlib import closing
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""ATTACH ':memory:' AS crsp;
        CREATE TABLE crsp.msf_v2(permno,permco,mthcaldt,mthret);
        INSERT INTO crsp.msf_v2 VALUES (1,2,'2020-01-31',0),(1,2,'2020-02-29',0);""")
        return db.execute(*bind("ciz","2020-01-01","2020-02-29")).fetchall()
