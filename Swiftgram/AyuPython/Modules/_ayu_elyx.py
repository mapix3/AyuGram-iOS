import importlib
import json
import os
import re

import _ayu

REFMAPS = ("refmap.yml", "refmap.yaml", "refmap.json")
METADATA = ("metainfo.yml", "metainfo.yaml", "metainfo.json", "meta.yml", "meta.yaml", "meta.json")
SKIPPED = ("files", "site-packages", "__pycache__")
DATA = (".json", ".yml", ".yaml")
_LANGUAGE = re.compile(r"(?:^|[_./-])([a-z]{2,3}(?:[-_][a-zA-Z]{2,4})?)\.(?:ya?ml|json)$")
_CODE = re.compile(r"[a-z]{2,3}(?:[-_][a-zA-Z]{2,4})?$")
_NAMES = {
    "metainfo": ("metainfo", "meta", "metadata"),
    "main": ("main", "entry", "entrypoint", "entry_point", "module"),
    "assets": ("assets", "resources", "res"),
    "strings": ("strings", "localization", "localisation", "locales", "lang", "i18n"),
    "wheels": ("wheels", "libs", "libraries")
}


def parse(text, name=""):
    if name.lower().endswith(".json"):
        return json.loads(text)
    import yaml
    return yaml.safe_load(text)


def _inside(root, name):
    path = os.path.normpath(os.path.join(root, str(name)))
    if path != root and not path.startswith(root + os.sep):
        raise ValueError("a path leaves the plugin folder: " + str(name))
    return path


def _read(root, name):
    path = _inside(root, name)
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8-sig") as file:
        return parse(file.read(), path)


def _plain(values):
    out = {}
    for key, value in (values or {}).items():
        name = str(key)
        if name.startswith("__") and name.endswith("__") and len(name) > 4:
            name = name[2:-2]
        out[name] = value
    return out


def refmap(root):
    for name in REFMAPS:
        found = _read(root, name)
        if isinstance(found, dict):
            return _plain(found)
    return {}


def reference(references, kind):
    for name in _NAMES[kind]:
        value = references.get(name)
        if isinstance(value, dict) and kind != "strings":
            value = value.get("path") or value.get("file") or value.get("dir")
        if value:
            return value
    for value in references.values():
        if isinstance(value, dict):
            for name in _NAMES[kind]:
                if isinstance(value.get(name), (str, dict)) and value[name]:
                    return value[name]
    return None


def metadata(root):
    explicit = reference(refmap(root), "metainfo")
    for name in ((explicit,) if explicit else METADATA):
        found = _read(root, name)
        if isinstance(found, dict):
            return _plain(found)
    return None


def entry(root):
    references = refmap(root)
    explicit = reference(references, "main")
    names = []
    if explicit:
        explicit = str(explicit)
        names += [explicit, explicit.replace(".", "/") + ".py", os.path.join(explicit, "main.py"), os.path.join(explicit, "__init__.py")]
    place = os.path.dirname(str(reference(references, "metainfo") or ""))
    names += ["main.py", "__init__.py"] + ([os.path.join(place, "main.py"), os.path.join(place, "src", "main.py")] if place else []) + ["plugin/main.py", "src/main.py", "plugin/__init__.py"]
    for name in names:
        for path in (os.path.normpath(os.path.join(root, name)), os.path.normpath(os.path.join(root, name)) + "c"):
            if path.startswith(root + os.sep) and path.endswith((".py", ".pyc")) and os.path.isfile(path):
                return os.path.relpath(path, root)
    return None


def _table(tables, language, values):
    if isinstance(values, dict):
        inner = values.get(language)
        tables.setdefault(language.lower().replace("-", "_"), {}).update(inner if isinstance(inner, dict) else values)


def _languages(values):
    return isinstance(values, dict) and bool(values) and all(isinstance(value, dict) and _CODE.match(str(key)) for key, value in values.items())


def strings(root):
    tables = {}
    explicit = reference(refmap(root), "strings")
    if isinstance(explicit, dict):
        for language, name in explicit.items():
            _table(tables, str(language), name if isinstance(name, dict) else _ayu.guard(_read, root, name))
        return tables
    base = _inside(root, explicit) if explicit else root
    if os.path.isfile(base):
        values = _ayu.guard(_read, root, explicit)
        found = _LANGUAGE.search(os.path.basename(base))
        if _languages(values):
            for language, table in values.items():
                _table(tables, str(language), table)
        else:
            _table(tables, found.group(1) if found else "en", values)
        return tables
    for folder, folders, names in os.walk(base if os.path.isdir(base) else root):
        folders[:] = sorted(name for name in folders if name not in SKIPPED)
        for name in sorted(names):
            path = os.path.relpath(os.path.join(folder, name), root)
            lower = path.lower()
            if not lower.endswith(DATA) or not explicit and not any(word in lower for word in ("string", "local", "lang", "i18n")):
                continue
            found = _LANGUAGE.search(path)
            if found is not None:
                _table(tables, found.group(1), _ayu.guard(_read, root, path))
            elif os.path.splitext(name)[0].lower() in ("strings", "locales", "localization"):
                values = _ayu.guard(_read, root, path)
                if _languages(values):
                    for language, table in values.items():
                        _table(tables, str(language), table)
    return tables


def assets(root):
    explicit = reference(refmap(root), "assets")
    if explicit:
        return _inside(root, explicit)
    place = os.path.dirname(str(reference(refmap(root), "metainfo") or ""))
    names = ["assets", "res", "resources"] + ([os.path.join(place, name) for name in ("assets", "res", "resources")] if place else [])
    return next((path for path in (os.path.join(root, name) for name in names) if os.path.isdir(path)), os.path.join(root, "assets"))


def wheels(root):
    explicit = reference(refmap(root), "wheels")
    folder = _inside(root, explicit) if explicit else os.path.join(root, "wheels")
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder)) if name.endswith(".whl")]


def requirements(value):
    items = value.split(",") if isinstance(value, str) else value or ()
    return [str(item).strip() for item in items if str(item).strip()]


def roots(root, path):
    out = [os.path.dirname(path)]
    while out[-1] != root and out[-1].startswith(root + os.sep):
        out.append(os.path.dirname(out[-1]))
    return out if out[-1] == root else out + [root]


def load(root, identifier=None):
    from elyxcore.assets import Assets
    from elyxcore.localization import Strings
    from elyxcore.settings import SettingsController
    from elyxcore.utils import LazyDict
    texts = Strings(strings(root))
    metainfo = LazyDict({key: texts.fill(value) if isinstance(value, str) else value for key, value in (metadata(root) or {}).items()})
    metainfo.setdefault("version", "1.0.0")
    identifier = str(identifier or metainfo.get("id") or "")
    folder = Assets.optional(assets(root))
    return LazyDict({
        "metainfo": metainfo,
        "strings": texts,
        "localization": texts,
        "assets": folder,
        "settings": SettingsController(identifier),
        "refmap": LazyDict(refmap(root)),
        "id": identifier,
        "plugin_id": identifier,
        "dir_path": root,
        "path": root,
        "plugin": None
    })


def environment():
    found = _ayu.current().state.get("elyx")
    return {} if found is None else found


def import_module(name, package=None):
    name = str(name)
    space = _ayu.current()
    if name.startswith("."):
        return importlib.import_module(name, package or space.state["module"].__name__)
    if space.package is not None and not name.startswith(space.package.name) and space.package.holds(name):
        return importlib.import_module(space.package.name + "." + name)
    return importlib.import_module(name)


def describe(root):
    found = entry(root)
    values = load(root).metainfo
    if not values.get("id") or not values.get("name"):
        raise ValueError("metainfo has no id or name")
    if found is None:
        raise ValueError("the entry module is not found")
    requires = values.get("requires")
    return {
        "id": str(values["id"]),
        "name": str(values["name"]),
        "description": str(values.get("description") or ""),
        "author": str(values.get("author") or ""),
        "version": str(values.get("version")),
        "icon": str(values.get("icon") or ""),
        "minVersion": str(values.get("app_version") or values.get("min_version") or ""),
        "requirements": requirements(values.get("requirements")),
        "requires": [str(key) for key in requires] if isinstance(requires, (dict, list, tuple)) else requirements(requires),
        "entry": found
    }
