"""Synthetic exports only: verify preservation and safe review-copy generation."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = (Path(__file__).resolve().parents[1] / 'skills' /
          'icloud-contacts-cleanup' / 'scripts' / 'vcard_duplicates.py')
spec = importlib.util.spec_from_file_location('vcard_duplicates', SCRIPT)
vcard = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = vcard
spec.loader.exec_module(vcard)


def fixture(name='Example Person', body=b''):
    return (b'BEGIN:VCARD\r\nVERSION:3.0\r\nFN:' + name.encode() + b'\r\n' +
            b'UID:synthetic-id\r\nN:Person;Example;;;\r\n' + body + b'END:VCARD\r\n')


class VCardDuplicatesTests(unittest.TestCase):
    def read(self, data):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'input.vcf'
            source.write_bytes(data)
            return vcard.read_cards(source)

    def test_only_whole_exact_duplicates_removed(self):
        unique = (b'TEL;TYPE=CELL:5550101\r\nTEL;TYPE=WORK:5550101\r\n'
                  b'item1.TEL;TYPE=CELL:5550102\r\nitem1.X-ABLabel:mobile\r\n'
                  b'item3.TEL;TYPE=CELL:5550102\r\nitem3.X-ABLabel:\xe6\x89\x8b\xe6\x9c\xba\r\n'
                  b'NOTE:Do not modify\\nnotes\r\nPHOTO;ENCODING=b:YWJj\r\n ZGVm\r\n')
        duplicate = (b'TEL;TYPE=CELL:5550101\r\n'
                     b'item2.X-ABLabel:mobile\r\nitem2.TEL;TYPE=CELL:5550102\r\n')
        cards = self.read(fixture(body=unique + duplicate))
        cleaned, reports = vcard.clean_selected(cards, ['Example Person'])
        self.assertEqual(cleaned, fixture(body=unique))
        self.assertEqual(reports[0]['duplicate_fields'], {'TEL': 2})
        self.assertNotIn('5550101', json.dumps(reports))
        self.assertFalse(vcard.duplicate_indices(self.read(cleaned)[0]))

    def test_unknown_group_metadata_is_preserved(self):
        body = (b'item1.TEL:5550101\r\nitem1.X-UNKNOWN:retain\r\n'
                b'item2.TEL:5550101\r\nitem2.X-UNKNOWN:retain\r\n')
        cards = self.read(fixture(body=body))
        cleaned, _ = vcard.clean_selected(cards, ['Example Person'])
        self.assertEqual(cleaned, fixture(body=body))

    def test_folded_values_compare_without_rewriting_retained_lines(self):
        body = b'URL:https://example.test/long\r\n path\r\nURL:https://example.test/longpath\r\n'
        cleaned, _ = vcard.clean_selected(self.read(fixture(body=body)), ['Example Person'])
        self.assertEqual(cleaned, fixture(body=b'URL:https://example.test/long\r\n path\r\n'))

    def test_selection_is_explicit_and_unambiguous(self):
        cards = self.read(fixture() + fixture('Other Person'))
        cleaned, _ = vcard.clean_selected(cards, ['Other Person'])
        self.assertEqual(cleaned, fixture('Other Person'))
        for names in [['Missing'], ['Example Person', 'Example Person']]:
            with self.assertRaises(ValueError):
                vcard.clean_selected(cards, names)
        with self.assertRaises(ValueError):
            vcard.clean_selected(self.read(fixture() + fixture()), ['Example Person'])

    def test_escaped_names_are_decoded_without_double_unescaping(self):
        for encoded, decoded in [(r'Example\, Person', 'Example, Person'),
                                 (r'Example\\name', r'Example\name'),
                                 ('同学', '同学')]:
            cards = self.read(fixture(encoded))
            cleaned, _ = vcard.clean_selected(cards, [decoded])
            self.assertEqual(cleaned, fixture(encoded))

    def test_rejects_unsupported_or_malformed_input(self):
        for data in [fixture().replace(b'3.0', b'2.1'),
                     fixture().replace(b'END:VCARD', b''),
                     fixture(body=b'NOTE;ENCODING=QUOTED-PRINTABLE:test\r\n'),
                     fixture(body=b'NOTE:\xff\r\n')]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.read(data)

    def test_cli_leaves_source_unchanged_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            source, output = Path(folder) / 'input.vcf', Path(folder) / 'review.vcf'
            original = fixture(body=b'TEL:5550101\r\nTEL:5550101\r\n')
            source.write_bytes(original)
            command = [sys.executable, str(SCRIPT), 'clean', str(source),
                       '--name', 'Example Person', '--output', str(output)]
            first = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            saved = output.read_bytes()
            second = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(second.returncode, 2)
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual(output.read_bytes(), saved)
            self.assertFalse(json.loads(first.stdout)['live_contacts_modified'])


if __name__ == '__main__':
    unittest.main()
