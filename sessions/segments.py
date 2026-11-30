from dataclasses import dataclass

from chapter.reading import check_word_range, get_revision
from chapter.revisions import WorkshopError
from sessions.runs import get_run


@dataclass(frozen=True, slots=True)
class Segment:
    start: int
    end: int


def install_segment_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS segments (
            run_id INTEGER NOT NULL REFERENCES runs(run_id),
            start INTEGER NOT NULL CHECK (start >= 0),
            end INTEGER NOT NULL CHECK (end > start),
            PRIMARY KEY (run_id, start, end)
        )
    ''')


def get_run_segments(db, run_id):
    rows = db.execute('SELECT start, end FROM segments WHERE run_id = ? ORDER BY start, end', (run_id,))
    return [Segment(row['start'], row['end']) for row in rows]


def plan_segments(db, run_id, ranges):
    run = get_run(db, run_id)
    revision = get_revision(db, run.chapter_id, run.revision_id)
    if not isinstance(ranges, list) or not ranges:
        raise WorkshopError(400, 'invalid_segments', 'Provide at least one planned range')
    spans = []
    for span in ranges:
        if not isinstance(span, list) or len(span) != 2:
            raise WorkshopError(400, 'invalid_segments', 'Each planned range requires two endpoints')
        spans.append(check_word_range(span[0], span[1], len(revision.words)))
    db.executemany('''
        INSERT INTO segments(run_id, start, end) VALUES (?, ?, ?)
        ON CONFLICT(run_id, start, end) DO NOTHING
    ''', ((run_id, start, end) for start, end in spans))
    return get_run_segments(db, run_id)


def check_claim_span(db, run_id, start, end):
    planned = get_run_segments(db, run_id)
    if not any(segment.start <= start and end <= segment.end for segment in planned):
        raise WorkshopError(400, 'unplanned_range', 'The claim must fit inside one planned segment',
                            run_id=run_id, range=[start, end])
