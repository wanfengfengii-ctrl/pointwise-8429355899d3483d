import json
from dataclasses import dataclass

from chapter.revisions import WorkshopError, require_id
from review.scopes import ApprovalScope, capture_approval_scope
from takes.lookup import get_take


@dataclass(frozen=True, slots=True)
class ReviewDecision:
    review_id: int
    take_id: int
    verdict: str
    scope: ApprovalScope

    def as_json(self):
        return {'review_id': self.review_id, 'take_id': self.take_id,
                'verdict': self.verdict, 'source': self.scope.source()}


def install_review_tables(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS reviews (
            review_id INTEGER PRIMARY KEY,
            take_id INTEGER NOT NULL REFERENCES takes(take_id),
            verdict TEXT NOT NULL CHECK (verdict IN ('approved', 'declined')),
            origin_ids TEXT NOT NULL
        )
    ''')
    db.execute('CREATE INDEX IF NOT EXISTS review_take_verdict ON reviews(take_id, verdict, review_id)')


def review_take(db, take_id, verdict):
    if verdict not in ('approved', 'declined'):
        raise WorkshopError(400, 'invalid_verdict', 'Verdict must be approved or declined')
    take = get_take(db, take_id)
    scope = capture_approval_scope(db, take)
    review_id = db.execute('INSERT INTO reviews(take_id, verdict, origin_ids) VALUES (?, ?, ?)',
                           (take_id, verdict, json.dumps(scope.origin_ids))).lastrowid
    return ReviewDecision(review_id, take_id, verdict, scope)


_REVIEW_WITH_SOURCE = '''
    SELECT d.review_id, d.take_id, d.verdict, d.origin_ids, c.claim_id,
           r.chapter_id, c.revision_id, c.start, c.end
      FROM reviews AS d JOIN takes AS t USING (take_id)
      JOIN claims AS c USING (claim_id) JOIN runs AS r USING (run_id)
'''


def _read_decision(row):
    scope = ApprovalScope(row['claim_id'], row['chapter_id'], row['revision_id'], row['start'], row['end'],
                          tuple(json.loads(row['origin_ids'])))
    return ReviewDecision(row['review_id'], row['take_id'], row['verdict'], scope)


def get_review(db, review_id):
    require_id(review_id, 'review_id')
    row = db.execute(_REVIEW_WITH_SOURCE + ' WHERE d.review_id = ?', (review_id,)).fetchone()
    if row is None:
        raise WorkshopError(404, 'review_not_found', 'Review does not exist', review_id=review_id)
    return _read_decision(row)


def list_approved_takes(db, chapter_id):
    rows = db.execute(_REVIEW_WITH_SOURCE + '''
        WHERE r.chapter_id = ? AND d.review_id IN (
            SELECT MIN(review_id) FROM reviews WHERE verdict = 'approved' GROUP BY take_id
        )
        ORDER BY d.review_id
    ''', (chapter_id,))
    return [_read_decision(row) for row in rows]
