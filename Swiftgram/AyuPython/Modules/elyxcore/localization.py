import re

import _ayu
from elyxcore.utils import Callback, Callback2, Callback3, CallbackReturn, ELYX_ID, LazyDict, OnClickListener, Runnable, dlog, gen, java_names

__getattr__ = java_names(__name__)
_FALLBACK = "en"


def _code(value):
    return re.split(r"[-_]", str(value or _FALLBACK).lower())[0] or _FALLBACK


def _walk(table, key):
    if key in table:
        return table[key]
    found = table
    for part in str(key).split("."):
        if not isinstance(found, dict) or part not in found:
            return None
        found = found[part]
    return found


class Strings(LazyDict):
    def __init__(self, all_strings=None):
        super().__init__()
        object.__setattr__(self, "all_strings", {str(name).lower(): values if isinstance(values, dict) else {} for name, values in (all_strings or {}).items()})

    @staticmethod
    def get_current_language():
        return _code(_ayu.state["language"])

    def _tables(self, locale=None):
        tables = self.all_strings
        wanted = str(locale or _ayu.state["language"] or _FALLBACK).lower().replace("-", "_")
        names = [wanted, wanted.replace("_", "-"), _code(wanted), _FALLBACK] + list(tables)
        return [tables[name] for name in dict.fromkeys(names) if name in tables]

    def _find(self, key, locale=None):
        for table in self._tables(locale):
            found = _walk(table, key)
            if found is not None:
                return found
        return None

    def __getitem__(self, key):
        found = self._find(key)
        return key if found is None else found

    def __setitem__(self, key, value):
        self.all_strings.setdefault(self.get_current_language(), {})[key] = value

    def __delitem__(self, key):
        self.all_strings.get(self.get_current_language(), {}).pop(key, None)

    def __contains__(self, key):
        return self._find(key) is not None

    def _merged(self):
        out = {}
        for table in reversed(self._tables()):
            out.update(table)
        return out

    def __iter__(self):
        return iter(self._merged())

    def __len__(self):
        return len(self._merged())

    def __bool__(self):
        return any(self.all_strings.values())

    def __repr__(self):
        return "Strings(" + repr(self._merged()) + ")"

    def keys(self):
        return self._merged().keys()

    def values(self):
        return self._merged().values()

    def items(self):
        return self._merged().items()

    def get(self, key, default=None, **values):
        found = self._find(key)
        if found is None:
            return str(key) if default is None else default
        return self._format(found, (), values)

    def get_with_locale(self, key, default=None, locale=None):
        found = self._find(key, locale)
        if found is None:
            return str(key) if default is None else default
        return found

    @staticmethod
    def _format(value, args, kwargs):
        if not isinstance(value, str) or not args and not kwargs:
            return value
        try:
            if args and not kwargs and "{" not in value and "%" in value:
                return value % args
            return value.format(*args, **kwargs)
        except (KeyError, IndexError, ValueError, TypeError) as error:
            _ayu.log("warn", "String \"" + value[:80] + "\" was not formatted: " + type(error).__name__ + " " + str(error))
            return value

    def __call__(self, key, *args, default=None, locale=None, **kwargs):
        return self._format(self.get_with_locale(key, default, locale), args, kwargs)

    @staticmethod
    def pluralization_string(number, words):
        words = [str(word) for word in words]
        if not words:
            return ""
        count = abs(int(number))
        if len(words) < 3:
            word = words[0] if count == 1 else words[-1]
        elif count % 10 == 1 and count % 100 != 11:
            word = words[0]
        elif 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14:
            word = words[1]
        else:
            word = words[2]
        for mark in ("{number}", "{count}", "{n}", "{}", "%d", "%s"):
            word = word.replace(mark, str(number))
        return word

    def pluralize(self, number, key):
        found = self[key]
        if isinstance(found, dict):
            other = found.get("other", found.get("many", ""))
            words = [found.get("one", other), found.get("few", other), found.get("many", other)] if "few" in found or "many" in found else [found.get("one", other), other]
        elif isinstance(found, (list, tuple)):
            words = found
        else:
            words = str(found).split("|")
        return self.pluralization_string(number, words)

    def fill(self, text):
        return re.sub(r"\{([A-Za-z_][\w.-]*)\}", lambda found: str(self.get(found.group(1))), str(text))


strings = Strings({})
