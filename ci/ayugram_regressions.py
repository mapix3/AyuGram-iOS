import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import traceback

PLUGIN_TESTS = 'Tests/AyuPythonRegression'
HOST_SOURCES = ['AyuGramPluginReply.swift', 'AyuGramPythonLibrary.swift', 'AyuGramPythonSandbox.swift', 'AyuGramPythonHost.swift']
DESCRIBE_PYTHON = '''
import json, os, sys, sysconfig
value = sysconfig.get_config_var
places = [sys.base_prefix + "/Python", sys.base_prefix + "/lib/libpython3.11.dylib", sys.base_prefix + "/lib/libpython3.11.so"]
places += [str(value(folder)) + "/" + str(value(name)) for folder in ("LIBDIR", "LIBPL", "PYTHONFRAMEWORKPREFIX") for name in ("LDLIBRARY", "INSTSONAME")]
print(json.dumps({"library": next((os.path.realpath(place) for place in places if os.path.isfile(place) and not place.endswith(".a")), None), "stdlib": sysconfig.get_path("stdlib")}))
'''


def check_archives(root, temp, compiler):
    package = root / 'third-party/ZipArchive'
    folder = Path(temp) / 'archives'
    modules = folder / 'modules'
    modules.mkdir(parents=True)
    (modules / 'module.modulemap').write_text(f'module ZipArchive {{ header "{package}/PublicHeaders/ZipArchive/AyuUnzip.h" export * }}\n')
    flags = ['-DHAVE_ZLIB', '-DHAVE_INTTYPES_H', '-DHAVE_PKCRYPT', '-DHAVE_STDINT_H', '-DHAVE_WZAES', '-I', package / 'PublicHeaders', '-I', package / 'Sources/minizip']
    objects = []
    for source in sorted((package / 'Sources/minizip').glob('*.c')):
        objects.append(folder / (source.stem + '.o'))
        subprocess.run(['xcrun', 'clang', '-w', *flags, '-c', source, '-o', objects[-1]], check=True, timeout=120)
    settings = root / 'Swiftgram/SGSettingsUI/Sources'
    binary = folder / 'AyuGramPluginArchive'
    sources = [settings / 'AyuGramPluginArchive.swift', settings / 'AyuGramPluginStorage.swift', root / PLUGIN_TESTS / 'Archive.swift']
    subprocess.run(compiler + ['-swift-version', '5', '-I', modules, *sources, *objects, '-lz', '-liconv', '-framework', 'Security', '-framework', 'CoreFoundation', '-o', binary], cwd=root, check=True, timeout=300)
    subprocess.run([binary], cwd=root, check=True, timeout=90)


def check_plugins(root, temp, compiler, environment, attempt):
    from ayugram_python import MODULES, SCHEMA, prepare
    python = environment.get('AYUGRAM_PYTHON311') or 'python3.11'
    stage = prepare(root, Path(temp) / 'payload', python)
    packages = stage / 'AyuPython/packages.zip'
    values = dict(environment, PYTHONDONTWRITEBYTECODE='1', AYU_PYTHON_WHEELS=str(packages))
    attempt('Plugin tests', lambda: subprocess.run([python, root / PLUGIN_TESTS / 'runtime.py'], cwd=root, check=True, timeout=600, env=values))
    details = json.loads(subprocess.run([python, '-I', '-c', DESCRIBE_PYTHON], check=True, stdout=subprocess.PIPE, text=True).stdout)
    if details['library'] is None:
        print('warning: this Python has no shared library, the host test is skipped', flush=True)
        return
    binary = Path(temp) / 'AyuGramPythonHost'
    sources = [root / 'Swiftgram/SGSettingsUI/Sources' / name for name in HOST_SOURCES]
    subprocess.run(compiler + ['-swift-version', '5'] + sources + [root / PLUGIN_TESTS / 'Host.swift', '-o', binary], cwd=root, check=True, timeout=300)
    home = Path.home() / '.ayugram-python-host'
    home.mkdir(parents=True, exist_ok=True)
    try:
        search = [root / MODULES, details['stdlib'], details['stdlib'] + '/lib-dynload', packages]
        subprocess.run([binary], cwd=root, check=True, timeout=120, env=dict(
            environment, AYU_PYTHON_LIBRARY=details['library'], AYU_PYTHON_SEARCH=':'.join(map(str, search)),
            AYU_PYTHON_SCHEMA=str(root / SCHEMA), AYU_PYTHON_ROOT=str(home)))
    finally:
        shutil.rmtree(home, ignore_errors=True)


def check(root):
    settings = root / 'Swiftgram/SGSettingsUI/Sources'
    loudness = root / 'submodules/TelegramUI/Components/Chat/AyuLoudnessBadge/Sources'
    suites = [
        (loudness / 'AyuLoudnessAccumulator.swift', 'Tests/AyuLoudnessRegression/AyuLoudnessRegression.swift'),
        (settings / 'AyuGramPythonMetadata.swift', 'Tests/AyuPythonRegression/Metadata.swift'),
        (settings / 'AyuGramPluginStorage.swift', 'Tests/AyuPythonRegression/Storage.swift'),
        (settings / 'AyuGramPluginPolicy.swift', 'Tests/AyuPythonRegression/Permissions.swift'),
        (settings / 'AyuGramPluginLayout.swift', 'Tests/AyuPythonRegression/Layout.swift'),
        ([settings / 'AyuGramPluginMotion.swift', settings / 'AyuGramPluginLayout.swift'], 'Tests/AyuPythonRegression/Motion.swift'),
        (settings / 'AyuGramPluginLink.swift', 'Tests/AyuPythonRegression/Links.swift'),
        (settings / 'AyuGramPluginStage.swift', 'Tests/AyuPythonRegression/Stage.swift'),
        (settings / 'AyuGramPluginRowPlan.swift', 'Tests/AyuPythonRegression/Rows.swift'),
        ([settings / 'AyuGramPluginRaster.swift', settings / 'AyuGramPluginPainter.swift'], 'Tests/AyuPythonRegression/Drawing.swift'),
        (root / 'Swiftgram/SGSimpleSettings/Sources/AyuGramPluginAuthenticity.swift', 'Tests/AyuPythonRegression/Authenticity.swift'),
        (settings / 'AyuGramCustomIconStorage.swift', 'ci/tests/AyuCustomIconStorageTests.swift'),
        (root / 'submodules/TelegramCore/Sources/Account/AyuGramSessionDiagnostics.swift', 'Tests/AyuPrivacyRegression/Diagnostics.swift'),
        (root / 'Swiftgram/SGSimpleSettings/Sources/AyuGramBioNowPlaying.swift', 'Tests/AyuProfileRegression/BioNowPlaying.swift'),
        (root / 'Swiftgram/SGSimpleSettings/Sources/AyuGramNewYearSeason.swift', 'Tests/AyuProfileRegression/NewYearSeason.swift'),
        (root / 'Swiftgram/AyuGramProfileExtras/Sources/AyuGramOwnGift.swift', 'Tests/AyuProfileRegression/OwnGift.swift'),
        (settings / 'AyuGramChatImportParser.swift', 'Tests/AyuProfileRegression/ChatImport.swift'),
        (root / 'submodules/WalletContext/Sources/AyuGramChainHistory.swift', 'Tests/AyuProfileRegression/ChainHistory.swift'),
    ]
    if sys.platform == 'darwin':
        suites.append((root / 'Swiftgram/SGSimpleSettings/Sources/AyuGramHiddenChats.swift', 'Tests/AyuPrivacyRegression/HiddenChats.swift'))
    compiler = ['xcrun', 'swiftc'] if sys.platform == 'darwin' else ['swiftc']
    failed = []

    def attempt(name, action, *arguments):
        try:
            action(*arguments)
        except Exception:
            traceback.print_exc()
            sys.stderr.flush()
            print('::error::' + name + ' failed', flush=True)
            failed.append(name)

    def run_suite(sources, test, temp):
        sources = sources if isinstance(sources, list) else [sources]
        if sys.platform == 'linux' and not shutil.which('clang'):
            subprocess.run(['swift', '-frontend', '-interpret', '-parse-as-library', '-swift-version', '5',
                            *sources, root / test], cwd=root, check=True, timeout=180)
            return
        binary = Path(temp) / sources[-1].stem
        subprocess.run(compiler + ['-swift-version', '5', *sources, root / test, '-o', binary],
                       cwd=root, check=True, timeout=180)
        subprocess.run([binary], cwd=root, check=True, timeout=90)

    def run_script(script, timeout):
        subprocess.run([sys.executable, script], cwd=root, check=True, timeout=timeout)

    with tempfile.TemporaryDirectory() as temp:
        for sources, test in suites:
            attempt(test, run_suite, sources, test, temp)
        if sys.platform == 'darwin':
            attempt('Plugin archives', check_archives, root, temp, compiler)
        attempt('Plugin runtime', check_plugins, root, temp, compiler, dict(os.environ), attempt)
    for script, timeout in (
        ('Tests/AyuProfileRegression/run.py', 180),
        ('Tests/AyuProfileRegression/run_header.py', 180),
        ('Tests/AyuLinkConsentRegression/run.py', 180),
        ('Tests/AyuSettingsBackupRegression/run.py', 180),
        ('Tests/AyuPerformanceRegression/run.py', 180),
        ('Tests/AyuParticleDialRegression/run.py', 180),
        ('Tests/AyuSettingsSearchRegression/run.py', 300),
    ):
        attempt(script, run_script, script, timeout)
    if failed:
        raise SystemExit('Failed checks: ' + ', '.join(failed))


if __name__ == '__main__':
    check(Path(__file__).resolve().parents[1])
