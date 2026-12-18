"""Read-only food discovery. No booking, preference or review writes."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from food_rules import week_of


def quality(avg, count):
    # Conservative shrinkage towards neutral: a single 5-star vote is not a winner.
    return (float(avg or 3)*count+3*5)/(count+5)


def insights(menu, reviews, own, prefs, venues, today, days=30):
    start=(date.fromisoformat(today)-timedelta(days=days-1)).isoformat()
    rows=[x for x in menu['selections'] if x.get('is_official_reserved') and x.get('registration_message')!='checking_change']
    past=[x for x in rows if start<=x['service_date']<=today]
    future=[x for x in rows if x['service_date']>today]
    history=[x for x in rows if x['service_date']<=today]
    pair_counts=Counter((x['restaurant_key'],x['dish_key']) for x in history)
    dish_counts=Counter(x['dish_key'] for x in history)
    aggregates={(r['venue'],r['dish']):r for r in reviews if r['venue'] in venues}
    mine={(r['venue'],r['dish']):r['score'] for r in own}
    # Own ratings are stronger evidence than frequency; repeated reservations are weak evidence only.
    food_rank={k:i for i,k in enumerate(prefs['foods'])}
    venue_rank={k:i for i,k in enumerate(prefs['venues'])}
    occupied={(r['service_date'],r['meal_type']) for r in menu['selections']}
    occupied.update((r['service_date'],r['meal_type']) for r in menu['items'] if r.get('is_reserved'))
    groups=defaultdict(list)
    end=(date.fromisoformat(week_of(today))+timedelta(days=13)).isoformat()
    for x in menu['items']:
        slot=(x['service_date'],x['meal_type']); v=x['restaurant_key']; d=x['dish_key']; pair=(v,d)
        if not today<=slot[0]<=end or slot in occupied or v not in venues or not x.get('is_selectable') or x.get('is_reserved') or x.get('data_precount') or x.get('data_food_options') or not x.get('reservation_id') or not x.get('restaurant_id') or not x.get('price_label') or int(x.get('price_value') or 0)<=0:continue
        if prefs['venues'] and v not in venue_rank:continue
        if (date.fromisoformat(slot[0]).weekday()+2)%7 not in prefs['days'] or slot[1] not in prefs['meals']:continue
        r=aggregates.get(pair,{}); n=int(r.get('count',0)); avg=r.get('average'); personal=mine.get(pair)
        score=quality(avg,n); reasons=[]
        if d in food_rank:
            score+=2+1/(food_rank[d]+1);reasons.append('در فهرست علاقه‌مندی‌ها')
        if personal is not None:
            score+=(personal-3)*1.5;reasons.append(f'امتیاز شخصی: {personal} از ۵')
        if pair_counts[pair]:
            score+=min(pair_counts[pair],4)*.15;reasons.append('قبلاً در همین رستوران رزرو کرده‌ای')
        elif dish_counts[d]:
            score+=.1;reasons.append('قبلاً این غذا را رزرو کرده‌ای')
        if n:reasons.append('بر اساس امتیاز دانشجوها' if n>=5 else 'تعداد رأی کم است')
        if not reasons:reasons=['هنوز اطلاعات کافی برای شخصی‌سازی نیست']
        # Never recommend a pair the user explicitly disliked (unless they change the rating).
        if personal is not None and personal<=2:continue
        groups[slot].append((score,venue_rank.get(v,999),int(x['price_value']),x['source_ref'],{
            'source_ref':x['source_ref'],'service_date':slot[0],'meal_type':slot[1],'venue':v,'dish':d,'name':x['food_name'],'price_rial':int(x['price_value']),
            'average':avg,'count':n,'reasons':reasons,'in_preferences':d in food_rank}))
    recommendations=[sorted(options,key=lambda t:(-t[0],t[1],t[2],t[3]))[0][-1] for _,options in sorted(groups.items(),key=lambda t:(t[0][0],t[0][1]!='lunch'))]
    by_venue=defaultdict(list); by_dish=defaultdict(list)
    for (v,d),r in aggregates.items():
        item={'venue':v,'dish':d,'name':r['name'],'average':r['average'],'count':r['count']}
        by_venue[v].append(item);by_dish[d].append(item)
    def rank(r):return (-quality(r['average'],r['count']),-r['count'],r['name'],r['venue'])
    popular=[{'venue':v,'foods':sorted(rs,key=rank)[:10]} for v,rs in sorted(by_venue.items())]
    comparisons=[{'dish':d,'name':rs[0]['name'],'venues':sorted(rs,key=rank)} for d,rs in sorted(by_dish.items(),key=lambda t:t[1][0]['name']) if len(rs)>1]
    # Suggestions are additions to the editable draft only, not automated reorderings.
    candidates={}
    for (v,d),s in mine.items():
        if s>=4 and d not in food_rank and (not venue_rank or v in venue_rank):
            r=aggregates.get((v,d),{});name=r.get('name') or d
            old=candidates.get(d)
            if not old or s>old['score']:candidates[d]={'dish':d,'name':name,'score':s,'venue':v}
    additions=sorted(candidates.values(),key=lambda x:(-x['score'],x['name']))[:10]
    def costs(rs):
        known=[x for x in rs if int(x.get('price_value') or 0)>0]
        return {'count':len(rs),'known_count':len(known),'total_rial':sum(int(x['price_value']) for x in known)}
    weekly=defaultdict(list); venue_cost=defaultdict(list)
    for x in past:weekly[week_of(x['service_date'])].append(x);venue_cost[x['restaurant_key']].append(x)
    return {'today':today,'start':start,'days':days,'venue_names':venues,'recommendations':recommendations,'popular':popular,'comparisons':comparisons,'additions':additions,
            'history':{'past':costs(past),'future':costs(future),'weeks':[{'week':w,**costs(rs)} for w,rs in sorted(weekly.items())],
            'venues':[{'venue':v,**costs(rs)} for v,rs in sorted(venue_cost.items())],
            'rows':[{'date':x['service_date'],'meal_type':x['meal_type'],'name':x['food_name'],'venue':x['restaurant_key'],'price_rial':x.get('price_value')} for x in sorted(past,key=lambda x:(x['service_date'],x['meal_type']=='dinner'),reverse=True)]}}
