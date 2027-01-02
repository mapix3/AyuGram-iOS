import ast
import dis
import importlib.machinery
import importlib.util
import os
import re
import sys
import types

import _ayu_elyx
import _ayu_forgery

_FIELDS = {
    "id": "id",
    "name": "name",
    "description": "description",
    "author": "author",
    "version": "version",
    "icon": "icon",
    "min_version": "minVersion",
    "app_version": "minVersion"
}


def _literal(node):
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _literal(node.left), _literal(node.right)
        return left + right if isinstance(left, str) and isinstance(right, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(str(part.value) for part in node.values if isinstance(part, ast.Constant))
    try:
        return ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        return None


def metadata(tree):
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            targets, value = node.targets, node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            targets, value = [node.target], node.value
        else:
            continue
        for target in targets:
            if isinstance(target, ast.Name) and target.id.startswith("__") and target.id.endswith("__"):
                found = _literal(value)
                if found is not None:
                    out[target.id[2:-2]] = found
    return out


def _guarded(tree):
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Try) and node.handlers:
            for child in node.body:
                out.update(id(item) for item in ast.walk(child) if isinstance(item, (ast.Import, ast.ImportFrom)))
    return out


def imports(tree):
    out = []
    skipped = _guarded(tree)
    for node in ast.walk(tree):
        if id(node) in skipped:
            continue
        if isinstance(node, ast.Import):
            out.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            out.append(node.module.split(".")[0])
    return list(dict.fromkeys(out))


def _letters(name):
    return re.sub(r"[^a-z0-9]", "", str(name).lower())


def missing(names, own, requirements=()):
    out = []
    listed = [_letters(re.split(r"[\s<>=!~;\[(@]", str(item).strip(), maxsplit=1)[0]) for item in requirements]
    for name in names:
        if name in own or name in sys.modules or name in sys.builtin_module_names or any(_letters(name) in item for item in listed):
            continue
        try:
            found = importlib.util.find_spec(name) is not None
        except Exception:
            found = False
        if not found:
            out.append(name)
    return out


def _subclasses(tree):
    return [node.name for node in tree.body if isinstance(node, ast.ClassDef) and any(isinstance(base, (ast.Name, ast.Attribute)) for base in node.bases)]


def source(text, name="main.py"):
    tree = ast.parse(text, name)
    values = metadata(tree)
    info = {}
    for key, field in _FIELDS.items():
        if values.get(key) is not None and not info.get(field):
            info[field] = str(values[key])
    info["requirements"] = _ayu_elyx.requirements(values.get("requirements"))
    requires = values.get("requires") or values.get("dependencies")
    info["requires"] = [str(item) for item in requires] if isinstance(requires, (list, tuple, dict)) else _ayu_elyx.requirements(requires)
    info["plugin"] = bool(_subclasses(tree)) or bool(info.get("id"))
    return info, tree


def _files(root):
    for folder, folders, names in os.walk(root):
        folders[:] = [name for name in folders if name not in _ayu_elyx.SKIPPED]
        for name in names:
            yield os.path.join(folder, name)


def _own(root):
    out = set()
    for path in _files(root):
        name, kind = os.path.splitext(os.path.relpath(path, root))
        if kind in (".py", ".pyc") + _ayu_elyx.DATA:
            out.update(part for part in name.split(os.sep) if part != "__init__")
    return out


def _code(path):
    name = os.path.basename(path)
    return importlib.machinery.SourcelessFileLoader(name, path).get_code(name)


def compiled(code):
    out = []
    pending = [code]
    while pending:
        current = pending.pop()
        pending.extend(item for item in current.co_consts if isinstance(item, types.CodeType))
        guarded = [(item.start, item.end) for item in dis._parse_exception_table(current)]
        steps = [step for step in dis.get_instructions(current) if step.opname != "EXTENDED_ARG"]
        for index, step in enumerate(steps):
            if step.opname == "IMPORT_NAME" and step.argval and not (index > 1 and steps[index - 2].argval) and not any(start <= step.offset < end for start, end in guarded):
                out.append(step.argval.split(".")[0])
    return list(dict.fromkeys(out))


def _wheels(root):
    import zipfile
    out = set()
    for path in _ayu_elyx.wheels(root):
        try:
            with zipfile.ZipFile(path) as archive:
                out.update(name.split("/")[0].removesuffix(".py") for name in archive.namelist())
        except zipfile.BadZipFile:
            continue
    return out


def folder(root):
    info = _ayu_elyx.describe(root)
    entry = os.path.join(root, info["entry"])
    needed = []
    info["plugin"] = entry.endswith(".pyc")
    for path in sorted(_files(root), key=lambda item: item != entry):
        if path.endswith(".pyc"):
            try:
                needed += compiled(_code(path))
            except (ImportError, EOFError, ValueError, TypeError) as error:
                raise ValueError(os.path.relpath(path, root) + ": " + str(error)) from error
        elif path.endswith(".py"):
            with open(path, encoding="utf-8-sig") as file:
                text = file.read()
            if path == entry:
                found, tree = source(text, info["entry"])
                info["plugin"] = found["plugin"] or bool(info.get("id"))
                info["requirements"] = info["requirements"] or found["requirements"]
            else:
                tree = ast.parse(text, os.path.relpath(path, root))
            needed += imports(tree)
    info["missing"] = missing(list(dict.fromkeys(needed)), _own(root) | _wheels(root) | set(info["requires"]) | {info["id"]}, info["requirements"])
    info["forgery"] = _ayu_forgery.folder(root)
    return info


def file(path):
    with open(path, "rb") as stream:
        text = stream.read().decode("utf-8-sig", "replace")
    info, tree = source(text, os.path.basename(path))
    info["missing"] = missing(imports(tree), set(info["requires"]) | {info.get("id")}, info["requirements"])
    info["forgery"] = _ayu_forgery.scan(tree)
    return info
