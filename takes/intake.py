from sessions.claims import get_claim
from takes.alternates import find_previous_take
from takes.lookup import get_take
from takes.payloads import decode_sample


def install_take_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS takes (
            take_id INTEGER PRIMARY KEY,
            claim_id INTEGER NOT NULL REFERENCES claims(claim_id),
            sample BLOB NOT NULL CHECK (length(sample) > 0),
            previous_take_id INTEGER REFERENCES takes(take_id)
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS take_claim_order ON takes(claim_id, take_id)')


def record_take(db, claim_id, sample):
    payload = decode_sample(sample)
    claim = get_claim(db, claim_id)
    previous = find_previous_take(db, claim.claim_id)
    take_id = db.execute('INSERT INTO takes(claim_id, sample, previous_take_id) VALUES (?, ?, ?)',
                         (claim.claim_id, payload, previous)).lastrowid
    return get_take(db, take_id)
