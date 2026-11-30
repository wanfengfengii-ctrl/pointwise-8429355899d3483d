from chapter.reading import get_revision
from chapter.revisions import WorkshopError, get_head_id, require_id
from takes.lookup import get_take


def require_position(position, word_count):
    if type(position) is not int or not 0 <= position < word_count:
        raise WorkshopError(400, 'invalid_position', 'Expected a word position inside the revision',
                            word_count=word_count)
    return position


def require_request_id(request_id):
    if not isinstance(request_id, str) or not request_id:
        raise WorkshopError(400, 'invalid_request_id', 'request_id must be a nonempty string')
    return request_id


def ensure_current_revision(db, chapter_id, revision_id):
    revision = get_revision(db, chapter_id, revision_id)
    head_id = get_head_id(db, chapter_id)
    if head_id != revision_id:
        raise WorkshopError(409, 'stale_revision', 'Only the current revision can be auditioned',
                            current_revision_id=head_id)
    return revision


def take_for_position(db, take_id, chapter_id, revision_id, position):
    require_id(take_id, 'take_id')
    take = get_take(db, take_id)
    if (take.chapter_id, take.revision_id, take.start, take.end) != (
        chapter_id, revision_id, position, position + 1
    ):
        raise WorkshopError(409, 'audition_take_mismatch',
                            'Take must come from the matching single-word claim of this revision',
                            take_id=take_id, position=position)
    return take
