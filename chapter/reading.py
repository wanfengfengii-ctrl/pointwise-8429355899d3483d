from dataclasses import dataclass

from chapter.revisions import WorkshopError, get_head_id, load_revision, require_id
from chapter.word_origins import WordOccurrence


@dataclass(frozen=True, slots=True)
class ChapterFragment:
    chapter_id: str
    revision_id: int
    start: int
    end: int
    words: tuple[WordOccurrence, ...]


def require_label(value, field):
    if not isinstance(value, str) or not value.strip():
        raise WorkshopError(400, 'invalid_label', f'{field} must contain text')
    return value


def require_words(value):
    if not isinstance(value, list) or not value or any(
        not isinstance(word, str) or not word for word in value
    ):
        raise WorkshopError(400, 'invalid_words', 'words must be a nonempty array of nonempty strings')
    return value


def check_word_range(start, end, length):
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= length:
        raise WorkshopError(400, 'invalid_range', 'Expected a nonempty half-open range inside the revision',
                            word_count=length)
    return start, end


def get_revision(db, chapter_id, revision_id):
    require_label(chapter_id, 'chapter_id')
    require_id(revision_id, 'revision_id')
    snapshot = load_revision(db, revision_id)
    if snapshot is None or snapshot.chapter_id != chapter_id:
        raise WorkshopError(404, 'revision_not_found', 'Revision does not belong to this chapter',
                            chapter_id=chapter_id, revision_id=revision_id)
    return snapshot


def get_current_revision(db, chapter_id):
    require_label(chapter_id, 'chapter_id')
    return get_revision(db, chapter_id, get_head_id(db, chapter_id))


def get_fragment(db, chapter_id, revision_id, start, end):
    snapshot = get_revision(db, chapter_id, revision_id)
    check_word_range(start, end, len(snapshot.words))
    return ChapterFragment(chapter_id, revision_id, start, end, snapshot.words[start:end])
