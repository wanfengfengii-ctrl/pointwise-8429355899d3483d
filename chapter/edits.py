from chapter.reading import check_word_range, get_current_revision, require_words
from chapter.revisions import WorkshopError, check_base_revision, commit_revision
from chapter.word_origins import allocate_occurrences


def _check_boundary(at, length):
    if type(at) is not int or not 0 <= at <= length:
        raise WorkshopError(400, 'invalid_boundary', 'Expected a word boundary in the base revision',
                            word_count=length)


def apply_edit(db, original, action, *, start=None, end=None, at=None, words=None):
    length = len(original)
    if action == 'insert':
        if start is not None or end is not None:
            raise WorkshopError(400, 'invalid_edit', 'Insert accepts at and words')
        _check_boundary(at, length)
        inserted = allocate_occurrences(db, require_words(words))
        return original[:at] + inserted + original[at:]
    if action not in ('move', 'copy', 'delete'):
        raise WorkshopError(400, 'invalid_action', 'Unknown chapter edit action')
    if words is not None or (action == 'delete' and at is not None):
        raise WorkshopError(400, 'invalid_edit', 'Unexpected fields for this edit action')
    check_word_range(start, end, length)
    selected = original[start:end]
    remaining = original[:start] + original[end:]
    if action == 'delete':
        return remaining
    _check_boundary(at, length)
    if action == 'copy':
        copied = allocate_occurrences(db, [word.text for word in selected])
        return original[:at] + copied + original[at:]
    if start <= at <= end:
        return original
    destination = at if at < start else at - (end - start)
    return remaining[:destination] + selected + remaining[destination:]


def edit_chapter(db, chapter_id, base_revision_id, action, *, start=None, end=None, at=None, words=None):
    base = get_current_revision(db, chapter_id)
    check_base_revision(base_revision_id, base.revision_id)
    edited = apply_edit(db, base.words, action, start=start, end=end, at=at, words=words)
    return commit_revision(db, chapter_id, base_revision_id, edited)
