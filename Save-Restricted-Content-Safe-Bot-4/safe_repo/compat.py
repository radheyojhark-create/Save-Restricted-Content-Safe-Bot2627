from pyromod.types.identifier import Identifier


def _identifier_fields(identifier):
    annotations = getattr(identifier, "__annotations__", None)
    if annotations is None:
        annotations = getattr(type(identifier), "__annotations__", {})
    return annotations


def _matches(self, update):
    for field in _identifier_fields(self):
        pattern_value = getattr(self, field)
        update_value = getattr(update, field)

        if pattern_value is not None:
            if isinstance(update_value, list):
                if isinstance(pattern_value, list):
                    if not set(update_value).intersection(set(pattern_value)):
                        return False
                elif pattern_value not in update_value:
                    return False
            elif isinstance(pattern_value, list):
                if update_value not in pattern_value:
                    return False
            elif update_value != pattern_value:
                return False
    return True


def _count_populated(self):
    return sum(
        1 for field in _identifier_fields(self)
        if getattr(self, field) is not None
    )


def patch_pyromod_identifier():
    if hasattr(Identifier(), "__annotations__"):
        return
    Identifier.matches = _matches
    Identifier.count_populated = _count_populated