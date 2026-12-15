import os,threading,webbrowser,urllib.request,time
import uvicorn
if os.getenv("PUBLIC_ORIGIN") or os.getenv("DATABASE_URL"):
    raise SystemExit("Use Compose for a server. Unset PUBLIC_ORIGIN and DATABASE_URL for local use.")
def launch():
    for _ in range(50):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8766/healthz",timeout=1):
                webbrowser.open("http://127.0.0.1:8766/")
                return
        except OSError:
            time.sleep(.3)
if __name__=="__main__":
    threading.Thread(target=launch,daemon=True).start()
    uvicorn.run("main:app",host="127.0.0.1",port=8766,access_log=False)
