import os
import secrets
import sys
import subprocess
import threading
import time
import webbrowser

import uvicorn
from fastapi import HTTPException, Request
import updater


def run():
    if os.getenv("PUBLIC_ORIGIN") or os.getenv("DATABASE_URL"):
        raise SystemExit("Use Compose for a server. Unset PUBLIC_ORIGIN and DATABASE_URL for local use.")
    root=updater.ROOT
    enabled=not os.getenv('UNIDESK_DATA') and not (root/'web-data').is_symlink()
    if enabled:
        updater.recover(root)
    import main
    main.app.state.desktop_mode = 'launcher' if enabled else 'custom'
    server=uvicorn.Server(uvicorn.Config(main.app,host='127.0.0.1',port=8766,access_log=False,proxy_headers=False,ws_max_size=4096,ws_max_queue=4))
    token=os.environ.pop('_UD_RESTART',None) or secrets.token_urlsafe(32)
    lock=threading.Lock()
    staged={}

    if enabled:
        def authorized(request: Request):
            key = request.headers.get('x-ud-desktop','').encode()
            return (request.client.host=='127.0.0.1'
                    and request.headers.get('origin')=='http://127.0.0.1:8766'
                    and secrets.compare_digest(key,token.encode()))

        @main.app.post('/api/desktop/check')
        def check(request: Request):
            return {'ready': authorized(request)}

        @main.app.post('/api/desktop/install')
        def install(request:Request, version:str):
            if not authorized(request):
                raise HTTPException(403,'از تب اصلی برنامه روی کامپیوتر استفاده کن.')
            if not lock.acquire(False):
                raise HTTPException(409,'به‌روزرسانی در جریان است.')
            try:
                staged.update(updater.validate(root,updater.download(),version))
            except Exception as exc:
                lock.release()
                msg=str(exc) if isinstance(exc,updater.UpdateError) else 'دریافت یا بررسی بسته ناموفق بود. نصب انجام نشد.'
                raise HTTPException(422,msg) from None
            server.should_exit=True
            return {'ok':True}

    def open_browser():
        while not server.started:
            time.sleep(.1)
        if '--restart' not in sys.argv:
            webbrowser.open('http://127.0.0.1:8766/'+('#desktop='+token if enabled else ''))

    threading.Thread(target=open_browser,daemon=True).start()
    server.run()
    if staged:
        try:
            print('Backup:',updater.apply(root,staged),flush=True)
        except Exception as exc:
            print('Update failed:',type(exc).__name__,flush=True)
        os.environ['_UD_RESTART']=token
        args=[sys.executable,str(root/'launch.py'),'--restart']
        if os.name=='nt':
            raise SystemExit(subprocess.call(args))
        os.execv(sys.executable,args)


if __name__=='__main__':
    run()
