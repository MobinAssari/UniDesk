import json,unittest
from pathlib import Path
import updater

class Releases(unittest.TestCase):
    def test_release_history(self):
        static=Path(__file__).resolve().parents[1]/'static'
        rows=json.loads((static/'releases.json').read_text(encoding='utf8'))
        self.assertEqual(rows[0][0],(static/'version.txt').read_text().strip())
        versions=[updater.number(row[0]) for row in rows]
        self.assertEqual(versions,sorted(set(versions),reverse=True))
        for row in rows:
            self.assertTrue(3<=len(row)<=10)
            self.assertTrue(all(isinstance(x,str) and x.strip() and len(x)<=600 for x in row))

    def test_release_manifest(self):
        root=Path(__file__).resolve().parents[1]
        self.assertEqual(updater.inventory(root),json.loads((root/updater.MANIFEST).read_bytes()))
