import base64

from audition.storage import (
    find_receipt,
    first_receipt_for_take,
    get_audition,
    list_positions,
    load_approved_entries,
)
from audition.validation import (
    ensure_current_revision,
    require_position,
    require_request_id,
    take_for_position,
)
from chapter.revisions import WorkshopError, get_head_id, require_id
from takes.lookup import get_take

# 全工坊统一公布的试听口径：'hold' 保留已试听录次，'replace' 允许换录后重听。
AUDITION_POLICY = 'hold'


def open_audition(db, chapter_id, revision_id, take_ids):
    if not isinstance(take_ids, list) or not take_ids:
        raise WorkshopError(400, 'invalid_selection', 'take_ids must be a nonempty array')
    revision = ensure_current_revision(db, chapter_id, revision_id)
    word_count = len(revision.words)
    if len(take_ids) != word_count:
        raise WorkshopError(400, 'invalid_selection',
                            'take_ids must list one take for every word position',
                            word_count=word_count)
    audition_id = db.execute(
        'INSERT INTO auditions(chapter_id, revision_id, policy, status) VALUES (?, ?, ?, ?)',
        (chapter_id, revision_id, AUDITION_POLICY, 'open'),
    ).lastrowid
    for position, take_id in enumerate(take_ids):
        take = take_for_position(db, take_id, chapter_id, revision_id, position)
        db.execute(
            'INSERT INTO audition_positions(audition_id, position, take_id) VALUES (?, ?, ?)',
            (audition_id, position, take.take_id),
        )
    return {'audition_id': audition_id, 'policy': AUDITION_POLICY}


def replace_take(db, audition_id, position, take_id):
    require_id(audition_id, 'audition_id')
    audition = get_audition(db, audition_id)
    if audition['status'] != 'open':
        raise WorkshopError(409, 'audition_closed',
                            'Audition is no longer open for replacements',
                            audition_id=audition_id, audition_status=audition['status'])
    positions = list_positions(db, audition_id)
    require_position(position, len(positions))
    current = positions[position]
    take = take_for_position(db, take_id, audition['chapter_id'], audition['revision_id'], position)
    if take.take_id == current['take_id']:
        return {'audition_id': audition_id, 'position': position, 'take_id': take.take_id}
    if audition['policy'] == 'hold' and first_receipt_for_take(
        db, audition_id, position, current['take_id']
    ) is not None:
        raise WorkshopError(409, 'audition_position_heard',
                            'The hold policy keeps takes at positions already auditioned',
                            audition_id=audition_id, position=position)
    db.execute(
        'UPDATE audition_positions SET take_id = ? WHERE audition_id = ? AND position = ?',
        (take.take_id, audition_id, position),
    )
    return {'audition_id': audition_id, 'position': position, 'take_id': take.take_id}


def hear_take(db, audition_id, position, request_id):
    require_id(audition_id, 'audition_id')
    audition = get_audition(db, audition_id)
    positions = list_positions(db, audition_id)
    require_position(position, len(positions))
    require_request_id(request_id)
    stored = find_receipt(db, audition_id, request_id)
    if stored is not None:
        if stored['position'] != position:
            raise WorkshopError(409, 'audition_request_conflict',
                                'request_id is already bound to another position',
                                audition_id=audition_id, request_id=request_id)
        return {
            'audition_id': audition_id,
            'position': position,
            'take_id': stored['take_id'],
            'sample': base64.b64encode(stored['sample']).decode('ascii'),
            'receipt_id': stored['receipt_id'],
        }
    if audition['status'] != 'open':
        raise WorkshopError(409, 'audition_closed',
                            'Only replays of earlier receipts remain available',
                            audition_id=audition_id, audition_status=audition['status'])
    current = positions[position]
    receipt_id = db.execute('''
        INSERT INTO audition_receipts(audition_id, request_id, position, take_id, sample)
        VALUES (?, ?, ?, ?, ?)
    ''', (audition_id, request_id, position, current['take_id'], current['sample'])).lastrowid
    return {
        'audition_id': audition_id,
        'position': position,
        'take_id': current['take_id'],
        'sample': base64.b64encode(current['sample']).decode('ascii'),
        'receipt_id': receipt_id,
    }


def approve_audition(db, audition_id):
    require_id(audition_id, 'audition_id')
    get_audition(db, audition_id)
    positions = list_positions(db, audition_id)
    missing = []
    for position in sorted(positions):
        if first_receipt_for_take(db, audition_id, position, positions[position]['take_id']) is None:
            missing.append(position)
    if missing:
        raise WorkshopError(409, 'audition_incomplete',
                            'Every position needs a hearing for its current take',
                            audition_id=audition_id, missing_positions=missing)
    updated = db.execute(
        "UPDATE auditions SET status = 'approved' WHERE audition_id = ? AND status = 'open'",
        (audition_id,),
    )
    if updated.rowcount != 1:
        audition = get_audition(db, audition_id)
        raise WorkshopError(409, 'audition_closed',
                            'Audition is no longer open for approval',
                            audition_id=audition_id, audition_status=audition['status'])
    return {'audition_id': audition_id}


def abandon_audition(db, audition_id):
    require_id(audition_id, 'audition_id')
    get_audition(db, audition_id)
    updated = db.execute(
        "UPDATE auditions SET status = 'abandoned' WHERE audition_id = ? AND status = 'open'",
        (audition_id,),
    )
    if updated.rowcount != 1:
        audition = get_audition(db, audition_id)
        raise WorkshopError(409, 'audition_closed',
                            'Audition is no longer open to abandon',
                            audition_id=audition_id, audition_status=audition['status'])
    return {'audition_id': audition_id}


def dispatch_audition(db, body):
    action = body.get('action')
    if action == 'open':
        return 201, open_audition(db, body.get('chapter_id'), body.get('revision_id'), body.get('take_ids'))
    if action == 'replace':
        return 200, replace_take(db, body.get('audition_id'), body.get('position'), body.get('take_id'))
    if action == 'hear':
        return 200, hear_take(db, body.get('audition_id'), body.get('position'), body.get('request_id'))
    if action == 'approve':
        return 200, approve_audition(db, body.get('audition_id'))
    if action == 'abandon':
        return 200, abandon_audition(db, body.get('audition_id'))
    raise WorkshopError(400, 'invalid_action', 'Unknown audition action')


def ensure_audition_publishable(db, chapter_id, revision_id, audition_id):
    """Resolve an audition sheet request and return the frozen per-position entries."""
    require_id(audition_id, 'audition_id')
    audition = get_audition(db, audition_id)
    if audition['chapter_id'] != chapter_id or audition['revision_id'] != revision_id:
        raise WorkshopError(409, 'audition_mismatch',
                            'Audition belongs to a different chapter or revision',
                            audition_id=audition_id)
    if get_head_id(db, chapter_id) != revision_id:
        raise WorkshopError(409, 'stale_revision', 'Only the current revision can be issued',
                            current_revision_id=get_head_id(db, chapter_id))
    if audition['status'] != 'approved':
        raise WorkshopError(409, 'audition_not_approved',
                            'Only successfully submitted auditions can be issued',
                            audition_id=audition_id, audition_status=audition['status'])
    entries = []
    for position, take_id, receipt_id in load_approved_entries(db, audition_id):
        try:
            take = get_take(db, take_id)
        except WorkshopError as error:
            if error.body['error'] != 'take_not_found':
                raise
            take = None
        if take is None or (take.chapter_id, take.revision_id, take.start, take.end) != (
            chapter_id, revision_id, position, position + 1
        ):
            raise WorkshopError(409, 'audition_take_mismatch',
                                'Audition take no longer matches the revision position',
                                audition_id=audition_id, position=position, take_id=take_id)
        entries.append((position, take, receipt_id))
    return entries
