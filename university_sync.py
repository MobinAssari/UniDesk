"""Read-only adapters. Writes always use the separate explicit confirmation path."""
from datetime import date
from fastapi import HTTPException
from pydantic import ValidationError
import university
import re


def parse(model, data, message):
    try:
        return model.model_validate(data)
    except ValidationError:
        raise HTTPException(422, message) from None


def courses(model, guided=False):
    data = university.run(lambda: university.read(university.MOODLE, guided=guided), courses=True)
    message = 'فهرست معتبر از مودل دریافت نشد. اطلاعات قبلی حفظ شد.'
    snapshot = parse(model, data, message)
    if snapshot.platform != 'aut_moodle' or not snapshot.courses:
        raise HTTPException(422, message)
    seen = set()
    valid = []
    for item in snapshot.courses:
        key = str(item.get('external_id', '')).strip()
        name = item.get('name')
        if not key.isdecimal() or key in ('0','1') or key in seen or not isinstance(name, str) or not name.strip():
            continue
        seen.add(key)
        valid.append({**item, 'external_id':key})
    if not valid:
        raise HTTPException(422, message)
    complete = (data.get('enrollment_complete') is True and
                len(valid) == len(snapshot.courses) and len(valid) <= 100)
    snapshot.courses = valid[:100]
    return snapshot, complete, bool(data.get('incomplete'))


def restaurant_id(key, catalog):
    if not isinstance(key, str):
        return None
    if key in catalog:
        return catalog[key]
    match = re.fullmatch(r'aut_([1-9][0-9]{0,8})', key)
    if match and match[1] not in catalog.values():
        return match[1]
    match = re.fullmatch(r'aut_name_([a-f0-9]{16})', key)
    return 'n'+match[1] if match else None


def menu(model, restaurant_ids):
    data = university.run(lambda: university.read(university.FOOD))
    message = 'منوی معتبر دریافت نشد. منوی قبلی حفظ شد. گروه و رستوران را در سامانهٔ تغذیه بررسی کن.'
    snapshot = parse(model, data, message)
    if not snapshot.week_ranges or not snapshot.items or len(snapshot.items)>3000 or len(snapshot.week_ranges)>64:
        raise HTTPException(422, message)
    accepted, items, errors = [], [], list(snapshot.venue_errors)
    for period in snapshot.week_ranges:
        key = period.get('restaurant_key')
        week = period.get('week_key')
        try:
            start, end = (date.fromisoformat(period[k]) for k in ('range_start','range_end'))
            if not isinstance(key,str) or not restaurant_id(key, restaurant_ids) or week not in ('current','next') or not 0 <= (end-start).days <= 8:
                raise ValueError
            rows = [r for r in snapshot.items if r.get('restaurant_key')==key and
                    start <= date.fromisoformat(r['service_date']) <= end]
            if not rows or any(not valid_row(r,restaurant_id(key, restaurant_ids)) for r in rows):
                raise ValueError
            if any(p['restaurant_key']==key and (p['week_key']==week or
                   p['range_start']<=end.isoformat() and p['range_end']>=start.isoformat()) for p in accepted):
                raise HTTPException(422,message)
        except (ValueError,TypeError,KeyError):
            errors.append(dict(restaurant_key=str(key),week_key=week,error='اطلاعات این بازه معتبر نبود. منوی قبلی حفظ شد.'))
            continue
        accepted.append({**period,'range_start':start.isoformat(),'range_end':end.isoformat()})
        items.extend(rows)
    if not accepted:
        raise HTTPException(422,message)
    snapshot.items = items
    snapshot.venues_checked = sorted({p['restaurant_key'] for p in accepted})
    snapshot.week_ranges = accepted
    snapshot.venue_errors = errors
    return snapshot, data.get('credit_rial')


def valid_row(row, expected_id):
    return (str(row.get('restaurant_id'))==expected_id and
            row.get('meal_type') in ('lunch','dinner') and
            isinstance(row.get('food_name'),str) and bool(row['food_name'].strip()) and
            date.fromisoformat(row['service_date']).isoformat()==row['service_date'] and
            type(row.get('price_value')) is int and row['price_value']>=0 and
            all(type(row.get(field,False)) is bool for field in ('is_reserved','is_selectable')))
