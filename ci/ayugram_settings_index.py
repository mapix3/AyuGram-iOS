import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = 'Swiftgram/SGSettingsUI/Sources/'
PRO = 'Swiftgram/SGProUI/Sources/SGProUI.swift'
SCREEN = SETTINGS + 'AyuGramSettingsScreen.swift'
OUTPUT = SETTINGS + 'AyuGramSettingsIndex.swift'
LANGUAGES = ('en', 'ru', 'uk')

PAGES = [
    ('AyuGramSendingSettingsController.swift', 'entries.append(.preview(id: 1', '\n}\n', 'sendingSettings'),
    ('AyuGramSendingSettingsController.swift', 'func ayuGramSendingRuleEditorController', 'let state =', 'sendingRules'),
    ('AyuGramPanelsController.swift', 'entries.append(.preview(id: 1', '\n}\n', 'panels'),
    ('AyuGramChatListLookController.swift', 'var custom: [AyuChatListLookEntry]', 'let all =', 'chatListLook'),
    ('AyuGramNotificationRulesController.swift', 'entries.append(.quietHeader', '\n}\n', 'notificationRules'),
    ('AyuGramVoiceEffectsController.swift', 'entries.append(.header(id: 0', '\n}\n', 'voiceEffects'),
    ('AyuGramVideoSettingsScreen.swift', 'entries.append(.header(id: 10', '\n}\n', 'video'),
    ('AyuGramProfileExtrasScreen.swift', 'entries.append(.intro(id: 0', '\n}\n', 'profileExtras'),
    ('AyuGramBioNowPlayingScreen.swift', 'entries.append(.toggle(title: s("Ayu.BioNowPlaying.Toggle")', 'let state =', 'bioNowPlaying'),
    ('AyuGramAppearanceController.swift', 'if scope == .chatList {\n            let stored', 'let previewEntries', 'appearance'),
    ('AyuGramAppearanceController.swift', 'var settingsEntries: [AyuAppearanceSettingEntry] = scope', 'if scope == .chatList {', 'chatBackground'),
    ('AyuGramEffectsScreen.swift', 'entries.append(.toggle(id: 10', '\n}\n', 'effects'),
    ('AyuGramGhostExceptionsController.swift', 'entries.append(.setting(.notice(id: 1', 'let state =', 'ghostExceptions'),
    ('AyuGramFakeLocationController.swift', 'entries.append(.preview(point', '\n}\n', 'fakeLocation'),
    ('AyuGramPluginsController.swift', 'entries.append(.market(-3', 'let state =', 'plugins'),
    ('AyuGramWritingStyleScreen.swift', 'entries.append(.learn(', 'let state =', 'aiStyle'),
    ('SGSettingsController.swift', 'let id = SGItemListCounter()', 'return filterSGItemListUIEntrires', 'swiftgram'),
    (PRO, 'entries.append(.disclosure(id: id.count, section: .base, link: .sessionBackupManager', 'return ', 'swiftgramPro'),
]
EXTRA = [
    ('floatingWindow', ('Ayu.Floating.TopLeft', 'Ayu.Floating.TopRight', 'Ayu.Floating.BottomLeft', 'Ayu.Floating.BottomRight')),
    ('voiceEffects', ('Ayu.VoiceFx.Preset.Chipmunk', 'Ayu.VoiceFx.Preset.Giant')),
    ('hiddenChats', ('Ayu.Hidden.AddPhrase', 'Ayu.Hidden.RemovePhrase', 'Ayu.Hidden.Conceal')),
    ('spotify', ('Ayu.Spotify.OpenPlayer', 'Ayu.Spotify.ClientId')),
    ('customIcon', ('Ayu.CustomIcon.Title',)),
]
STANDALONE = {'customIcon'}
NESTED = {
    'sendingRules': ('sendingSettings', 'Ayu.Sending.Rules'),
    'bioNowPlaying': ('profileExtras', 'Ayu.BioNowPlaying.Title'),
    'chatBackground': ('appearance', 'Ayu.ConversationBackground'),
}
OTHER_LISTS = {
    'AyuGramDeletedChatsController.swift', 'AyuGramFakeGiftsScreen.swift', 'AyuGramFloatingSettingsController.swift', 'AyuGramHistoryController.swift',
    'AyuGramMarketplace.swift', 'AyuGramNftSearchScreen.swift', 'AyuGramPythonSettings.swift', 'AyuGramSettingsScreen.swift',
}
SLIDER_HEADERS = {
    'Ayu.Effects.Grain', 'Ayu.Effects.GlassClarity', 'Ayu.Effects.GlassBlur', 'Ayu.ChatList.Speed', 'Ayu.BackgroundDimming', 'Ayu.RowOpacity',
    'Ayu.ParticlesAmount', 'Ayu.ParticlesSize', 'Ayu.GlassOpacity', 'Ayu.ProfileExtras.Brightness', 'Ayu.ProfileStyle.Opacity', 'Ayu.ProfileStyle.Blur',
    'Ayu.ProfileStyle.Avatar', 'Ayu.ProfileStyle.Title', 'Ayu.BioNowPlaying.TemplateSection', 'Settings.Stickers.Size', 'Settings.CustomColors.Saturation',
    'Ayu.Sending.Rule.Source', 'Ayu.Sending.Rule.ReplacementHeader',
}
SKIP = {
    'Ayu.NotifyRules.Quiet.From', 'Ayu.NotifyRules.Quiet.To', 'Ayu.NotifyRules.Alerts.Groups', 'Ayu.ParticlesKind', 'Ayu.FakeLocation.Point',
    'Ayu.ProfileStyle.ListNone', 'Ayu.Effects.Title', 'Ayu.ProfileExtras.Title', 'Ayu.BioNowPlaying.Title', 'Settings.Translation.Backend',
    'Settings.Transcription.Backend', 'AutoDownloadSettings_Reset', 'Conversation_ContextMenuBan', 'Conversation_ContextMenuReport',
    'Conversation_ContextMenuReply', 'Conversation_Pin', 'JSON', 'Appearance_AppIcon', 'AppBadge.Title', 'Ayu.GhostExceptions.Info',
    'Ayu.Sending.PreviewBefore', 'Ayu.Sending.Rule.ReplacementPlaceholder', 'Ayu.AIStyleHint', 'Ayu.ProfileExtras.Retry', 'Ayu.HistoryOpenChat',
    'Ayu.ChatList.Color', 'Ayu.ChatList.MyGradient', 'Ayu.ProfileExtras.Verify.Again', 'ChatListFolder_IncludeChatsTitle',
}
BLOCKS = {
    'messageStyle': dict(names=('Ayu.MessageStyle.Plain', 'Ayu.MessageStyle.Bubbles'), weight=1.12,
                         details=('Ayu.MessageStyle.AutoInfo', 'Ayu.MessageStyle.PlainInfo', 'Ayu.MessageStyle.BubblesInfo')),
}
NOT_A_SETTING = re.compile(r'(header|footer|notice|intro|info|preview|status|empty)', re.I)


def strings(root, language):
    text = (root / f'Swiftgram/SGStrings/Strings/{language}.lproj/SGLocalizable.strings').read_text(encoding='utf-8')
    pattern = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', re.M)
    return {key: value.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\') for key, value in pattern.findall(text)}


def region(text, start, end, name):
    first = text.find(start)
    if first < 0 or (last := text.find(end, first)) < 0:
        raise ValueError(f'{name}: the marked region has moved, update PAGES in ci/ayugram_settings_index.py')
    return text[first:last]


def page_rows(root, name, start, end, link):
    path = root / (name if '/' in name else SETTINGS + name)
    text = region(path.read_text(encoding='utf-8'), start, end, name)
    text = '\n'.join('' if line.lstrip().startswith(('//', '/*')) else line for line in text.split('\n'))
    result = []
    for case, rest in re.findall(r'(?<![\w)\]])\.(\w+)\(([^\n]*)', text):
        if case in ('append', 'map', 'sorted'):
            continue
        own = re.search(r'(?:\bs|\bi18n)\("([A-Za-z][^"]*)"|"([A-Za-z][\w.]*)"\.i18n\(', rest)
        system = re.search(r'(?:text|title): (?:data\.|presentationData\.)?strings\.(\w+)', rest)
        plain = re.search(r'text: "([^"]+)", enabled', rest)
        key = (own.group(1) or own.group(2)) if own else None
        if NOT_A_SETTING.search(case) and key not in SLIDER_HEADERS:
            continue
        if system and (not own or system.start() < own.start()):
            row = (link, system.group(1), system.group(1))
        elif key:
            argument = re.search(r'i18n\("' + re.escape(key) + r'", lang, strings\.(\w+)\)', rest)
            row = (link, key, argument.group(1) if argument else None)
        elif plain:
            row = (link, plain.group(1), None)
        else:
            continue
        result.append(row)
    if not result:
        raise ValueError(f'{name}: no settings found, update PAGES in ci/ayugram_settings_index.py')
    return result


def index(root):
    rows = []
    for page in PAGES:
        rows += page_rows(root, *page)
    for link, keys in EXTRA:
        rows += [(link, key, None) for key in keys]
    result = []
    seen = set()
    for row in rows:
        if row[1] in SKIP or row[:2] in seen:
            continue
        seen.add(row[:2])
        result.append(row)
    return result


def generate(root):
    lines = ['import TelegramPresentationData', '', 'struct AyuGramSettingsIndexRow {', '    let link: String', '    let key: String',
             '    let system: ((PresentationStrings) -> String)?', '',
             '    init(_ link: String, _ key: String, _ system: ((PresentationStrings) -> String)? = nil) {',
             '        self.link = link', '        self.key = key', '        self.system = system', '    }', '}', '',
             'let ayuGramSettingsIndex: [AyuGramSettingsIndexRow] = [']
    rows = index(root)
    for number, (link, key, system) in enumerate(rows):
        suffix = f', {{ $0.{system} }}' if system else ''
        lines.append(f'    AyuGramSettingsIndexRow("{link}", "{key}"{suffix})' + (',' if number + 1 < len(rows) else ''))
    return '\n'.join(lines + [']', ''])


def check(root):
    problems = []
    output = root / OUTPUT
    if not output.is_file() or output.read_text(encoding='utf-8') != generate(root):
        problems.append('the settings index is out of date, run: python3 ci/ayugram_settings_index.py')
    listed = {page[0] for page in PAGES} | OTHER_LISTS
    for path in sorted((root / SETTINGS).glob('*.swift')):
        if path.name not in listed and re.search(r'enum \w+: ItemListNodeEntry', path.read_text(encoding='utf-8')):
            problems.append(f'{path.name} has a settings list, add it to PAGES or OTHER_LISTS')
    texts = {language: strings(root, language) for language in LANGUAGES}
    rows = main_rows(root)[0]
    keys = {key for _, key, _ in index(root) if '.' in key} | {row['key'] for row in rows if '.' in row['key']}
    keys |= {key for row in rows for key in (*row['details'], *row.get('names', ()))}
    for language in LANGUAGES:
        for key in sorted(keys - set(texts[language])):
            problems.append(f'{language}: no title for {key}')
        placeholders = {key for _, key, argument in index(root) if '.' in key and argument is None and '%' in texts[language].get(key, '')}
        for key in sorted(placeholders):
            problems.append(f'{language}: {key} has a placeholder and would crash the search, add it to SKIP')
    if problems:
        raise ValueError('\n'.join(problems))


def expression(value):
    for pattern, kind in ((r's\("([^"]+)"\)', 'own'), (r'data\.strings\.(\w+)', 'system'), (r'"([^"]*)"', 'plain')):
        match = re.match(pattern, value)
        if match:
            return kind, match.group(1)
    raise ValueError('Unknown title: ' + value[:80])


def screen_pages(text):
    body = region(text, 'var sections: [AyuScreenSection]', 'static let subpages', SCREEN)
    titles = dict(re.findall(r'case \.(\w+):\s*return "([^"]+)"', body))
    sections = {}
    for name, value in re.findall(r'case \.(\w+):\s*return (?:AyuGramLegacySettingsLayout\.isEnabled \? \[[^\]]*\] : )?\[([^\]]*)\]\n', body):
        sections[name] = re.findall(r'\.(\w+)', value)
    sections.pop('main', None)
    return titles, sections


def main_rows(root):
    text = (root / SCREEN).read_text(encoding='utf-8')
    titles, sections = screen_pages(text)
    body = region(text, 'private func ayuScreenAllEntries(', 'private func ayuScreenApplyToggle(', SCREEN)
    owners = {section: page for page, items in sections.items() for section in items}
    headers = {}
    rows = []
    for kind, number, section, rest in re.findall(r'entries\.append\(\.(\w+)\(id: ([\d +a-z]+), section: \.(\w+), (.*)\)\)\s*$', body, re.M):
        if kind == 'header':
            headers.setdefault(section, expression(rest[len('text: '):]))
            continue
        if kind not in ('toggle', 'link', *BLOCKS):
            if 'title: ' in rest:
                raise ValueError(f'The search does not know the row .{kind}, add it to BLOCKS in ci/ayugram_settings_index.py')
            continue
        if number.startswith('60 +'):
            continue
        source, key = expression(rest[rest.index('title: ') + 7:])
        if kind in BLOCKS:
            rows.append(dict(id=f'block.{kind}', source=source, key=key, section=section, **BLOCKS[kind]))
            continue
        name = re.match(r'(?:key|link): \.(page\(\.?\w+(?:\.\w+)?\)|\w+)', rest).group(1)
        if name == 'update':
            continue
        if name.startswith('page('):
            name = 'page.' + titles[name[5:-1].split('.')[-1]]
        detail = re.search(r'subtitle: (?:s|i18n)\((?:[^"]*?)"([^"]+)"', rest) if kind == 'toggle' else None
        rows.append(dict(id=f'{kind}.{name}', source=source, key=key, section=section, details=(detail.group(1),) if detail else ()))
    pages = re.findall(r'\(\.(\w+), "[^"]+", \.\w+, [^\n]*\)', region(body, 'let pageItems', ']\n', SCREEN))
    place = next(number for number, row in enumerate(rows) if row['id'] == 'link.swiftgram')
    rows[place:place] = [dict(id='link.page.' + titles[page], source='own', key=titles[page], section='pages', details=()) for page in pages]
    rules = re.findall(r'titleKey: "(Ayu\.PowerRule\.\w+)", infoKey: "([^"]+)"', (root / SETTINGS / 'AyuGramPowerRulesUI.swift').read_text(encoding='utf-8'))
    place = next(number for number, row in enumerate(rows) if row['id'] == 'toggle.lowPowerAsHeat')
    rows[place:place] = [dict(id='rule.' + key.split('.')[-1][0].lower() + key.split('.')[-1][1:], source='own', key=key, section='powerRules', details=(detail,)) for key, detail in rules]
    if not rules or len(rows) < 100:
        raise ValueError('The main settings list was not read')
    return rows, dict(titles=titles, sections=sections, owners=owners, headers=headers)


def records(root):
    texts = {language: strings(root, language) for language in LANGUAGES}
    system = strings_of_telegram(root)
    rows, pages = main_rows(root)

    def text(source, key, language):
        if source == 'system':
            return system.get(key, key)
        return texts[language].get(key) or texts['en'].get(key) or key

    result = {}
    for language in LANGUAGES:
        found = []
        for row in rows:
            title = text(row['source'], row['key'], language)
            aliases = [value for other in LANGUAGES if (value := text(row['source'], row['key'], other)) != title]
            aliases += [text('own', name, other) for other in LANGUAGES for name in row.get('names', ())]
            page = pages['owners'].get(row['section'])
            trail = [text('own', pages['titles'][page], language)] if page and not row['id'].startswith('link.page.') else []
            header = pages['headers'].get(row['section'])
            if header and (value := text(*header, language)) != title and value not in trail:
                trail.append(value)
            phrases = [text('own', detail, language) for detail in row['details']]
            if row['id'].startswith('link.page.'):
                name = next(page for page, key in pages['titles'].items() if key == row['key'])
                phrases += [text(*pages['headers'][section], language) for section in pages['sections'][name] if section in pages['headers']]
            found.append(dict(id=row['id'], title=title, aliases=list(dict.fromkeys(aliases)), phrases=phrases, breadcrumbs=trail, weight=row.get('weight', 1.0)))
        owners = {row['id']: row for row in found}
        for link, key, argument in index(root):
            source = 'system' if argument == key else 'own'

            def named(other):
                value = text(source, key, other)
                return value.replace('%1$@', '%@').replace('%@', system.get(argument, argument)) if argument and source == 'own' else value
            parent, page = NESTED.get(link, (link, None))
            owner = owners.get('link.' + parent)
            if owner is None and link not in STANDALONE:
                raise ValueError(f'No row leads to {link}')
            title = named(language).replace('\n', ' ')
            aliases = [value for other in LANGUAGES if (value := named(other).replace('\n', ' ')) != title]
            trail = owner['breadcrumbs'] + [owner['title']] if owner else []
            found.append(dict(id=f'row.{link}.{key}', title=title, aliases=list(dict.fromkeys(aliases)), phrases=[],
                              breadcrumbs=trail + [text('own', page, language)] if page else trail, weight=0.93))
        result[language] = found
    return result


def strings_of_telegram(root):
    text = (root / 'Telegram/Telegram-iOS/en.lproj/Localizable.strings').read_text(encoding='utf-8')
    return {key.replace('.', '_'): value.replace('\\n', ' ').replace('\\"', '"') for key, value in re.findall(r'^"((?:[^"\\]|\\.)*)"\s*=\s*"((?:[^"\\]|\\.)*)"\s*;', text, re.M)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--records', type=Path)
    arguments = parser.parse_args()
    if arguments.records:
        arguments.records.write_text(json.dumps(records(ROOT), ensure_ascii=False), encoding='utf-8')
    elif arguments.check:
        check(ROOT)
        print(f'The settings index is up to date: {len(index(ROOT))} rows')
    else:
        (ROOT / OUTPUT).write_text(generate(ROOT), encoding='utf-8')
        print(f'{OUTPUT}: {len(index(ROOT))} rows')


if __name__ == '__main__':
    try:
        main()
    except ValueError as error:
        sys.exit(str(error))
