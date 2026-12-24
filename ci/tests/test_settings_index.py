import importlib.util
from pathlib import Path
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('ayugram_settings_index', ROOT / 'ci/ayugram_settings_index.py')
index = importlib.util.module_from_spec(spec)
spec.loader.exec_module(index)


class SettingsIndexTests(unittest.TestCase):
    def test_the_index_is_up_to_date(self):
        index.check(ROOT)

    def test_the_message_style_block_is_searchable(self):
        records = index.records(ROOT)
        for language, title, names in (('ru', 'Стиль сообщений', {'Без пузырей', 'Пузыри'}), ('uk', 'Стиль повідомлень', {'Без бульбашок', 'Бульбашки'}), ('en', 'Message style', {'No bubbles', 'Bubbles'})):
            found = [record for record in records[language] if record['id'] == 'block.messageStyle']
            self.assertEqual(len(found), 1)
            self.assertEqual(found[0]['title'], title)
            self.assertLessEqual(names, set(found[0]['aliases']))
            self.assertEqual(len(found[0]['phrases']), 3)
            page = next(record for record in records[language] if record['id'] == 'link.page.Ayu.ClientSection')
            self.assertEqual(found[0]['breadcrumbs'], [page['title']])

    def test_the_block_stands_under_the_chat_list_row(self):
        rows = [row['id'] for row in index.main_rows(ROOT)[0]]
        self.assertEqual(rows.index('block.messageStyle'), rows.index('toggle.chatListV2') + 1)

    def test_an_unknown_titled_row_is_reported(self):
        with mock.patch.dict(index.BLOCKS, clear=True):
            with self.assertRaisesRegex(ValueError, 'messageStyle'):
                index.main_rows(ROOT)


if __name__ == '__main__':
    unittest.main()
