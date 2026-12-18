"""Desktop updates only. Never accept a repository, path or URL from a client."""
import http.client
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIMIT = 16 * 1024 * 1024
ARCHIVE = 'https://codeload.github.com/MobinAssari/UniDesk/zip/refs/heads/main'
MANIFEST = 'update-files.json'
VERSION = 'static/version.txt'


class UpdateError(Exception):
    pass


def number(value):
    m = re.fullmatch(r'(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:-(alpha|beta|rc)(?:\.(\d{1,6}))?)?', value)
    if not m:
        raise UpdateError('شمارهٔ نسخه معتبر نیست.')
    return (*map(int, m.groups()[:3]), ('alpha','beta','rc',None).index(m[4]), int(m[5] or 0))


def digest(data):
    return hashlib.sha256(data).hexdigest()


def allowed(name):
    return bool(re.fullmatch(r'([a-zA-Z0-9_]+\.(py|html)|(?:static|portal|migrations|tests)/[a-zA-Z0-9_-]+\.(?:py|js|cjs|css|txt|woff2|json|sql|webmanifest|png|html))', name))


def inventory(root):
    paths = [*root.glob('*.py'), *root.glob('*.html')]
    for folder in ('static', 'portal', 'migrations', 'tests'):
        paths.extend((root / folder).glob('*'))
    return {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in sorted(paths)
            if p.is_file() and allowed(p.relative_to(root).as_posix())}


def download():
    class Strict(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            raise UpdateError('آدرس دانلود تغییر کرده است.')
    opener = urllib.request.build_opener(Strict())
    for attempt in range(2):
        try:
            with opener.open(ARCHIVE, timeout=30) as response:
                payload = response.read(LIMIT+1)
            break
        except urllib.error.HTTPError as error:
            error.close()
            if error.code not in (502,503,504) or attempt:
                raise UpdateError(f'دانلود از گیت‌هاب انجام نشد (HTTP {error.code}). دوباره نسخه را بررسی کن.') from None
        except (TimeoutError, http.client.IncompleteRead, ConnectionResetError):
            if attempt:
                raise UpdateError('دانلود کامل نشد. اتصال را بررسی کن و دوباره تلاش کن.') from None
        except urllib.error.URLError:
            raise UpdateError('ارتباط با گیت‌هاب برقرار نشد. اتصال را بررسی کن.') from None
    if len(payload)>LIMIT:
        raise UpdateError('بسته بیش از حد بزرگ است.')
    return payload


def validate(root, payload, expected):
    if len(payload)>LIMIT:
        raise UpdateError('بسته بیش از حد بزرگ است.')
    try:
        return _validate(root, payload, expected)
    except (zipfile.BadZipFile, KeyError, ValueError, SyntaxError, TypeError):
        raise UpdateError('بسته یا اطلاعات نصب ناقص است. دوباره نسخه را بررسی کن.') from None


def _validate(root, payload, expected):
    old = json.loads((root / MANIFEST).read_bytes())
    if not all(allowed(n) for n in old) or inventory(root) != old:
        raise UpdateError('فایل‌های نصب فعلی تغییر کرده‌اند. از نصب دستی استفاده کن.')
    if number(expected) <= number((root / VERSION).read_text().strip()):
        raise UpdateError('نسخهٔ جدیدتری پیدا نشد.')
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        items = z.infolist()
        if len(items)>500 or sum(i.file_size for i in items)>LIMIT or len(set(z.namelist()))!=len(items):
            raise UpdateError('بسته معتبر نیست.')
        def read(name):
            info = z.getinfo('UniDesk-main/'+name)
            if stat.S_ISLNK(info.external_attr>>16):
                raise UpdateError('پیوند فایل مجاز نیست.')
            return z.read(info)
        manifest = read(MANIFEST)
        new = json.loads(manifest)
        if not isinstance(new,dict) or not old.keys() <= new.keys() or not all(allowed(n) for n in new):
            raise UpdateError('ساختار نسخه تغییر کرده. نصب دستی لازم است.')
        for name in ('requirements.txt','run_windows.bat','run_mac_linux.sh'):
            if read(name).replace(b'\r\n',b'\n')!=(root/name).read_bytes().replace(b'\r\n',b'\n'):
                raise UpdateError('پیش‌نیازهای اجرا تغییر کرده‌اند. نصب دستی لازم است.')
        data = {n:read(n) for n in new}
        if data[VERSION].decode().strip()!=expected:
            raise UpdateError('نسخهٔ دانلودشده با انتخابت متفاوت است. دوباره نسخه را بررسی کن.')
        if any(digest(data[n])!=h for n,h in new.items()):
            raise UpdateError('فایل‌ها با نسخهٔ انتخابی تطابق ندارند. دوباره بررسی کن.')
        data[MANIFEST]=manifest
        for n,b in data.items():
            dest=root/n
            if root != dest.parent and not dest.parent.is_dir():
                raise UpdateError("ساختار پوشه‌ها تغییر کرده است. نصب دستی لازم است.")
            if dest.resolve()!=dest or (n not in old and n!=MANIFEST and dest.exists()):
                raise UpdateError('مسیر نصب تداخل دارد.')
            if n.endswith('.py'):
                compile(b,n,'exec')
        return {n:b for n,b in data.items() if not (root/n).exists() or (root/n).read_bytes()!=b}


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        f.write(data)
    try:
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def restore(root, backup):
    for name in json.loads((backup/'changed.json').read_bytes()):
        if not allowed(name) and name!=MANIFEST:
            raise UpdateError('Invalid backup path')
        old=backup/'code'/name
        if old.exists():
            write(root/name,old.read_bytes())
        else:
            (root/name).unlink(missing_ok=True)


def smoke(root):
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable,'-B','-c','import main; main.startup()'],
                       cwd=root,env={**os.environ,'UNIDESK_DATA':tmp},check=True,timeout=30)


def apply(root, changes):
    backups=root/'.unidesk-backups'
    backups.mkdir(mode=0o700,exist_ok=True)
    backup=Path(tempfile.mkdtemp(prefix='before-',dir=backups))
    data=root/'web-data'
    if data.exists():
        shutil.copytree(data,backup/'web-data',symlinks=True)
    for name in changes:
        dest=backup/'code'/name
        if (root/name).exists():
            dest.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(root/name,dest)
    (backup/'changed.json').write_text(json.dumps(list(changes)))
    pending=backups/'pending'
    write(pending,backup.name.encode())
    try:
        for name,content in changes.items():
            write(root/name,content)
        if MANIFEST in changes and inventory(root)!=json.loads(changes[MANIFEST]):
            raise UpdateError('فایل‌های نصب‌شده با فهرست نسخه مطابقت ندارند.')
        smoke(root)
    except BaseException:
        restore(root,backup)
        pending.unlink()
        raise
    pending.unlink()
    return backup


def recover(root):
    pending=root/'.unidesk-backups/pending'
    if pending.exists():
        name=pending.read_text()
        if not re.fullmatch(r'before-[a-zA-Z0-9_-]+',name):
            raise UpdateError('Invalid backup')
        restore(root,pending.parent/name)
        pending.unlink()


if __name__=='__main__' and sys.argv[1:]==['--manifest']:
    (ROOT/MANIFEST).write_text(json.dumps(inventory(ROOT),indent=2,sort_keys=True)+'\n', encoding='utf8')
