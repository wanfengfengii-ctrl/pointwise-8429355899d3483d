import base64
import binascii

from chapter.revisions import WorkshopError


def decode_sample(value):
    if not isinstance(value, str):
        raise WorkshopError(400, 'invalid_sample', 'Sample must be a Base64 string')
    try:
        sample = base64.b64decode(value, validate=True)
    except (ValueError, binascii.Error) as error:
        raise WorkshopError(400, 'invalid_sample', 'Sample has invalid Base64 encoding') from error
    if not sample:
        raise WorkshopError(400, 'empty_sample', 'Decoded sample must contain bytes')
    return sample
