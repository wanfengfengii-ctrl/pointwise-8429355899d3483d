import json

from chapter.revisions import WorkshopError, require_id
from production.issue import IssuedSheet


def get_sheet(db, sheet_id):
    require_id(sheet_id, 'sheet_id')
    row = db.execute('SELECT chapter_id, revision_id, words FROM sheets WHERE sheet_id = ?',
                     (sheet_id,)).fetchone()
    if row is None:
        raise WorkshopError(404, 'sheet_not_found', 'Sheet does not exist', sheet_id=sheet_id)
    lines = db.execute('SELECT frozen_line FROM sheet_lines WHERE sheet_id = ? ORDER BY line_number',
                       (sheet_id,))
    return IssuedSheet(sheet_id, row['chapter_id'], row['revision_id'], tuple(json.loads(row['words'])),
                       tuple(json.loads(line['frozen_line']) for line in lines))
