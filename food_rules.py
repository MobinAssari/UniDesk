"""Pure meal planning. Price units: rial. Never writes or reserves."""
from datetime import date, timedelta


def week_of(day):
    d=date.fromisoformat(day)
    return (d-timedelta(days=(d.weekday()+2)%7)).isoformat()


def plan(items, selections, prefs, today, fresh_refs=None, group=None, wallet=None):
    occupied={(x['service_date'],x['meal_type']) for x in selections}
    occupied.update((x['service_date'],x['meal_type']) for x in items if x.get('is_reserved'))
    budget={}
    for x in selections:
        w=week_of(x['service_date']); budget[w]=budget.get(w,0)+int(x.get('price_value') or 0)
    # Include reservations not represented in selections; count only once per slot.
    represented={(x['service_date'],x['meal_type']) for x in selections}
    for x in items:
        slot=(x['service_date'],x['meal_type'])
        if x.get('is_reserved') and slot not in represented:
            w=week_of(slot[0]); budget[w]=budget.get(w,0)+int(x.get('price_value') or 0); represented.add(slot)
    ranks={v:i for i,v in enumerate(prefs['foods'])}; venues={v:i for i,v in enumerate(prefs['venues'])}
    start=week_of(today); weeks={start,(date.fromisoformat(start)+timedelta(days=7)).isoformat()}
    groups={}
    for x in items:
        d,m=x['service_date'],x['meal_type']
        if d<today or week_of(d) not in weeks or (date.fromisoformat(d).weekday()+2)%7 not in prefs['days'] or m not in prefs['meals']: continue
        if (d,m) in occupied or x['restaurant_key'] not in venues: continue
        groups.setdefault((d,m),[]).append(x)
    chosen=[]; skipped=[]
    for (d,m),rows in sorted(groups.items(),key=lambda kv:(kv[0][0],kv[0][1]!='lunch')):
        def eligible(x):
            return (x.get('dish_key') in ranks and x.get('is_selectable') and not x.get('is_reserved') and not x.get('data_food_options') and not x.get('data_precount') and x.get('reservation_id') and x.get('restaurant_id') and x.get('price_label') and 0<int(x.get('price_value') or 0) and (fresh_refs is None or x['source_ref'] in fresh_refs) and (group is None or str(x.get('person_group_id'))==str(group)) and (wallet is None or str(x.get('wallet_id'))==str(wallet)))
        options=sorted((x for x in rows if eligible(x)),key=lambda x:(ranks[x['dish_key']],venues[x['restaurant_key']],int(x['price_value']),x['source_ref']))
        w=week_of(d); remaining=prefs['weekly_limit_rial']-budget.get(w,0)
        selected=next((x for x in options if int(x['price_value'])<=remaining),None)
        if selected:
            chosen.append(selected); budget[w]=budget.get(w,0)+int(selected['price_value'])
        else:
            skipped.append({'service_date':d,'meal_type':m,'reason':'سقف هزینه هفتگی' if options else 'غذای مجاز و قابل رزرو پیدا نشد'})
    return {'chosen':chosen,'skipped':skipped,'total_rial':sum(int(x['price_value']) for x in chosen)}
