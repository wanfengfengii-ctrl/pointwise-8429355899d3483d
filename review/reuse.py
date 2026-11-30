from dataclasses import dataclass

from chapter.reading import get_revision
from review.decisions import list_approved_takes
from review.projection import index_word_positions, project_scope
from review.scopes import ApprovalScope


@dataclass(frozen=True, slots=True)
class AvailableTake:
    take_id: int
    approval_id: int
    start: int
    end: int
    scope: ApprovalScope

    def sort_key(self):
        return self.start, self.end, self.take_id, self.approval_id

    def as_json(self):
        return {
            'take_id': self.take_id,
            'approval_id': self.approval_id,
            'range': [self.start, self.end],
            'source': self.scope.source(),
        }


def available_takes(db, chapter_id, revision_id):
    revision = get_revision(db, chapter_id, revision_id)
    positions = index_word_positions(revision.words)
    candidates = []
    for decision in list_approved_takes(db, chapter_id):
        projection = project_scope(decision.scope.origin_ids, positions)
        if projection.span is not None:
            start, end = projection.span
            candidates.append(AvailableTake(decision.take_id, decision.review_id, start, end, decision.scope))
    return sorted(candidates, key=AvailableTake.sort_key)
