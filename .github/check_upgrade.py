"""Install the working tree over an isolated 3.11 fixture. No portal calls."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

source = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(source))
import updater

baseline = source / '.baseline'
extra = (updater.MANIFEST, 'requirements.txt', 'run_windows.bat', 'run_mac_linux.sh')
version = (source / updater.VERSION).read_text().strip()
payload = io.BytesIO()
with zipfile.ZipFile(payload, 'w', zipfile.ZIP_DEFLATED) as archive:
    for name in [*updater.inventory(source), *extra]:
        archive.write(source / name, 'UniDesk-main/' + name)

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    old = json.loads((baseline / updater.MANIFEST).read_bytes())
    for name in [*old, *extra]:
        (root / name).parent.mkdir(exist_ok=True, parents=True)
        # Read the committed bytes, before Windows checkout line-ending conversions.
        blob = subprocess.check_output(['git', 'cat-file', 'blob', 'HEAD:' + name], cwd=baseline)
        (root / name).write_bytes(blob)
    sentinel = root / 'web-data' / 'example'
    sentinel.parent.mkdir()
    sentinel.write_bytes(b'preserve me')
    changes = updater.validate(root, payload.getvalue(), version)
    backup = updater.apply(root, changes)
    assert updater.inventory(root) == updater.inventory(source)
    assert (backup / 'web-data' / 'example').read_bytes() == sentinel.read_bytes()
    updater.restore(root, backup)
    assert updater.inventory(root) == old
    assert sentinel.read_bytes() == b'preserve me'
    print('Upgrade and rollback passed:', version)
