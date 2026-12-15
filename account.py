"""Temporary university connection, bound to one signed-in device, never persisted."""
import os,time,threading
from fastapi import HTTPException
from storage import session_id

enabled=os.getenv("ENABLE_AUT","0" if os.getenv("PUBLIC_ORIGIN") else "1")=="1"
_values={}
_lock=threading.Lock()

def drop(sid):
    with _lock:
        _values.pop(sid,None)

def update(name=None,password=None,expires=0):
    if name is None:
        drop(session_id.get())
        return
    if not enabled:
        raise HTTPException(403,"اتصال دانشگاه در این سرور فعال نیست.")
    with _lock:
        _values[session_id.get()]=(name,password,min(time.time()+3600,expires))

def read():
    with _lock:
        entry=_values.get(session_id.get())
        if entry and time.time()<entry[2]:
            return entry[:2]
    return None

def status():
    value=read()
    return {"available":enabled,"username":value[0] if value else ""}

def cleanup():
    while True:
        time.sleep(30)
        with _lock:
            for sid,entry in list(_values.items()):
                if time.time()>=entry[2]:
                    del _values[sid]

threading.Thread(target=cleanup,daemon=True).start()
