from chapter.reading import require_label, require_words
from chapter.revisions import create_initial_revision
from chapter.word_origins import allocate_occurrences


def import_chapter(db, chapter_id, words):
    require_label(chapter_id, 'chapter_id')
    require_words(words)
    return create_initial_revision(db, chapter_id, allocate_occurrences(db, words))
