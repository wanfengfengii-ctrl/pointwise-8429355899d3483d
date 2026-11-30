import json
from dataclasses import dataclass

from chapter.reading import get_revision
from chapter.revisions import WorkshopError, get_head_id
from production.assembly import assemble_sheet
from production.selections import resolve_selections


@dataclass(frozen=True, slots=True)
class IssuedSheet:
    sheet_id: int
    chapter_id: str
    revision_id: int
    words: tuple[str, ...]
    lines: tuple[dict, ...]

    def as_json(self):
        return {'sheet_id': self.sheet_id, 'chapter_id': self.chapter_id, 'revision_id': self.revision_id,
                'words': list(self.words), 'lines': list(self.lines)}


def install_sheet_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS sheets (
            sheet_id INTEGER PRIMARY KEY,
            chapter_id TEXT NOT NULL REFERENCES chapters(chapter_id),
            revision_id INTEGER NOT NULL REFERENCES revisions(revision_id),
            words TEXT NOT NULL
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS sheet_lines (
            sheet_id INTEGER NOT NULL REFERENCES sheets(sheet_id),
            line_number INTEGER NOT NULL CHECK (line_number > 0),
            frozen_line TEXT NOT NULL,
            PRIMARY KEY (sheet_id, line_number)
        )
    ''')


def _store_sheet(db, chapter_id, revision_id, words, lines):
    sheet_id = db.execute('INSERT INTO sheets(chapter_id, revision_id, words) VALUES (?, ?, ?)',
                          (chapter_id, revision_id, json.dumps(words, ensure_ascii=False))).lastrowid
    db.executemany('INSERT INTO sheet_lines(sheet_id, line_number, frozen_line) VALUES (?, ?, ?)',
                   ((sheet_id, line['line_number'], json.dumps(line)) for line in lines))
    return IssuedSheet(sheet_id, chapter_id, revision_id, words, lines)


def _publish_audition_sheet(db, chapter_id, revision_id, audition_id):
    from audition.service import ensure_audition_publishable

    entries = ensure_audition_publishable(db, chapter_id, revision_id, audition_id)
    revision = get_revision(db, chapter_id, revision_id)
    words = tuple(word.text for word in revision.words)
    lines = tuple({
        'line_number': number,
        'range': [position, position + 1],
        'take_id': take.take_id,
        'source': take.source(),
        'audition_receipt_id': receipt_id,
    } for number, (position, take, receipt_id) in enumerate(entries, 1))
    return _store_sheet(db, chapter_id, revision_id, words, lines)


def publish_sheet(db, chapter_id, revision_id, take_ids=None, audition_id=None):
    if audition_id is not None:
        if take_ids is not None:
            raise WorkshopError(400, 'invalid_selection',
                                'Choose either take_ids or audition_id, not both')
        return _publish_audition_sheet(db, chapter_id, revision_id, audition_id)
    if take_ids is None:
        raise WorkshopError(400, 'invalid_selection', 'Provide take_ids or audition_id')
    revision = get_revision(db, chapter_id, revision_id)
    head_id = get_head_id(db, chapter_id)
    if head_id != revision_id:
        raise WorkshopError(409, 'stale_revision', 'Only the current revision can be issued',
                            current_revision_id=head_id)
    selection = resolve_selections(db, chapter_id, revision_id, take_ids)
    assembly = assemble_sheet(len(revision.words), selection)
    if assembly.missing or assembly.overlaps or assembly.unavailable:
        raise WorkshopError(422, 'incomplete', 'Selected takes do not cover the revision exactly',
                            revision_id=revision_id, **assembly.problems())
    words = tuple(word.text for word in revision.words)
    lines = tuple({'line_number': number, **take.as_json()}
                  for number, take in enumerate(assembly.lines, 1))
    return _store_sheet(db, chapter_id, revision_id, words, lines)
