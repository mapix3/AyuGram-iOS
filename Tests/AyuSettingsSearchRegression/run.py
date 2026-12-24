import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

suite = Path(__file__).resolve().parent
root = suite.parents[1]
sys.path.insert(0, str(root / 'ci'))
import ayugram_settings_index as index

settings = root / 'Swiftgram/SGSettingsUI/Sources'
telegram_search = root / 'submodules/SettingsUI/Sources/Search/SettingsSearchableItems.swift'


def synonyms():
    source = telegram_search.read_text(encoding='utf-8')
    table = index.region(source, 'private let ayuGramExtraSynonyms', '\n]\n', telegram_search.name)
    return {key: re.findall(r'"([^"]*)"', values) for key, values in re.findall(r'^    "([^"]+)": \[(.*)\]', table, re.M)}


index.check(root)
extra = synonyms()
telegram = json.loads((suite / 'telegram.json').read_text(encoding='utf-8'))
unknown = set(extra) - {row['id'] for row in telegram}
if not extra or unknown:
    sys.exit(f'Synonyms without a Telegram setting: {sorted(unknown)}')
for row in telegram:
    row['keywords'] += extra.get(row['id'], [])

sources = [settings / name for name in ('AyuGramFuzzySearch.swift', 'AyuGramSettingsKeywords.swift', 'AyuGramSettingsSearchSession.swift')]
sources += [root / 'submodules/MergeLists/Sources' / name for name in ('Identifiable.swift', 'MergeLists.swift')]
compiler = os.environ['SWIFT'].split() if 'SWIFT' in os.environ else (['xcrun', 'swiftc'] if sys.platform == 'darwin' else ['swiftc'])
with tempfile.TemporaryDirectory() as temporary:
    folder = Path(temporary)
    data = folder / 'records.json'
    data.write_text(json.dumps({'ayugram': index.records(root), 'telegram': telegram}, ensure_ascii=False), encoding='utf-8')
    subprocess.run([*compiler, '-O', '-swift-version', '5', '-parse-as-library', *sources, suite / 'Search.swift', '-o', folder / 'search'], cwd=root, check=True, timeout=180)
    subprocess.run([folder / 'search', data, suite / 'queries.txt'], cwd=root, check=True, timeout=120)
