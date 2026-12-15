"""Provision existing courses from an approved enrollment list or a Moodle service account."""
import argparse,csv,json,os,re,sys,urllib.request,urllib.parse
import storage, classroom as chat

def moodle(course):
    class Fixed(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args):raise ValueError('Redirect not allowed')
    body=urllib.parse.urlencode(dict(wstoken=os.environ['MOODLE_READ_TOKEN'],
        wsfunction='core_enrol_get_enrolled_users',moodlewsrestformat='json',courseid=course)).encode()
    with urllib.request.build_opener(Fixed()).open('https://courses.aut.ac.ir/webservice/rest/server.php',body,timeout=25) as response:
        users=json.load(response)
    if not isinstance(users,list) or not users:raise ValueError('Moodle roster unavailable')
    return [x['email'] for x in users if not x.get('suspended') and not x.get('deleted')]

def main():
    parser=argparse.ArgumentParser()
    for name in ['term','course','group','title','moderator']:
        parser.add_argument('--'+name,required=True)
    src=parser.add_mutually_exclusive_group()
    src.add_argument('--csv')
    src.add_argument('--moodle',action='store_true')
    parser.add_argument('--slot',action='append',default=[])
    args=parser.parse_args()
    slots=[]
    for slot in args.slot:
        day,a,b=slot.split(',')
        def minutes(v):
            h,m=map(int,v.split(':'))
            if not (0<=h<24 and 0<=m<60):sys.exit('Bad time')
            return 60*h+m
        if not (0<=int(day)<=6 and minutes(a)<minutes(b)):sys.exit('Bad schedule')
        slots.append([int(day),minutes(a),minutes(b)])
    if args.moodle and args.group!='all':sys.exit('Use a scoped CSV for separate groups.')
    emails=None
    if args.csv:
        with open(args.csv,encoding='utf-8-sig') as file:
            emails=[row['email'] for row in csv.DictReader(file)]
    if args.moodle: emails=moodle(int(args.course))
    if emails is not None and (not emails or not all(re.fullmatch(r'[^@\s]+@[^@\s]+',x.strip()) for x in emails)):
        sys.exit('Incomplete email roster. No changes made.')
    storage.initialize()
    spec=chat.RoomSpec(term=args.term,course=args.course,group=args.group,title=args.title,
                       moderator=args.moderator,emails=emails,slots=slots)
    rid=chat.provision(spec,'operator')
    print('Room ready:',rid)
if __name__=='__main__':main()
