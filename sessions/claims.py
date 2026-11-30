from dataclasses import dataclass

from chapter.reading import ChapterFragment, get_fragment, require_label
from chapter.revisions import WorkshopError, require_id
from sessions.runs import get_run
from sessions.segments import check_claim_span


@dataclass(frozen=True, slots=True)
class Claim:
    claim_id: int
    run_id: int
    reader: str
    fragment: ChapterFragment

    def as_json(self):
        fragment = self.fragment
        return {
            'claim_id': self.claim_id,
            'run_id': self.run_id,
            'reader': self.reader,
            'chapter_id': fragment.chapter_id,
            'revision_id': fragment.revision_id,
            'range': [fragment.start, fragment.end],
            'words': [word.text for word in fragment.words],
        }


def install_claim_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS claims (
            claim_id INTEGER PRIMARY KEY,
            run_id INTEGER NOT NULL REFERENCES runs(run_id),
            revision_id INTEGER NOT NULL REFERENCES revisions(revision_id),
            start INTEGER NOT NULL CHECK (start >= 0),
            end INTEGER NOT NULL CHECK (end > start),
            reader TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS claim_run_ranges ON claims(run_id, start, end)')


def claim_segment(db, run_id, revision_id, start, end, reader):
    require_label(reader, 'reader')
    require_id(revision_id, 'revision_id')
    run = get_run(db, run_id)
    if revision_id != run.revision_id:
        raise WorkshopError(409, 'run_revision_mismatch', 'Run belongs to a different revision',
                            revision_id=run.revision_id)
    fragment = get_fragment(db, run.chapter_id, revision_id, start, end)
    check_claim_span(db, run_id, start, end)
    claim_id = db.execute('''
        INSERT INTO claims(run_id, revision_id, start, end, reader) VALUES (?, ?, ?, ?, ?)
    ''', (run_id, revision_id, start, end, reader)).lastrowid
    return Claim(claim_id, run_id, reader, fragment)


def get_claim(db, claim_id):
    require_id(claim_id, 'claim_id')
    row = db.execute('''
        SELECT c.run_id, c.revision_id, c.start, c.end, c.reader, r.chapter_id
          FROM claims AS c JOIN runs AS r USING (run_id) WHERE c.claim_id = ?
    ''', (claim_id,)).fetchone()
    if row is None:
        raise WorkshopError(404, 'claim_not_found', 'Claim does not exist', claim_id=claim_id)
    fragment = get_fragment(db, row['chapter_id'], row['revision_id'], row['start'], row['end'])
    return Claim(claim_id, row['run_id'], row['reader'], fragment)


def list_run_claims(db, run_id):
    rows = db.execute('SELECT start, end FROM claims WHERE run_id = ? ORDER BY start, end, claim_id',
                      (run_id,))
    return [(row['start'], row['end']) for row in rows]
