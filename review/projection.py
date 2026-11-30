from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ScopeProjection:
    status: str
    span: tuple[int, int] | None = None


def index_word_positions(words):
    return {word.origin_id: position for position, word in enumerate(words)}


def project_scope(origin_ids, positions):
    if not origin_ids or any(origin_id not in positions for origin_id in origin_ids):
        return ScopeProjection('missing')
    target = [positions[origin_id] for origin_id in origin_ids]
    start = target[0]
    end = start + len(target)
    if any(position != expected for expected, position in enumerate(target, start)):
        return ScopeProjection('interrupted')
    return ScopeProjection('applicable', (start, end))
