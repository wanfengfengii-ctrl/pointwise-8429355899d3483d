from dataclasses import dataclass

from chapter.reading import get_revision
from chapter.revisions import WorkshopError, require_id


@dataclass(frozen=True, slots=True)
class Run:
    run_id: int
    chapter_id: str
    revision_id: int


def install_run_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS runs (
            run_id INTEGER PRIMARY KEY,
            chapter_id TEXT NOT NULL REFERENCES chapters(chapter_id),
            revision_id INTEGER NOT NULL REFERENCES revisions(revision_id)
        )
    ''')


def open_run(db, chapter_id, revision_id):
    get_revision(db, chapter_id, revision_id)
    run_id = db.execute('INSERT INTO runs(chapter_id, revision_id) VALUES (?, ?)',
                        (chapter_id, revision_id)).lastrowid
    return Run(run_id, chapter_id, revision_id)


def get_run(db, run_id):
    require_id(run_id, 'run_id')
    row = db.execute('SELECT chapter_id, revision_id FROM runs WHERE run_id = ?', (run_id,)).fetchone()
    if row is None:
        raise WorkshopError(404, 'run_not_found', 'Run does not exist', run_id=run_id)
    return Run(run_id, row['chapter_id'], row['revision_id'])
