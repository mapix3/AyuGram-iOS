import argparse
import hashlib
import io
import json
import plistlib
import py_compile
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path, PurePosixPath

VERSION = '3.11'
MODULES = 'Swiftgram/AyuPython/Modules'
SCHEMA = 'submodules/TelegramApi/swift_scheme.tl'
FOLDER = 'AyuPython'
SEARCH = ['modules.zip', 'python311.zip', 'lib-dynload', 'packages.zip']
FILES = ['modules.zip', 'python311.zip', 'packages.zip', 'cacert.pem', 'telegram.tl']

SUPPORT = {
    'sha256': '6981c9ad95f1b0fd4d3bf55f26579b3ef38b8449031799a13e0922fa0f0f0f74',
    'urls': [
        'https://briefcase-support.s3.amazonaws.com/python/3.11/iOS/Python-3.11-iOS-support.b16.tar.gz',
        'https://github.com/beeware/Python-Apple-support/releases/download/3.11-b16/Python-3.11-iOS-support.b16.tar.gz',
    ],
}

PYPI = 'https://files.pythonhosted.org/packages/'
PACKAGES = {
    'd6f88de62e1d4e38ecb1077eb9724cd0eff29d2a08ca16a401e9b9e93f117cf9': '88/c6/92fcd42f1ba33e1184263f25bfabf3d27c383410470f169e4b8163bf9c17/beautifulsoup4-4.15.0-py3-none-any.whl',
    '7422df25243767b9877031a2248cb14d09ddac9beee846f4cef3d5c9191d488f': '6d/39/5eec3296860b94ac20bb8ed807725b88f6adfab3f343df592afd975f5f86/certifi-2026.11.20-py3-none-any.whl',
    '96e268b0cbda016ac519513294fcd17032264085b600abaac58b93049477e132': 'd2/0d/07ab8eb9b7015274353eac2add4067bde1ab1b51912bbae505392905eedd/charset_normalizer-3.5.3-py3-none-any.whl',
    '6df6eab9b264c0f2092a6e386b33610e1684a25e27925ecebe25e3d97cbf3525': '08/ae/f24b3aac56ba91a29c9d3a31c07a9ad4e9eb500e5d212742bb6d348edaef/cssselect-1.6.0-py3-none-any.whl',
    '5ec8d7bb44b16c98414a6a95e20cb150f3cbfc3cac65edc14773288c7a937376': '42/b0/b709cc33ccb0288f41f2d92dfd754d2ccf925cb9277a66effbc132cd004c/elementpath-5.1.4-py3-none-any.whl',
    '31a31af1332d71003834bba75d6ace36b5c68932a27e803d745d3fb0e78988e4': '30/a7/caf58945e4b58d65a2e1600a58874c054186ed409c4ea39de423a0862dcb/idna-3.22-py3-none-any.whl',
    '81383611a09c1bc0b08b76e0fd5829d7c6824c65b27a6aee339da133f4233ea2': 'ba/7b/5504f91c9c2733f693d7759e50ede5d27119d4da7e5836c46d3b5ff81d56/packaging-26.4-py3-none-any.whl',
    '0a4ff1cc504d5eb9d6b29df2b701379809d9a98a6d30c09a0ae135feb9b3b5f4': 'e8/84/61687654a726c5a28b92f74c70745ee9bf769167e0222135399fe183abbe/pyyaml-6.0.5.tar.gz',
    '2a0d60c172f83ac6ab31e4554906c0f3b3588d37b5cb939b1c061f4907e278e0': 'a0/f4/c67b0b3f1b9245e8d266f0f112c500d50e5b4e83cb6f3b71b6528104182a/requests-2.34.2-py3-none-any.whl',
    '8596eb8967d744174820280fa62b4542a2e955bfaccca73ed8a13c6eb8e9b502': '66/87/5ed59e1d0290564e2027ed066c52b059892c4637741337fc0967183c8d4d/soupsieve-2.10-py3-none-any.whl',
    '481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8': '49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/typing_extensions-4.16.0-py3-none-any.whl',
    '0a10eec6e13ef16b627fabed9a5f2ba61a62b1c67f327305f4e7e412a70b4aec': '0a/66/9a06c2227fedfd4919f0eaaa8b94377d9730882a7e4f95823c9a331ab5e1/tzdata-2026.6-py2.py3-none-any.whl',
    '12e17a1ecf5a4b92c85b50e43c624b039033bf0ffadb98f77cd8e53fa57b0435': '2a/6c/4df62db7d535c9b55abf7dfc92f86f15234eb82f7f45ce9ffc2be9f70743/urllib3-2.8.1-py3-none-any.whl',
}

SKIPPED_EXTENSIONS = {
    '_testcapi', '_testbuffer', '_testimportmultiple', '_testmultiphase', '_testclinic', '_testinternalcapi', '_ctypes_test', '_xxtestfuzz',
    'xxlimited', 'xxlimited_35', '_ctypes', '_crypt', '_dbm', 'termios', '_xxsubinterpreters',
}
SKIPPED_STDLIB = {
    'test', 'idlelib', 'lib2to3', 'ensurepip', 'tkinter', 'turtledemo', 'turtle.py', 'pydoc_data', 'curses', 'venv', 'site-packages', 'ctypes',
    'distutils/command', 'distutils/tests', 'unittest/test', 'antigravity.py', 'this.py', '__phello__', '__hello__.py', '_ios_support.py', 'webbrowser.py', '_bootsubprocess.py', '_aix_support.py',
}

_PREFIX = 'Python.xcframework/'
_STDLIB = _PREFIX + 'lib/python' + VERSION + '/'
_SLICE = _PREFIX + 'ios-arm64/lib-arm64/python' + VERSION + '/'
_FRAMEWORK = _PREFIX + 'ios-arm64/Python.framework/'
_TEMPLATE = _PREFIX + 'build/iOS-dylib-Info-template.plist'


def skipped(relative):
    parts = PurePosixPath(relative).parts
    return '__pycache__' in parts or any('/'.join(parts[:count]) in SKIPPED_STDLIB for count in range(1, len(parts) + 1))


def fetch(urls, digest, attempts=4, wait=5.0, opener=None):
    opener = opener or (lambda url: urllib.request.urlopen(url, timeout=120))
    failure = None
    for attempt in range(attempts):
        for url in urls:
            try:
                with opener(url) as response:
                    data = response.read()
            except OSError as error:
                failure = url + ': ' + str(error)
                continue
            found = hashlib.sha256(data).hexdigest()
            if found == digest:
                print('Downloaded ' + url.rsplit('/', 1)[-1] + ' (' + str(len(data)) + ' bytes)', flush=True)
                return data
            failure = url + ': unexpected checksum ' + found
        if attempt + 1 < attempts:
            time.sleep(wait * (attempt + 1))
    raise ValueError('Cannot download ' + str(failure))


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def inside(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or '\\' in name:
        raise ValueError('Unexpected path in an archive: ' + name)
    return str(path)


def pack(folder, target, label):
    if sys.version_info[:2] != tuple(map(int, VERSION.split('.'))):
        raise SystemExit('Python ' + VERSION + ' is required, this is ' + sys.version.split()[0])
    folder = Path(folder)
    with tempfile.TemporaryDirectory() as temporary, zipfile.ZipFile(target, 'w', zipfile.ZIP_STORED) as archive:
        compiled = Path(temporary) / 'module.pyc'
        for path in sorted(folder.rglob('*')):
            relative = path.relative_to(folder)
            if path.is_dir() or '__pycache__' in relative.parts:
                continue
            if path.suffix == '.py':
                py_compile.compile(str(path), str(compiled), label + '/' + relative.as_posix(), doraise=True, optimize=0, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
                relative, data = relative.with_suffix('.pyc'), compiled.read_bytes()
            else:
                data = path.read_bytes()
            entry = zipfile.ZipInfo(relative.as_posix(), (1980, 1, 1, 0, 0, 0))
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)


def support(data, work, stage):
    binaries = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
        for member in archive:
            name = inside(member.name)
            if not member.isfile():
                continue
            if name.startswith(_STDLIB):
                relative = name[len(_STDLIB):]
                if relative == 'LICENSE.txt':
                    write(stage / FOLDER / 'licenses/Python.txt', archive.extractfile(member).read())
                elif relative.endswith('.py') and not skipped(relative):
                    write(work / 'stdlib' / relative, archive.extractfile(member).read())
            elif name.startswith(_SLICE):
                relative = name[len(_SLICE):]
                if relative.startswith('lib-dynload/'):
                    file = relative[len('lib-dynload/'):]
                    if file.endswith('.so') and file.split('.')[0] not in SKIPPED_EXTENSIONS:
                        binaries[file] = archive.extractfile(member).read()
                elif relative.endswith('.py'):
                    write(work / 'stdlib' / relative, archive.extractfile(member).read())
            elif name in (_FRAMEWORK + 'Python', _FRAMEWORK + 'Info.plist'):
                write(stage / 'Frameworks/Python.framework' / name[len(_FRAMEWORK):], archive.extractfile(member).read())
            elif name == _TEMPLATE:
                write(work / 'template.plist', archive.extractfile(member).read())
    for file, content in sorted(binaries.items()):
        module = file.split('.')[0]
        folder = 'Frameworks/' + module + '.framework'
        marker = FOLDER + '/lib-dynload/' + file[:-len('.so')] + '.fwork'
        write(stage / folder / module, content)
        write(stage / folder / (module + '.origin'), (marker + '\n').encode())
        write(stage / marker, (folder + '/' + module + '\n').encode())
        info = plistlib.loads((work / 'template.plist').read_bytes())
        info['CFBundleExecutable'] = module
        write(stage / folder / 'Info.plist', plistlib.dumps(info))
    for path in stage.glob('Frameworks/*.framework/*'):
        if path.name == path.parent.stem:
            path.chmod(0o755)


def packages(archives, work, stage):
    target = work / 'packages'
    for name, data in archives.items():
        if name.endswith('.whl'):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                entries = [(inside(item.filename), archive.read(item)) for item in archive.infolist() if not item.is_dir()]
        else:
            with tarfile.open(fileobj=io.BytesIO(data), mode='r:gz') as archive:
                entries = [(inside(item.name), archive.extractfile(item).read()) for item in archive if item.isfile()]
            root = entries[0][0].split('/')[0]
            title = re.match(r'(.+)-([0-9][^-]*)$', root)
            moved = []
            for path, content in entries:
                relative = path[len(root) + 1:]
                if relative.startswith('lib/yaml/'):
                    moved.append((relative[len('lib/'):], content))
                elif relative == 'PKG-INFO':
                    moved.append((title.group(1) + '-' + title.group(2) + '.dist-info/METADATA', content))
                elif relative == 'LICENSE':
                    moved.append((title.group(1) + '-' + title.group(2) + '.dist-info/LICENSE', content))
            entries = moved
        for path, content in entries:
            information = re.match(r'([^/]+)-[^/-]+\.dist-info/(.*)$', path)
            if information is not None:
                if information.group(2) == 'METADATA':
                    write(target / path, content)
                elif re.search(r'(^|/)(LICEN[CS]E|COPYING|NOTICE)', information.group(2)):
                    title = information.group(1) + ('' if 'LICENSE' in path.rsplit('/', 1)[-1] else '-' + path.rsplit('/', 1)[-1].split('.')[0])
                    write(stage / FOLDER / 'licenses' / (title + '.txt'), content)
            elif path == 'certifi/cacert.pem':
                write(stage / FOLDER / 'cacert.pem', content)
            elif path.startswith('certifi/'):
                continue
            elif path.endswith('.py') or path.startswith('tzdata/'):
                write(target / path, content)
            elif re.search(r'\.(so|pyd|dylib)$', path):
                raise ValueError('A bundled package has native code: ' + path)


def compiler(python):
    try:
        version = subprocess.run([str(python), '-I', '-c', 'import sys; print("%d.%d" % sys.version_info[:2])'], check=True, stdout=subprocess.PIPE, text=True).stdout.strip()
    except OSError as error:
        raise ValueError('Python ' + VERSION + ' is required to compile the plugin runtime: ' + str(error))
    if version != VERSION:
        raise ValueError('Python ' + VERSION + ' is required to compile the plugin runtime, found ' + version)
    return lambda folder, target, label: subprocess.run([str(python), '-I', str(Path(__file__).resolve()), 'pack', str(folder), str(target), label], check=True)


def prepare(source, stage, python=None, download=fetch, packer=None):
    source, stage = Path(source), Path(stage)
    packer = packer or compiler(python or 'python' + VERSION)
    if not (source / MODULES).is_dir():
        raise ValueError('The plugin runtime is missing: ' + MODULES)
    shutil.rmtree(stage, ignore_errors=True)
    with tempfile.TemporaryDirectory() as temporary:
        work = Path(temporary)
        support(download(SUPPORT['urls'], SUPPORT['sha256']), work, stage)
        packages({path.rsplit('/', 1)[-1]: download([PYPI + path], digest) for digest, path in PACKAGES.items()}, work, stage)
        shutil.copytree(source / MODULES, work / 'modules', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for folder, name in (('modules', 'modules.zip'), ('stdlib', 'python311.zip'), ('packages', 'packages.zip')):
            packer(work / folder, stage / FOLDER / name, name)
        shutil.copyfile(source / SCHEMA, stage / FOLDER / 'telegram.tl')
    check(stage)
    return stage


def extensions(root):
    return sorted((Path(root) / FOLDER / 'lib-dynload').glob('*.fwork'))


def check(root):
    root = Path(root)
    missing = [name for name in FILES if not (root / FOLDER / name).is_file() or not (root / FOLDER / name).stat().st_size]
    if missing:
        raise ValueError('The plugin runtime is incomplete: ' + ', '.join(missing))
    markers = extensions(root)
    if not (root / 'Frameworks/Python.framework/Python').is_file() or not markers:
        raise ValueError('Python.framework is missing from the plugin runtime')
    for marker in markers:
        binary = root / marker.read_text().strip()
        if not binary.is_file() or not (binary.parent / 'Info.plist').is_file():
            raise ValueError('A Python module has no framework: ' + marker.name)
        if (root / (binary.parent / (binary.name + '.origin')).read_text().strip()) != marker:
            raise ValueError('A Python framework points to the wrong place: ' + binary.name)
        if plistlib.loads((binary.parent / 'Info.plist').read_bytes()).get('CFBundleExecutable') != binary.name:
            raise ValueError('A Python framework has a wrong Info.plist: ' + binary.name)
    return len(markers)


def install(app, stage):
    app, stage = Path(app), Path(stage)
    identifier = plistlib.loads((app / 'Info.plist').read_bytes())['CFBundleIdentifier']
    check(stage)
    if (app / FOLDER).exists():
        raise ValueError('The app already has a folder named ' + FOLDER)
    shutil.copytree(stage / FOLDER, app / FOLDER)
    for framework in sorted((stage / 'Frameworks').glob('*.framework')):
        target = app / 'Frameworks' / framework.name
        if target.exists():
            raise ValueError('The app already has ' + framework.name)
        shutil.copytree(framework, target)
        if framework.stem != 'Python':
            info = plistlib.loads((target / 'Info.plist').read_bytes())
            info['CFBundleIdentifier'] = (identifier + '.' + framework.stem).replace('_', '-')
            (target / 'Info.plist').write_bytes(plistlib.dumps(info))
    return check(app)


def verify(ipa):
    with zipfile.ZipFile(ipa) as archive:
        names = {item.filename: item.file_size for item in archive.infolist()}
        root = next((name[:-len(FOLDER + '/modules.zip')] for name in names if re.fullmatch(r'Payload/[^/]+\.app/' + FOLDER + r'/modules\.zip', name)), None)
        if root is None:
            raise ValueError('The IPA has no ' + FOLDER)
        for name in [FOLDER + '/' + file for file in FILES] + ['Frameworks/Python.framework/Python', 'Frameworks/Python.framework/Info.plist']:
            if not names.get(root + name):
                raise ValueError('The IPA has no ' + name)
        markers = [name for name in names if name.startswith(root + FOLDER + '/lib-dynload/') and name.endswith('.fwork')]
        for marker in markers:
            binary = archive.read(marker).decode().strip()
            if not names.get(root + binary) or not names.get(root + binary.rsplit('/', 1)[0] + '/Info.plist'):
                raise ValueError('The IPA has no ' + binary)
        if not markers:
            raise ValueError('The IPA has no Python modules')
        with zipfile.ZipFile(io.BytesIO(archive.read(root + FOLDER + '/modules.zip'))) as modules:
            if '_ayu_host.pyc' not in modules.namelist():
                raise ValueError('The IPA has no plugin runtime')
    return {'python': VERSION, 'modules': len(markers)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    commands = parser.add_subparsers(dest='command', required=True)
    packing = commands.add_parser('pack')
    packing.add_argument('folder')
    packing.add_argument('target')
    packing.add_argument('label')
    preparing = commands.add_parser('prepare')
    preparing.add_argument('--source', type=Path, required=True)
    preparing.add_argument('--stage', type=Path, required=True)
    preparing.add_argument('--python')
    options = parser.parse_args()
    if options.command == 'pack':
        pack(options.folder, options.target, options.label)
    else:
        result = prepare(options.source.resolve(), options.stage.resolve(), options.python)
        print(json.dumps({'stage': str(result), 'modules': len(extensions(result)), 'files': {path.name: path.stat().st_size for path in sorted((result / FOLDER).iterdir()) if path.is_file()}}, indent=2))
