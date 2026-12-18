"""Generate private Compose configuration once, without printing keys."""
import os,re,secrets,sys
if len(sys.argv)!=2 or not re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+",sys.argv[1]):
    sys.exit("Usage: python3 setup_server.py app.example.org")
with os.fdopen(os.open(".env",os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as out:
    print("DOMAIN="+sys.argv[1],file=out)
    for k in ["DB_ADMIN_PASSWORD","DB_PASSWORD","INVITE_CODE","AUT_BIND_KEY"]:
        print(k+"="+secrets.token_hex(24),file=out)
    print("ENABLE_AUT=0\nENABLE_FOOD_EXCHANGE=0\nSIGNUP_MODE=invite",file=out)
    print("SMTP_HOST=\nSMTP_PORT=465\nSMTP_FROM=\nSMTP_USER=\nSMTP_PASSWORD=",file=out)
print("Created .env. Keep it private.")
