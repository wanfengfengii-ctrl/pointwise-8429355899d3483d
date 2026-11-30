from dataclasses import dataclass

from chapter.revisions import WorkshopError, require_id
from review.reuse import AvailableTake, available_takes
from takes.lookup import get_take


@dataclass(frozen=True, slots=True)
class Selection:
    usable: tuple[AvailableTake, ...]
    unavailable: tuple[dict, ...]


def _unavailable_choice(db, take_id):
    try:
        take = get_take(db, take_id)
    except WorkshopError as error:
        if error.body['error'] != 'take_not_found':
            raise
        return {'take_id': take_id, 'reason': 'take_not_found'}
    return {'take_id': take_id, 'reason': 'not_applicable', 'source': take.source()}


def resolve_selections(db, chapter_id, revision_id, take_ids):
    if not isinstance(take_ids, list):
        raise WorkshopError(400, 'invalid_selection', 'take_ids must be an array')
    for take_id in take_ids:
        require_id(take_id, 'take_id')
    candidates = {take.take_id: take for take in available_takes(db, chapter_id, revision_id)}
    usable = []
    unavailable = []
    for take_id in take_ids:
        if take_id in candidates:
            usable.append(candidates[take_id])
        else:
            unavailable.append(_unavailable_choice(db, take_id))
    return Selection(tuple(usable), tuple(unavailable))
