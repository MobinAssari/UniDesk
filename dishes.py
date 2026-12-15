"""Names are shared. Comments, new menu names and reminder preferences are private."""
import json,re,time,secrets,hashlib,unicodedata
from datetime import timedelta
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,Field
from storage import BASE,db

router=APIRouter(prefix="/api/food")
def clean(name):
    name=unicodedata.normalize("NFKC",name).translate(str.maketrans("يك","یک")).replace("\u200c"," ").replace("ـ","")
    return re.sub(r"(?:\s*\+\s*)+"," + "," ".join(name.split())).strip()

def key(name):
    return hashlib.sha256(clean(name).replace(" ","").casefold().encode()).hexdigest()[:32]

seed={key(n):n for n in json.loads((BASE/"migrations/dishes.json").read_text(encoding="utf8"))}

def names(c):
    result=seed.copy()
    for r in c.execute("""SELECT food_name FROM food_menu_items UNION SELECT food_name FROM food_selections
                          UNION SELECT food_name FROM dish_comments""").fetchall():
        result.setdefault(key(r["food_name"]),clean(r["food_name"]))
    return result

@router.get("/catalog")
def catalog():
    with db() as c:
        foods={k:dict(key=k,name=v,comments=[]) for k,v in names(c).items()}
        rows=c.execute("SELECT * FROM dish_comments ORDER BY modified DESC,id").fetchall()
        for row in rows:
            foods[row["dish_key"]]["comments"].append(dict(row))
    return {"foods":list(foods.values())}

class Comment(BaseModel):
    body:str=Field(max_length=1000,min_length=1)

@router.post("/catalog/{dish}/comments")
def add(dish:str,comment:Comment):
    body=comment.body.strip()
    if not body:
        raise HTTPException(422,"متن نظر را بنویس.")
    with db() as c:
        name=names(c).get(dish)
        if not name:
            raise HTTPException(404,"غذا در فهرست نیست.")
        now=time.time_ns()//1000000
        cid=secrets.token_hex(16)
        c.execute("INSERT INTO dish_comments VALUES(?,?,?,?,?,?)",(cid,dish,name,body,now,now))
    return {"id":cid}

@router.put("/comments/{cid}")
def edit(cid:str,comment:Comment):
    body=comment.body.strip()
    if not body:
        raise HTTPException(422,"متن نظر را بنویس.")
    with db() as c:
        if not c.execute("UPDATE dish_comments SET body=?,modified=? WHERE id=?",(body,time.time_ns()//1000000,cid)).rowcount:
            raise HTTPException(404,"نظر پیدا نشد.")
    return {"ok":True}

@router.delete("/comments/{cid}")
def delete(cid:str):
    with db() as c:
        if not c.execute("DELETE FROM dish_comments WHERE id=?",(cid,)).rowcount:
            raise HTTPException(404,"نظر پیدا نشد.")
    return {"ok":True}

class Options(BaseModel):
    sync:bool=False
    remind:bool=False
    weekday:int=Field(default=4,ge=0,le=6)
    hour:int=Field(default=12,ge=0,le=23)
    urgent:bool=True

@router.get("/options")
def options():
    with db() as c:
        row=c.execute("SELECT value FROM settings WHERE key='food_options_v22'").fetchone()
    return Options.model_validate_json(row["value"]) if row else Options()

@router.put("/options")
def save(options:Options):
    with db() as c:
        c.execute("""INSERT INTO settings(key,value) VALUES('food_options_v22',?)
                  ON CONFLICT(key) DO UPDATE SET value=excluded.value""",(options.model_dump_json(),))
    return options

def alert(c,now,prefs):
    if not prefs.remind or (now.weekday()+2)%7!=prefs.weekday or now.hour<prefs.hour:
        return 0
    start=now.date()+timedelta(days=7-prefs.weekday)
    n=c.execute("""SELECT COUNT(*) AS n FROM food_selections WHERE service_date BETWEEN ? AND ?
                 AND is_official_reserved=1 AND registration_message!='checking_change'""",
                 (str(start),str(start+timedelta(days=6)))).fetchone()["n"]
    return c.execute("""INSERT INTO meal_alerts(alert_date,title,body,created_at)
                     VALUES(?,?,?,?) ON CONFLICT(alert_date) DO NOTHING""",
                     (str(now.date()),"برنامهٔ غذای هفتهٔ بعد را بررسی کن",
                      f"طبق آخرین اطلاعات، {n} وعدهٔ قطعی داری. مهلت رزرو را در سامانهٔ دانشگاه ببین.",
                      now.replace(microsecond=0).isoformat())).rowcount
