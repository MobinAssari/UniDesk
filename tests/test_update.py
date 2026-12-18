import io,json,shutil,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch, MagicMock
import updater as u


class Desktop(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        for folder in ('web-data','static'):
            (self.root/folder).mkdir()
        for name in ('main.py','run_windows.bat','run_mac_linux.sh','requirements.txt'):
            (self.root/name).write_bytes(b'')
        (self.root/'web-data/private').write_bytes(b'private')
        (self.root/u.VERSION).write_bytes(b'2.5.0-beta')
        (self.root/u.MANIFEST).write_text(json.dumps(u.inventory(self.root)))

    def package(self,broken=False):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:
            hashes=u.inventory(self.root)
            for name in [*hashes,'run_windows.bat','run_mac_linux.sh','requirements.txt']:
                data=b'2.6.0-beta' if name==u.VERSION else (self.root/name).read_bytes()
                if name in hashes:
                    hashes[name]=u.digest(data)
                z.writestr('UniDesk-main/'+name,data)
            if broken:
                hashes['../private']='bad'
            z.writestr('UniDesk-main/'+u.MANIFEST,json.dumps(hashes))
        return b.getvalue()

    def test_corrupt_archive(self):
        with self.assertRaises(u.UpdateError):
            u.validate(self.root,b'not a zip','2.6.0-beta')

    def test_manifest_mismatch_rolls_back(self):
        changes=u.validate(self.root,self.package(),'2.6.0-beta')
        changes[u.VERSION]=b'bad'
        with patch.object(u,'smoke') as smoke,self.assertRaises(u.UpdateError):
            u.apply(self.root,changes)
        smoke.assert_not_called()
        self.assertEqual((self.root/u.VERSION).read_bytes(),b'2.5.0-beta')
        self.assertFalse((self.root/'.unidesk-backups/pending').exists())

    def test_interrupted_install_recovers_on_start(self):
        changes=u.validate(self.root,self.package(),'2.6.0-beta')
        with patch.object(u,'smoke'):
            backup=u.apply(self.root,changes)
        marker=backup.parent/'pending'
        marker.write_text(backup.name)
        u.recover(self.root)
        u.recover(self.root)
        self.assertFalse(marker.exists())
        self.assertEqual((self.root/u.VERSION).read_bytes(),b'2.5.0-beta')
        self.assertEqual((self.root/'web-data/private').read_bytes(),b'private')

    def test_backup(self):
        changes=u.validate(self.root,self.package(),'2.6.0-beta')
        with patch.object(u,'smoke'):
            backup=u.apply(self.root,changes)
        self.assertEqual((backup/'web-data/private').read_bytes(),b'private')
        self.assertEqual((self.root/u.VERSION).read_bytes(),b'2.6.0-beta')
        u.restore(self.root,backup)
        self.assertEqual((self.root/u.VERSION).read_bytes(),b'2.5.0-beta')

    def test_rollback(self):
        changes=u.validate(self.root,self.package(),'2.6.0-beta')
        with patch.object(u,'smoke',side_effect=RuntimeError),self.assertRaises(RuntimeError):
            u.apply(self.root,changes)
        self.assertEqual((self.root/u.VERSION).read_bytes(),b'2.5.0-beta')
        self.assertEqual((self.root/'web-data/private').read_bytes(),b'private')

    def test_reject(self):
        for bad,version in [(True,'2.6.0-beta'),(False,'2.5.0-beta'),(False,'2.7.0')]:
            with self.assertRaises(u.UpdateError):
                u.validate(self.root,self.package(bad),version)
        (self.root/'main.py').write_bytes(b'# edited')
        with self.assertRaises(u.UpdateError):
            u.validate(self.root,self.package(),'2.6.0-beta')


class Downloads(unittest.TestCase):
    def test_timeout_retry(self):
        opener=MagicMock()
        opener.open.side_effect=[TimeoutError(),io.BytesIO(b'complete')]
        with patch.object(u.urllib.request,'build_opener',return_value=opener):
            self.assertEqual(u.download(),b'complete')
        self.assertEqual(opener.open.call_count,2)

    def test_retry_limit(self):
        opener=MagicMock()
        opener.open.side_effect=TimeoutError()
        with patch.object(u.urllib.request,'build_opener',return_value=opener),self.assertRaises(u.UpdateError):
            u.download()
        self.assertEqual(opener.open.call_count,2)
