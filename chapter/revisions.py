from dataclasses import dataclass

from chapter.word_origins import WordOccurrence


class WorkshopError(Exception):
    def __init__(self, status, code, message, **details):
        super().__init__(message)
        self.status = status
        self.body = {'error': code, 'message': message, **details}


def require_id(value, field):
    if type(value) is not int or not 0 < value < 2 ** 63:
        raise WorkshopError(400, 'invalid_id', f'{field} must be a positive SQLite integer')
    return value


@dataclass(frozen=True, slots=True)
class RevisionSnapshot:
    chapter_id: str
    revision_id: int
    parent_id: int | None
    words: tuple[WordOccurrence, ...]

    def as_json(self):
        return {
            'chapter_id': self.chapter_id,
            'revision_id': self.revision_id,
            'parent_id': self.parent_id,
            'words': [word.text for word in self.words],
        }


def install_revision_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS chapters (
            chapter_id TEXT PRIMARY KEY NOT NULL,
            head_id INTEGER REFERENCES revisions(revision_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS revisions (
            revision_id INTEGER PRIMARY KEY,
            chapter_id TEXT NOT NULL REFERENCES chapters(chapter_id),
            parent_id INTEGER UNIQUE REFERENCES revisions(revision_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS revision_words (
            revision_id INTEGER NOT NULL REFERENCES revisions(revision_id),
            position INTEGER NOT NULL CHECK (position >= 0),
            origin_id INTEGER NOT NULL REFERENCES word_origins(origin_id),
            PRIMARY KEY (revision_id, position),
            UNIQUE (revision_id, origin_id)
        )
    ''')


def _write_snapshot(db, chapter_id, parent_id, words):
    revision_id = db.execute(
        'INSERT INTO revisions(chapter_id, parent_id) VALUES (?, ?)',
        (chapter_id, parent_id),
    ).lastrowid
    db.executemany(
        'INSERT INTO revision_words(revision_id, position, origin_id) VALUES (?, ?, ?)',
        ((revision_id, position, word.origin_id) for position, word in enumerate(words)),
    )
    return RevisionSnapshot(chapter_id, revision_id, parent_id, tuple(words))


def create_initial_revision(db, chapter_id, words):
    result = db.execute(
        'INSERT INTO chapters(chapter_id) VALUES (?) ON CONFLICT(chapter_id) DO NOTHING',
        (chapter_id,),
    )
    if result.rowcount != 1:
        raise WorkshopError(409, 'chapter_exists', 'Chapter already exists', chapter_id=chapter_id)
    snapshot = _write_snapshot(db, chapter_id, None, words)
    db.execute('UPDATE chapters SET head_id = ? WHERE chapter_id = ?',
               (snapshot.revision_id, chapter_id))
    return snapshot


def get_head_id(db, chapter_id):
    row = db.execute('SELECT head_id FROM chapters WHERE chapter_id = ?', (chapter_id,)).fetchone()
    if row is None:
        raise WorkshopError(404, 'chapter_not_found', 'Chapter does not exist', chapter_id=chapter_id)
    return row['head_id']


def check_base_revision(base_revision_id, current_revision_id):
    require_id(base_revision_id, 'base_revision_id')
    if base_revision_id != current_revision_id:
        raise WorkshopError(409, 'stale_revision', 'The chapter has a different current revision',
                            current_revision_id=current_revision_id)


def commit_revision(db, chapter_id, base_revision_id, words):
    check_base_revision(base_revision_id, get_head_id(db, chapter_id))
    snapshot = _write_snapshot(db, chapter_id, base_revision_id, words)
    result = db.execute('UPDATE chapters SET head_id = ? WHERE chapter_id = ? AND head_id = ?',
                        (snapshot.revision_id, chapter_id, base_revision_id))
    if result.rowcount != 1:
        raise WorkshopError(409, 'stale_revision', 'The chapter has a different current revision',
                            current_revision_id=get_head_id(db, chapter_id))
    return snapshot


def load_revision(db, revision_id):
    row = db.execute('SELECT chapter_id, parent_id FROM revisions WHERE revision_id = ?',
                     (revision_id,)).fetchone()
    if row is None:
        return None
    words = db.execute('''
        SELECT w.origin_id, w.text
          FROM revision_words AS r JOIN word_origins AS w USING (origin_id)
         WHERE r.revision_id = ? ORDER BY r.position
    ''', (revision_id,))
    return RevisionSnapshot(row['chapter_id'], revision_id, row['parent_id'],
                            tuple(WordOccurrence(word['origin_id'], word['text']) for word in words))
