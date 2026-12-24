import ast
import dis
import importlib.machinery
import os
import re
import types

import _ayu_codec

MONEY = (
    "stargift", "uniquegift", "themegift", "giftstars", "giftton", "giftpremium", "giftcode", "prizestars", "giveaway", "starsbalance", "starsrevenue", "starsstatus", "starstransaction",
    "starssubscription", "starsrating", "starsamount", "starstonamount", "starstopup", "starsgiftoption", "groupcallstars", "starref", "payment", "paidmedia", "paidmessages", "paidreaction",
    "collectible", "wallet", "tonconnect", "suggestedpost", "boost", "invoice"
)
_WORDS = re.compile("|".join(MONEY), re.I)
_LOOKUPS = {"jclass", "find_class", "findClass", "forName", "loadClass", "findClassIfExists", "findClassOrNull"}
_BUILDERS = {"newInstance", "getDeclaredConstructor", "getConstructor", "__new__", "__call__"}
_REQUESTED = {
    "invoice", "mediaAreaStarGift", "paidReactionPrivacyAnonymous", "paidReactionPrivacyDefault", "paidReactionPrivacyPeer", "paymentRequestedInfo", "premiumGiftCodeOption", "shareThemeGift",
    "starGiftAttributeIdBackdrop", "starGiftAttributeIdModel", "starGiftAttributeIdPattern", "starsAmount", "starsSubscriptionPricing", "starsTonAmount", "suggestedPost", "userWallet", "walletOwnershipProof"
}


class Forged(Exception):
    def __init__(self, names):
        super().__init__("the plugin builds fake gifts, payments or balances: " + ", ".join(names))
        self.names = names


def served(path):
    parts = [part for part in re.split(r"[.$/]", path) if part]
    if not parts or _WORDS.search(parts[-1]) is None:
        return ""
    outer = parts[-2] if len(parts) > 1 else ""
    if not (parts[-1].startswith("TL_") or outer == "TLRPC" or outer.startswith("TL_")):
        return ""
    found = _ayu_codec.find(parts[-1], outer)
    if found is None:
        return ""
    names = [name for name in (_ayu_codec.load().types.get(found[0], ()) if found[1] else (found[0],)) if not _ayu_codec.is_method(name)]
    return found[0] if any(name not in _REQUESTED and not name.split(".")[-1].startswith("input") for name in names) else ""


def _text(node):
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else ""
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _text(node.left) + _text(node.right)
    if isinstance(node, ast.JoinedStr):
        return "".join(_text(part) for part in node.values)
    return ""


def _path(node, aliases):
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = _path(node.value, aliases)
        if not base:
            return ""
        return base if node.attr in _BUILDERS else base + "." + node.attr
    if isinstance(node, ast.Call):
        name = node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id if isinstance(node.func, ast.Name) else ""
        name = aliases.get(name, name).split(".")[-1]
        if name in _LOOKUPS:
            return next((found for found in (_text(item) for item in node.args) if found), "")
        if name == "getattr" and len(node.args) > 1:
            base, last = _path(node.args[0], aliases), _text(node.args[1])
            return base + "." + last if base and last else ""
        if isinstance(node.func, ast.Attribute) and node.func.attr in _BUILDERS:
            return _path(node.func.value, aliases)
    return ""


def _aliases(tree):
    out = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for item in node.names:
                out[item.asname or item.name] = node.module + "." + item.name
        elif isinstance(node, ast.Import):
            for item in node.names:
                if item.asname:
                    out[item.asname] = item.name
    for _ in range(2):
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and not isinstance(node.value, ast.Name):
                path = _path(node.value, out)
                if path and _WORDS.search(path):
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            out[target.id] = path
                        elif isinstance(target, ast.Attribute):
                            out[target.attr] = path
    return out


def scan(tree):
    aliases = _aliases(tree)
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            places = [node.func]
        elif isinstance(node, ast.ClassDef):
            places = node.bases
        else:
            continue
        for place in places:
            path = _path(place, aliases)
            if isinstance(place, ast.Attribute) and isinstance(place.value, ast.Name) and place.value.id in ("self", "cls"):
                path = aliases.get(place.attr, path)
            name = served(path) if path else ""
            if name and name not in out:
                out.append(name)
    return out


def source(text, name="main.py"):
    return scan(ast.parse(text, name)) if _WORDS.search(text) else []


def _join(base, name):
    return base + "." + name if base else ""


def _called(code, aliases):
    stack = []

    def take():
        return stack.pop() if stack else ("", "")
    for step in dis.get_instructions(code):
        name, value = step.opname, step.argval
        if name in ("PRECALL", "KW_NAMES", "RESUME", "NOP", "CACHE", "EXTENDED_ARG", "MAKE_CELL", "COPY_FREE_VARS"):
            continue
        if name == "PUSH_NULL":
            stack.append(("", ""))
        elif name.startswith("LOAD_") and name.endswith(("GLOBAL", "NAME", "FAST", "DEREF", "CLASSDEREF", "CLOSURE")):
            if name == "LOAD_GLOBAL" and step.arg & 1:
                stack.append(("", ""))
            stack.append((aliases.get(value, value), ""))
        elif name == "LOAD_CONST":
            stack.append(("", value if isinstance(value, str) else ""))
        elif name == "LOAD_ATTR":
            stack.append((_join(take()[0], value), ""))
        elif name == "LOAD_METHOD":
            base = take()[0]
            stack.append((aliases.get(value, "") if base in ("self", "cls") else base if value in _BUILDERS else _join(base, value), ""))
            stack.append(("", ""))
        elif name == "IMPORT_NAME":
            take()
            take()
            stack.append((value, ""))
        elif name == "IMPORT_FROM":
            stack.append((_join(stack[-1][0] if stack else "", value), ""))
        elif name in ("STORE_NAME", "STORE_GLOBAL", "STORE_FAST", "STORE_DEREF", "STORE_ATTR"):
            if name == "STORE_ATTR":
                take()
            path = take()[0]
            if path and path != value and "." in path:
                aliases[value] = path
        elif name == "LOAD_BUILD_CLASS":
            stack.append(("__build_class__", ""))
        elif name == "CALL":
            given = [take() for _ in range(step.arg)][::-1]
            places = [item[0] for item in (take(), take()) if item[0]]
            title = next((item.split(".")[-1] for item in places), "")
            if title in _LOOKUPS:
                stack.append((next((item[1] for item in given if item[1]), ""), ""))
                continue
            if title == "getattr" and len(given) > 1 and given[1][1]:
                stack.append((_join(given[0][0], given[1][1]), ""))
                continue
            if title == "__build_class__":
                places = [item[0] for item in given[2:]]
            yield from places
            stack.append((places[0] if places and title in _BUILDERS else "", ""))
        else:
            effect = dis.stack_effect(step.opcode, step.arg, jump=False)
            for _ in range(-effect):
                take()
            stack.extend([("", "")] * max(0, effect))


def compiled(code):
    pending = [code]
    codes = []
    while pending:
        current = pending.pop()
        codes.append(current)
        pending.extend(item for item in current.co_consts if isinstance(item, types.CodeType))
    if not any(_WORDS.search(str(item)) for current in codes for item in current.co_names + current.co_consts):
        return []
    out = []
    aliases = {}
    for _ in range(2):
        for current in codes:
            for path in _called(current, aliases):
                name = served(path) if path else ""
                if name and name not in out:
                    out.append(name)
    return out


def folder(root):
    out = []
    for place, folders, names in os.walk(root):
        folders[:] = [name for name in folders if name not in ("files", "site-packages", "__pycache__")]
        for name in names:
            path = os.path.join(place, name)
            try:
                if name.endswith(".py"):
                    with open(path, "rb") as file:
                        found = source(file.read().decode("utf-8-sig", "replace"), name)
                elif name.endswith(".pyc"):
                    found = compiled(importlib.machinery.SourcelessFileLoader(name, path).get_code(name))
                else:
                    continue
            except (SyntaxError, ValueError, RecursionError, ImportError, EOFError, TypeError):
                continue
            out.extend(item for item in found if item not in out)
    return out
