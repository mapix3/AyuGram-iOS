import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import uuid
import zipfile

import _ayu

INDEX = "https://pypi.org/pypi/"
HOSTS = ("https://files.pythonhosted.org/", "https://pypi.org/")
LIMIT = 32 * 1024 * 1024
TOTAL = 96 * 1024 * 1024
COUNT = 48
MARK = ".requirements.json"
NATIVE = (".so", ".pyd", ".dylib", ".dll")
SOURCES = (".c", ".cc", ".cpp", ".pyx", ".rs", ".f90")
SKIPPED = {"debugpy", "pip", "setuptools", "wheel", "chaquopy", "exteragram-utils"}
PROVIDED = {"pillow": "PIL", "lxml": "lxml", "beautifulsoup4": "bs4", "bs4": "bs4", "pyyaml": "yaml", "requests": "requests", "packaging": "packaging", "urllib3": "urllib3", "certifi": "certifi", "idna": "idna", "charset-normalizer": "charset_normalizer", "soupsieve": "soupsieve", "typing-extensions": "typing_extensions", "cssselect": "cssselect", "elementpath": "elementpath"}


class Failed(Exception):
    pass


def _provided(name):
    from packaging.utils import canonicalize_name
    return canonicalize_name(name) in SKIPPED or canonicalize_name(name) in PROVIDED


def wanted(requirements):
    from packaging.requirements import InvalidRequirement, Requirement
    out = []
    for item in requirements or ():
        try:
            requirement = Requirement(str(item))
        except InvalidRequirement:
            raise Failed("wrong requirement: " + str(item))
        if requirement.marker is not None and not requirement.marker.evaluate({"extra": ""}):
            continue
        if not _provided(requirement.name):
            out.append(requirement)
    return out


def _mark(requirements, wheels):
    return sorted(str(item) for item in requirements) + sorted(os.path.basename(path) + ":" + str(os.path.getsize(path)) for path in wheels)


def ready(root, requirements, wheels=()):
    needed = _mark(wanted(requirements), wheels)
    if not needed:
        return True
    try:
        with open(os.path.join(root, "site-packages", MARK), encoding="utf-8") as file:
            return json.load(file) == needed
    except (OSError, ValueError):
        return False


def _fetch(url, digest):
    import requests
    if not url.startswith(HOSTS):
        raise Failed("unexpected address: " + url)
    with requests.get(url, timeout=30, stream=True) as response:
        if response.status_code != 200:
            raise Failed("PyPI answered " + str(response.status_code))
        out = bytearray()
        for chunk in response.iter_content(65536):
            out += chunk
            if len(out) > LIMIT:
                raise Failed("the package is too large: " + url.rsplit("/", 1)[-1])
    if digest and hashlib.sha256(out).hexdigest() != digest:
        raise Failed("the checksum does not match: " + url.rsplit("/", 1)[-1])
    return bytes(out)


def _pure(filename):
    from packaging.utils import InvalidWheelFilename, parse_wheel_filename
    try:
        tags = parse_wheel_filename(filename)[3]
    except InvalidWheelFilename:
        return False
    allowed = {"py3", "py311", "cp311"} | {"py3" + str(minor) for minor in range(12)}
    return any(tag.platform == "any" and tag.interpreter in allowed for tag in tags)


def _choose(requirement):
    from packaging.specifiers import InvalidSpecifier, SpecifierSet
    from packaging.version import InvalidVersion, Version
    import requests
    response = requests.get(INDEX + requirement.name + "/json", timeout=30)
    if response.status_code == 404:
        raise Failed("there is no package " + requirement.name + " on PyPI")
    if response.status_code != 200:
        raise Failed("PyPI answered " + str(response.status_code))
    python = ".".join(str(part) for part in sys.version_info[:3])
    versions = []
    for text, files in (response.json().get("releases") or {}).items():
        try:
            version = Version(text)
        except InvalidVersion:
            continue
        usable = []
        for item in files:
            try:
                if item.get("yanked") or (item.get("requires_python") and python not in SpecifierSet(item["requires_python"])):
                    continue
            except InvalidSpecifier:
                pass
            usable.append(item)
        if usable:
            versions.append((version, usable))
    allowed = set(requirement.specifier.filter([version for version, files in versions]))
    binary = False
    for version, files in sorted(versions, key=lambda entry: entry[0], reverse=True):
        if version not in allowed:
            continue
        for item in files:
            if item["packagetype"] == "bdist_wheel" and _pure(item["filename"]):
                return version, item
        if any(item["packagetype"] == "bdist_wheel" for item in files):
            binary = True
        archive = next((item for item in files if item["packagetype"] == "sdist" and item["filename"].endswith((".tar.gz", ".zip"))), None)
        if archive is not None and not binary:
            return version, archive
    raise Failed(requirement.name + (" is a binary package, it cannot run on iOS" if binary else " has no suitable version"))


def _wheel(data, target):
    names = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        listed = archive.infolist()
        if any(item.filename.endswith(NATIVE) for item in listed):
            raise Failed("the package contains native code")
        for item in listed:
            parts = item.filename.split("/")
            if parts[0].endswith(".data"):
                if len(parts) < 3 or parts[1] not in ("purelib", "platlib"):
                    continue
                item.filename = "/".join(parts[2:])
            if item.filename and not item.is_dir():
                archive.extract(item, target)
                names.append(item.filename)
    for name in names:
        if name.endswith(".dist-info/METADATA"):
            from email.parser import HeaderParser
            with open(os.path.join(target, name), encoding="utf-8") as file:
                return HeaderParser().parse(file).get_all("Requires-Dist") or []
    return []


def _members(data, filename):
    if filename.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            return {item.filename: archive.read(item) for item in archive.infolist() if not item.is_dir()}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        return {item.name: archive.extractfile(item).read() for item in archive.getmembers() if item.isfile()}


def _source(data, filename, target):
    members = {}
    for name, content in _members(data, filename).items():
        parts = name.split("/")[1:]
        if parts and ".." not in parts:
            members["/".join(parts)] = content
    if any(name.endswith(SOURCES) for name in members):
        raise Failed("the package contains native code")
    tops = next((content.decode("utf-8").split() for name, content in members.items() if name.endswith(".egg-info/top_level.txt")), None)
    needs = next((content.decode("utf-8") for name, content in members.items() if name.endswith(".egg-info/requires.txt")), "")
    prefix = "src/" if any(name.startswith("src/") and name.endswith(".py") for name in members) else ""
    if not tops:
        tops = sorted({name[len(prefix):].split("/")[0] for name in members if name.startswith(prefix) and name.count("/") == prefix.count("/") + 1 and name.endswith("/__init__.py")} - {"tests", "test", "docs", "examples"})
    copied = 0
    for top in tops:
        for name, content in members.items():
            if name == prefix + top + ".py" or name.startswith(prefix + top + "/"):
                path = os.path.join(target, name[len(prefix):])
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as file:
                    file.write(content)
                copied += 1
    if not copied:
        raise Failed(filename + " cannot be unpacked without a build")
    return [line for line in needs.partition("[")[0].splitlines() if line.strip()]


def _bundled(paths, staging, done):
    from packaging.requirements import Requirement
    from packaging.utils import InvalidWheelFilename, canonicalize_name, parse_wheel_filename
    out = []
    for path in paths:
        name = os.path.basename(path)
        try:
            title, version = parse_wheel_filename(name)[:2]
        except InvalidWheelFilename:
            _ayu.log("warn", "skipped " + name + ": the file name is wrong")
            continue
        with open(path, "rb") as file:
            data = file.read()
        try:
            if not _pure(name):
                raise Failed("it is a binary package, it cannot run on iOS")
            found = _wheel(data, staging)
        except (Failed, zipfile.BadZipFile) as error:
            _ayu.log("warn", "skipped " + name + ": " + str(error))
            continue
        done[canonicalize_name(title)] = str(version)
        _ayu.log("info", "unpacked " + name)
        out += [item for item in (Requirement(text) for text in found) if item.marker is None or item.marker.evaluate({"extra": ""})]
    return out


def install(root, requirements, wheels=()):
    needed = wanted(requirements)
    if not needed and not wheels:
        return []
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    site = os.path.join(root, "site-packages")
    staging = os.path.join(root, ".site-" + uuid.uuid4().hex)
    os.makedirs(staging)
    done = {}
    total = 0
    try:
        pending = list(needed) + _bundled(wheels, staging, done)
        while pending:
            requirement = pending.pop(0)
            name = canonicalize_name(requirement.name)
            if name in done or _provided(name):
                continue
            if len(done) >= COUNT:
                raise Failed("too many packages")
            version, item = _choose(requirement)
            data = _fetch(item["url"], (item.get("digests") or {}).get("sha256"))
            total += len(data)
            if total > TOTAL:
                raise Failed("the packages are too large")
            filename = item["filename"]
            found = _wheel(data, staging) if filename.endswith(".whl") else _source(data, filename, staging)
            done[name] = str(version)
            _ayu.log("info", "installed " + requirement.name + " " + str(version))
            for text in found:
                dependency = Requirement(text)
                extras = requirement.extras or {""}
                if dependency.marker is None or any(dependency.marker.evaluate({"extra": extra}) for extra in extras):
                    pending.append(dependency)
        with open(os.path.join(staging, MARK), "w", encoding="utf-8") as file:
            json.dump(_mark(needed, wheels), file)
        shutil.rmtree(site, ignore_errors=True)
        os.replace(staging, site)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return sorted(done.items())
