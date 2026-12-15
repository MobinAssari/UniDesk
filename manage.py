"""Local operator command. Never assign roles from an unverified signup address."""
import argparse,getpass,hmac
from storage import initialize,control
from management import state_update,profile,revoke
from auth import derive

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=("grant","revoke"))
    parser.add_argument("email")
    args=parser.parse_args()
    initialize()
    with control() as c:
        u=c.execute("SELECT * FROM users WHERE login=?",(args.email.strip().lower(),)).fetchone()
        if not u or profile(c,u["uid"])["blocked"]:
            raise SystemExit("Active account not found")
        if args.action=="grant":
            salt,check=u["password_hash"].split(":")
            if not hmac.compare_digest(check,derive(getpass.getpass("UniDesk password: "),salt)):
                raise SystemExit("Password did not match")
        state_update(c,u["uid"],"admin_flag",args.action=="grant")
        revoke(c,u["uid"])
    print("Role updated. Sign in again.")
if __name__=="__main__":
    main()
