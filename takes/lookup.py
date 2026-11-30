import base64
from dataclasses import dataclass

from chapter.revisions import WorkshopError, require_id
from takes.alternates import list_alternate_takes


@dataclass(frozen=True, slots=True)
class Take:
    take_id: int
    claim_id: int
    chapter_id: str
    revision_id: int
    start: int
    end: int
    sample: bytes
    previous_take_id: int | None

    def source(self):
        return {
            'claim_id': self.claim_id,
            'chapter_id': self.chapter_id,
            'revision_id': self.revision_id,
            'range': [self.start, self.end],
        }

    def as_json(self, *, include_sample=False):
        result = {'take_id': self.take_id, 'source': self.source(),
                  'previous_take_id': self.previous_take_id}
        if include_sample:
            result['sample'] = base64.b64encode(self.sample).decode('ascii')
        return result


def get_take(db, take_id):
    require_id(take_id, 'take_id')
    row = db.execute('''
        SELECT t.claim_id, t.sample, t.previous_take_id, r.chapter_id, c.revision_id, c.start, c.end
          FROM takes AS t JOIN claims AS c USING (claim_id) JOIN runs AS r USING (run_id)
         WHERE t.take_id = ?
    ''', (take_id,)).fetchone()
    if row is None:
        raise WorkshopError(404, 'take_not_found', 'Take does not exist', take_id=take_id)
    return Take(take_id, row['claim_id'], row['chapter_id'], row['revision_id'], row['start'], row['end'],
                row['sample'], row['previous_take_id'])


def get_take_alternates(db, take_id):
    take = get_take(db, take_id)
    return list_alternate_takes(db, take.claim_id, take.take_id)
