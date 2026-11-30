from dataclasses import dataclass

from chapter.reading import get_fragment
from takes.lookup import Take


@dataclass(frozen=True, slots=True)
class ApprovalScope:
    claim_id: int
    chapter_id: str
    revision_id: int
    start: int
    end: int
    origin_ids: tuple[int, ...]

    def source(self):
        return {
            'claim_id': self.claim_id,
            'chapter_id': self.chapter_id,
            'revision_id': self.revision_id,
            'range': [self.start, self.end],
        }


def capture_approval_scope(db, take: Take):
    original = get_fragment(db, take.chapter_id, take.revision_id, take.start, take.end)
    return ApprovalScope(take.claim_id, original.chapter_id, original.revision_id, original.start,
                         original.end, tuple(word.origin_id for word in original.words))
