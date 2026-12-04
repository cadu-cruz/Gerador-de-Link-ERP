import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import pandas as pd
from pandas.testing import assert_frame_equal

from services.excel_service import ler_planilha
from services.imagem_service import imagem_existe
from services.processamento_service import processar_dados, processar_sku


class ExcelTests(unittest.TestCase):
    def test_only_column_a_and_existing_cleanup(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'input.xlsx'
            pd.DataFrame({'SKU': [' 001 ', 'ABC-S999', '001'],
                          'Extra': ['ignored'] * 3}).to_excel(file, index=False)
            original = pd.read_excel
            with patch('services.excel_service.pd.read_excel', wraps=original) as read:
                result = ler_planilha(file)
            self.assertEqual(read.call_args.kwargs['usecols'], 'A')
            self.assertEqual(list(result.columns), ['SKU'])
            self.assertEqual(result['SKU'].tolist(), ['001', 'ABC-S999', '001'])

    def test_sku_in_other_column_does_not_satisfy_header(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'input.xlsx'
            pd.DataFrame({'Other': ['ABC'], 'SKU': ['DEF']}).to_excel(file, index=False)
            with self.assertRaisesRegex(ValueError, "SKU"):
                ler_planilha(file)

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(FileNotFoundError):
                ler_planilha(Path(folder) / 'missing.xlsx')


class CacheTests(unittest.TestCase):
    def test_exact_paths_and_cached_absences(self):
        cache = {}
        with patch.object(Path, 'is_file', side_effect=[False, True]) as exists:
            self.assertFalse(imagem_existe('photos/IMG_2', 'ABC.jpg', cache))
            self.assertFalse(imagem_existe('photos/IMG_2', 'ABC.jpg', cache))
            self.assertTrue(imagem_existe('photos/IMG_3', 'ABC.jpg', cache))
            self.assertTrue(imagem_existe('photos/IMG_3', 'ABC.jpg', cache))
        self.assertEqual(exists.call_count, 2)

    def test_equivalence_duplicates_paths_and_fresh_execution(self):
        skus = ['ABC', 'ABC-S999', 'ABC-S02', 'ABC-M73', 'ABC-S999', 'XYZ']
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for relative in ['WINTHOR/ABC.jpg', 'VTEX/ABC-S999_1.jpg',
                             'ML/ABC-M73_1.jpg', 'IMG_2/ABC.jpg']:
                file = root / relative
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            expected = pd.DataFrame([processar_sku(root, sku) for sku in skus])
            expected = expected.rename(columns={f'IMG_{i}': f'IMAGEM_PRODUTO_{i}'
                                               for i in range(1, 10)})
            original = Path.is_file
            calls = Counter()

            def counted(path):
                calls[path] += 1
                return original(path)

            data = pd.DataFrame({'SKU': skus})
            with patch.object(Path, 'is_file', counted):
                actual = processar_dados(data, root)
            assert_frame_equal(actual, expected)
            self.assertEqual(actual['SKU'].tolist(), skus)
            self.assertTrue(all(count == 1 for count in calls.values()))
            self.assertEqual(calls[root / 'IMG_9/ABC.jpg'], 1)
            self.assertEqual(calls[root / 'IMG_2/ABC.jpg'], 1)
            self.assertEqual(calls[root / 'VTEX/ABC-S02_1.jpg'], 1)
            first_paths = set(calls)
            (root / 'IMG_9').mkdir()
            (root / 'IMG_9/ABC.jpg').touch()
            calls.clear()
            with patch.object(Path, 'is_file', counted):
                refreshed = processar_dados(data, root)
            self.assertEqual(set(calls), first_paths)
            self.assertTrue(all(count == 1 for count in calls.values()))
            self.assertEqual(actual.loc[0, 'IMAGEM_PRODUTO_9'], '')
            self.assertTrue(refreshed.loc[0, 'IMAGEM_PRODUTO_9'].endswith('/IMG_9/ABC.jpg'))


if __name__ == '__main__':
    unittest.main()
