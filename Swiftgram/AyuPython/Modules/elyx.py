import _ayu_elyx

environment = _ayu_elyx.environment
get_environment = _ayu_elyx.environment
import_module = _ayu_elyx.import_module


def __getattr__(name):
    if name.startswith("__"):
        raise AttributeError(name)
    found = _ayu_elyx.environment()
    if name in found:
        return found[name]
    import elyxcore
    if name in elyxcore.__all__:
        return getattr(elyxcore, name)
    raise AttributeError("module 'elyx' has no attribute '" + name + "'")


def __dir__():
    import elyxcore
    return sorted(set(_ayu_elyx.environment()) | set(elyxcore.__all__))
