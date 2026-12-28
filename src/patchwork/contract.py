"""Stable failures and strict JSON at the model boundary."""

import hashlib
import json


class Blocked(Exception):
    """A policy stop with a safe reason code."""


class InvalidResponse(Blocked):
    """A malformed response may be corrected once."""


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strict_json(text: str):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise InvalidResponse("INVALID_JSON")
        return obj

    def reject(_):
        raise InvalidResponse("INVALID_JSON")

    try:
        return json.loads(text, object_pairs_hook=unique, parse_constant=reject)
    except (ValueError, RecursionError):
        raise InvalidResponse("INVALID_JSON") from None
