from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class WordOccurrence:
    origin_id: int
    text: str


def install_origin_table(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS word_origins (
            origin_id INTEGER PRIMARY KEY,
            text TEXT NOT NULL CHECK (length(CAST(text AS BLOB)) > 0)
        )
    ''')


def allocate_occurrences(db, words):
    occurrences = []
    for text in words:
        origin = db.execute('INSERT INTO word_origins(text) VALUES (?)', (text,))
        occurrences.append(WordOccurrence(origin.lastrowid, text))
    return tuple(occurrences)
