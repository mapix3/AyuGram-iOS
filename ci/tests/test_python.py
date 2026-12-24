import hashlib
import importlib.util
import io
from pathlib import Path
import plistlib
import re
import subprocess
import sys
import tarfile
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ayugram_python', ROOT / 'ci/ayugram_python.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


def tarball(entries):
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode='w:gz') as archive:
        for name, data in entries.items():
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    return target.getvalue()


def wheel(entries):
    target = io.BytesIO()
    with zipfile.ZipFile(target, 'w') as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return target.getvalue()


SUPPORT = {
    'Python.xcframework/build/iOS-dylib-Info-template.plist': plistlib.dumps({'CFBundleExecutable': '', 'CFBundleIdentifier': '', 'CFBundlePackageType': 'APPL'}),
    'Python.xcframework/ios-arm64/Python.framework/Python': b'binary',
    'Python.xcframework/ios-arm64/Python.framework/Info.plist': plistlib.dumps({'CFBundleExecutable': 'Python', 'CFBundleIdentifier': 'org.python.python'}),
    'Python.xcframework/ios-arm64/Python.framework/Headers/Python.h': b'header',
    'Python.xcframework/ios-arm64/lib-arm64/python3.11/_sysconfigdata__ios_arm64-iphoneos.py': b'build_time_vars = {}\n',
    'Python.xcframework/ios-arm64/lib-arm64/python3.11/lib-dynload/_ssl.cpython-311-iphoneos.so': b'ssl',
    'Python.xcframework/ios-arm64/lib-arm64/python3.11/lib-dynload/_codecs_cn.cpython-311-iphoneos.so': b'codecs',
    'Python.xcframework/ios-arm64/lib-arm64/python3.11/lib-dynload/_testcapi.cpython-311-iphoneos.so': b'test',
    'Python.xcframework/ios-arm64/lib-arm64/python3.11/lib-dynload/_ctypes.cpython-311-iphoneos.so': b'native',
    'Python.xcframework/ios-arm64_x86_64-simulator/Python.framework/Python': b'simulator',
    'Python.xcframework/lib/python3.11/LICENSE.txt': b'license',
    'Python.xcframework/lib/python3.11/json/__init__.py': b'value = 1\n',
    'Python.xcframework/lib/python3.11/unittest/mock.py': b'value = 2\n',
    'Python.xcframework/lib/python3.11/unittest/test/test_case.py': b'value = 3\n',
    'Python.xcframework/lib/python3.11/test/support/__init__.py': b'value = 4\n',
    'Python.xcframework/lib/python3.11/ctypes/__init__.py': b'value = 5\n',
}


def download(urls, digest):
    name = urls[0].rsplit('/', 1)[-1]
    if name.endswith('.b16.tar.gz'):
        return tarball(SUPPORT)
    if name.startswith('pyyaml'):
        return tarball({'pyyaml-6.0.5/PKG-INFO': b'Name: PyYAML', 'pyyaml-6.0.5/LICENSE': b'mit', 'pyyaml-6.0.5/lib/yaml/__init__.py': b'value = 6\n', 'pyyaml-6.0.5/yaml/_yaml.pyx': b'cython', 'pyyaml-6.0.5/setup.py': b'raise SystemExit'})
    title, version = name.split('-')[:2]
    folder = title if title != 'beautifulsoup4' else 'bs4'
    entries = {folder + '/__init__.py': b'value = 7\n', folder + '/py.typed': b'', title + '-' + version + '.dist-info/METADATA': b'Name: ' + title.encode(), title + '-' + version + '.dist-info/licenses/LICENSE': b'mit', title + '-' + version + '.dist-info/RECORD': b''}
    if title == 'certifi':
        entries['certifi/cacert.pem'] = b'certificates'
    if title == 'tzdata':
        entries['tzdata/zoneinfo/Europe/Kyiv'] = b'TZif'
    return wheel(entries)


class RuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.version = runtime.VERSION
        runtime.VERSION = '%d.%d' % sys.version_info[:2]
        cls.folder = tempfile.TemporaryDirectory()
        cls.stage = runtime.prepare(ROOT, Path(cls.folder.name) / 'stage', download=download, packer=runtime.pack)

    @classmethod
    def tearDownClass(cls):
        runtime.VERSION = cls.version
        cls.folder.cleanup()

    def names(self, name):
        with zipfile.ZipFile(self.stage / 'AyuPython' / name) as archive:
            self.assertEqual({item.compress_type for item in archive.infolist()}, {zipfile.ZIP_STORED})
            return set(archive.namelist())

    def app(self, root):
        app = Path(root) / 'Payload/Ayu.app'
        (app / 'Frameworks').mkdir(parents=True)
        (app / 'Info.plist').write_bytes(plistlib.dumps({'CFBundleIdentifier': 'org.example.ayu', 'CFBundleExecutable': 'Ayu'}))
        return app

    def archive(self, app, target, without=None):
        with zipfile.ZipFile(target, 'w') as archive:
            for path in sorted(app.rglob('*')):
                name = path.relative_to(app.parents[1]).as_posix()
                if path.is_file() and not (without and name.endswith(without)):
                    archive.write(path, name)
        return target

    def test_every_module_has_a_framework(self):
        self.assertEqual(sorted(path.name for path in (self.stage / 'Frameworks').iterdir()), ['Python.framework', '_codecs_cn.framework', '_ssl.framework'])
        self.assertEqual((self.stage / 'AyuPython/lib-dynload/_ssl.cpython-311-iphoneos.fwork').read_text(), 'Frameworks/_ssl.framework/_ssl\n')
        self.assertEqual((self.stage / 'Frameworks/_ssl.framework/_ssl.origin').read_text(), 'AyuPython/lib-dynload/_ssl.cpython-311-iphoneos.fwork\n')
        self.assertEqual((self.stage / 'Frameworks/_ssl.framework/_ssl').read_bytes(), b'ssl')
        self.assertFalse((self.stage / 'Frameworks/Python.framework/Headers').exists())

    def test_only_compiled_modules_are_packed(self):
        self.assertEqual(self.names('python311.zip'), {'json/__init__.pyc', 'unittest/mock.pyc', '_sysconfigdata__ios_arm64-iphoneos.pyc'})
        packages = self.names('packages.zip')
        self.assertTrue({'bs4/__init__.pyc', 'yaml/__init__.pyc', 'requests-2.34.2.dist-info/METADATA', 'pyyaml-6.0.5.dist-info/METADATA', 'tzdata/zoneinfo/Europe/Kyiv'} <= packages, packages)
        self.assertFalse([name for name in packages if name.startswith('certifi') and name.endswith('.pyc') or 'RECORD' in name or name.endswith('.pyx')])
        modules = self.names('modules.zip')
        self.assertEqual({path.relative_to(ROOT / runtime.MODULES).with_suffix('.pyc').as_posix() for path in (ROOT / runtime.MODULES).rglob('*.py')}, modules)
        self.assertTrue({'_ayu_host.pyc', 'base_plugin.pyc', 'ctypes/__init__.pyc', '_ios_support.pyc'} <= modules)
        self.assertEqual((self.stage / 'AyuPython/cacert.pem').read_bytes(), b'certificates')
        self.assertTrue({'Python.txt', 'requests.txt', 'pyyaml.txt', 'certifi.txt'} <= {path.name for path in (self.stage / 'AyuPython/licenses').iterdir()})

    def test_packed_modules_can_be_imported(self):
        code = 'import sys; sys.path[:0] = [sys.argv[1]]; import json; print(json.value, json.__file__)'
        output = subprocess.run([sys.executable, '-S', '-c', code, str(self.stage / 'AyuPython/python311.zip')], check=True, stdout=subprocess.PIPE, text=True).stdout
        self.assertTrue(output.startswith('1 ') and output.strip().endswith('python311.zip/json/__init__.pyc'), output)

    def test_app_gets_the_runtime_once(self):
        with tempfile.TemporaryDirectory() as temporary:
            app = self.app(temporary)
            self.assertEqual(runtime.install(app, self.stage), 2)
            info = plistlib.loads((app / 'Frameworks/_codecs_cn.framework/Info.plist').read_bytes())
            self.assertEqual((info['CFBundleExecutable'], info['CFBundleIdentifier']), ('_codecs_cn', 'org.example.ayu.-codecs-cn'))
            self.assertEqual(plistlib.loads((app / 'Frameworks/Python.framework/Info.plist').read_bytes())['CFBundleIdentifier'], 'org.python.python')
            with self.assertRaisesRegex(ValueError, 'already'):
                runtime.install(app, self.stage)
            self.assertEqual(runtime.verify(self.archive(app, Path(temporary) / 'good.ipa'))['modules'], 2)
            for name in ('_ssl.framework/_ssl', 'Python.framework/Python', 'cacert.pem', '_codecs_cn.framework/Info.plist', 'AyuPython/modules.zip'):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'has no'):
                    runtime.verify(self.archive(app, Path(temporary) / 'bad.ipa', name))

    def test_names_match_the_app(self):
        source = (ROOT / 'Swiftgram/SGSettingsUI/Sources/AyuGramPythonPaths.swift').read_text()
        search = re.search(r'search: \[(.*?)\]', source).group(1)
        self.assertEqual(re.findall(r'"([^"]+)"', search), runtime.SEARCH)
        for name in ('/AyuPython', '/telegram.tl', '/cacert.pem', '/Python.framework/Python'):
            self.assertIn(name + '"', source)

    def test_promised_packages_are_bundled(self):
        source = (ROOT / runtime.MODULES / '_ayu_pip.py').read_text()
        provided = dict(re.findall(r'"([\w.-]+)": "([\w.-]+)"', re.search(r'PROVIDED = \{(.*?)\}', source).group(1)))
        ours = {path.stem for path in (ROOT / runtime.MODULES).iterdir()}
        titles = {re.split(r'-\d', path.rsplit('/', 1)[-1])[0].replace('_', '-').lower() for path in runtime.PACKAGES.values()}
        for name, module in provided.items():
            self.assertTrue(module in ours or name in titles or name == 'bs4', name)


class SourceTests(unittest.TestCase):
    def test_tests_and_tools_are_left_out(self):
        for name in ('test/support/__init__.py', 'idlelib/run.py', 'unittest/test/test_case.py', 'distutils/command/build.py', 'ctypes/__init__.py', 'turtle.py', 'json/__pycache__/x.py'):
            self.assertTrue(runtime.skipped(name), name)
        for name in ('unittest/mock.py', 'distutils/version.py', 'testing.py', 'json/tool.py', 'multiprocessing/pool.py', 'encodings/idna.py'):
            self.assertFalse(runtime.skipped(name), name)

    def test_downloads_are_verified(self):
        good = b'content'
        answers = {'https://a/x': b'changed', 'https://b/x': good}
        digest = hashlib.sha256(good).hexdigest()
        self.assertEqual(runtime.fetch(['https://a/x', 'https://b/x'], digest, opener=lambda url: io.BytesIO(answers[url])), good)
        with self.assertRaisesRegex(ValueError, 'unexpected checksum'):
            runtime.fetch(['https://a/x'], digest, attempts=2, wait=0, opener=lambda url: io.BytesIO(answers[url]))

        def broken(url):
            raise OSError('no network')
        with self.assertRaisesRegex(ValueError, 'no network'):
            runtime.fetch(['https://a/x'], digest, attempts=2, wait=0, opener=broken)

    def test_downloads_are_pinned(self):
        for digest, path in list(runtime.PACKAGES.items()) + [(runtime.SUPPORT['sha256'], 'support')]:
            self.assertRegex(digest, r'^[0-9a-f]{64}$')
            self.assertNotIn('..', path)
        self.assertTrue(all(url.startswith('https://') for url in runtime.SUPPORT['urls']))

    def test_archives_cannot_escape(self):
        for name in ('/etc/passwd', '../x', 'a/../../x', 'a\\x'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                runtime.inside(name)
        self.assertEqual(runtime.inside('./a/b'), 'a/b')

    def test_another_python_is_refused(self):
        if sys.version_info[:2] == (3, 11):
            self.skipTest('this is the right version')
        with self.assertRaisesRegex(ValueError, 'Python 3.11 is required'):
            runtime.compiler(sys.executable)

    def test_plugin_screens_exist(self):
        settings = (ROOT / 'submodules/SettingsUI/Sources/Search/SettingsSearchableItems.swift').read_text(encoding='utf-8')
        pages = (ROOT / 'Swiftgram/SGSettingsUI/Sources/AyuGramSettingsScreen.swift').read_text(encoding='utf-8')
        python = (ROOT / runtime.MODULES / '_ayu_screens.py').read_text(encoding='utf-8')
        known = set(re.findall(r'"([a-z0-9\-]+(?:/[a-z0-9\-]+)*)"', settings))
        routes = {route for name, route in re.findall(r'"([A-Za-z0-9.]+)": "([a-z0-9\-/]+)"', python) if not name.startswith('com.')}
        routes |= set(re.findall(r'_setting\("([a-z0-9\-/]+)"\)', python))
        for block in re.findall(r'_setting\(item\) for item in \(([^)]*)\)', python):
            routes |= set(re.findall(r'"([a-z0-9\-/]+)"', block))
        self.assertGreater(len(routes), 50)
        self.assertEqual(sorted(routes - known), [])
        targets = set(re.findall(r'"com\.[A-Za-z0-9.]+": "([a-z]+)"', python))
        self.assertGreater(len(targets), 5)
        self.assertEqual(sorted(item for item in targets if f'"{item}"' not in pages), [])


if __name__ == '__main__':
    unittest.main()
