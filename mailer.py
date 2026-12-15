"""One-time codes. Only their hashes are persisted. SMTP over implicit TLS."""
import os,hashlib,hmac,ssl,smtplib,time,secrets,logging
from email.message import EmailMessage
from fastapi import HTTPException
from storage import control
from management import profile,state_update,revoke

host=os.getenv("SMTP_HOST","")
sender=os.getenv("SMTP_FROM","")
enabled=bool(host and sender and os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD"))

def send(login,code,purpose):
    mail=EmailMessage()
    mail["Subject"]="UniDesk · "+("بازیابی رمز" if purpose=="reset" else "تأیید ایمیل")
    mail["From"]=sender
    mail["To"]=login
    mail.set_content("کد یک‌بارمصرف یونی‌دسک\n\n"+code+"\n\nاعتبار کد ۱۵ دقیقه است. اگر این درخواست را ندادی، پیام را نادیده بگیر.")
    with smtplib.SMTP_SSL(host,int(os.getenv("SMTP_PORT","465")),timeout=12,context=ssl.create_default_context()) as server:
        server.login(os.environ["SMTP_USER"],os.environ["SMTP_PASSWORD"])
        server.send_message(mail)

def signature(code):
    return hashlib.sha256(code.strip().encode()).hexdigest()

def issue(login,purpose):
    if not enabled:
        return
    now=int(time.time())
    code=secrets.token_urlsafe(16)
    with control() as c:
        user=c.execute("SELECT uid FROM users WHERE login=?",(login,)).fetchone()
        if user:
            info=profile(c,user["uid"])
            if info["blocked"] or purpose=="register" or bool(info["verified"])!=(purpose=="reset"):
                return
        elif purpose!="register":
            return
        c.execute("DELETE FROM mail_tokens WHERE issued<?",(now-900,))
        if not c.execute("""INSERT INTO mail_tokens VALUES(?,?,?,?)
            ON CONFLICT(login,purpose) DO UPDATE SET signature=excluded.signature,issued=excluded.issued
            WHERE mail_tokens.issued<=?""",(login,purpose,signature(code),now,now-60)).rowcount:
            return
    try:
        send(login,code,purpose)
    except Exception:
        logging.warning("SMTP delivery failed")
        with control() as c:
            c.execute("DELETE FROM mail_tokens WHERE signature=?",(signature(code),))

def consume(c,login,purpose,code):
    if not enabled or not c.execute("""DELETE FROM mail_tokens WHERE login=? AND purpose=?
              AND signature=? AND issued>?""",(login,purpose,signature(str(code)),int(time.time())-900)).rowcount:
        raise HTTPException(400,"کد درست نیست یا زمان آن تمام شده است.")

def reset(c,user,login,code,hashed):
    consume(c,login,"reset",code)
    if not user or not profile(c,user["uid"])["verified"]:
        raise HTTPException(400,"درخواست بازیابی معتبر نیست.")
    c.execute("UPDATE users SET password_hash=? WHERE uid=?",(hashed,user["uid"]))
    revoke(c,user["uid"])
