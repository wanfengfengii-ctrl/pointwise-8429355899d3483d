from chapter.revisions import WorkshopError


def install_audition_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS auditions (
            audition_id INTEGER PRIMARY KEY,
            chapter_id TEXT NOT NULL REFERENCES chapters(chapter_id),
            revision_id INTEGER NOT NULL REFERENCES revisions(revision_id),
            policy TEXT NOT NULL CHECK (policy IN ('hold', 'replace')),
            status TEXT NOT NULL CHECK (status IN ('open', 'approved', 'abandoned'))
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS audition_positions (
            audition_id INTEGER NOT NULL REFERENCES auditions(audition_id),
            position INTEGER NOT NULL CHECK (position >= 0),
            take_id INTEGER NOT NULL REFERENCES takes(take_id),
            PRIMARY KEY (audition_id, position)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS audition_receipts (
            receipt_id INTEGER PRIMARY KEY,
            audition_id INTEGER NOT NULL REFERENCES auditions(audition_id),
            request_id TEXT NOT NULL,
            position INTEGER NOT NULL CHECK (position >= 0),
            take_id INTEGER NOT NULL REFERENCES takes(take_id),
            sample BLOB NOT NULL CHECK (length(sample) > 0),
            UNIQUE (audition_id, request_id)
        )
    ''')
    db.execute('''
        CREATE INDEX IF NOT EXISTS audition_receipt_lookup
            ON audition_receipts(audition_id, position, take_id, receipt_id)
    ''')


def get_audition(db, audition_id):
    row = db.execute(
        'SELECT audition_id, chapter_id, revision_id, policy, status FROM auditions WHERE audition_id = ?',
        (audition_id,),
    ).fetchone()
    if row is None:
        raise WorkshopError(404, 'audition_not_found', 'Audition does not exist', audition_id=audition_id)
    return row


def list_positions(db, audition_id):
    rows = db.execute('''
        SELECT p.position, p.take_id, t.sample
          FROM audition_positions AS p JOIN takes AS t USING (take_id)
         WHERE p.audition_id = ? ORDER BY p.position
    ''', (audition_id,))
    return {row['position']: {'take_id': row['take_id'], 'sample': row['sample']} for row in rows}


def find_receipt(db, audition_id, request_id):
    return db.execute(
        'SELECT receipt_id, position, take_id, sample FROM audition_receipts '
        'WHERE audition_id = ? AND request_id = ?',
        (audition_id, request_id),
    ).fetchone()


def first_receipt_for_take(db, audition_id, position, take_id):
    return db.execute('''
        SELECT receipt_id FROM audition_receipts
         WHERE audition_id = ? AND position = ? AND take_id = ?
         ORDER BY receipt_id LIMIT 1
    ''', (audition_id, position, take_id)).fetchone()


def load_approved_entries(db, audition_id):
    rows = db.execute('''
        SELECT p.position, p.take_id, MIN(r.receipt_id) AS receipt_id
          FROM audition_positions AS p
          JOIN audition_receipts AS r
            ON r.audition_id = p.audition_id AND r.position = p.position AND r.take_id = p.take_id
         WHERE p.audition_id = ?
         GROUP BY p.audition_id, p.position, p.take_id
         ORDER BY p.position
    ''', (audition_id,))
    return [(row['position'], row['take_id'], row['receipt_id']) for row in rows]
