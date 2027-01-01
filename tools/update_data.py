"""Rebuilds trains.json, stations.json and meta.json for TrainTemptation.
Run: pip install shapely; python3 update_data.py path/to/data
Exits with an error and writes nothing if the new timetable looks broken."""
import gzip,json,csv,collections,sys

import os,io,zipfile,urllib.request,datetime,pathlib
HERE=pathlib.Path(sys.argv[1] if len(sys.argv)>1 else 'data')  # folder holding places.json, trains.json, stations.json
D=str(HERE.parent/'_work')+'/'; os.makedirs(D+'gtfs',exist_ok=True)
RAW='https://raw.githubusercontent.com/'
def get(u,p):
    if not os.path.exists(D+p):
        with urllib.request.urlopen(RAW+u,timeout=180) as r: open(D+p,'wb').write(r.read())
get('Neo2308/indianrailways-gtfs/main/gtfs/gtfs.zip','gtfs.zip')           # national timetable feed
get('shubhamyadav8901/railways-mcp/main/data/tag2026.json.gz','tag.gz')     # Trains at a Glance 2026, parsed
get('udit-001/india-maps-data/main/geojson/india.geojson','states.json')
zipfile.ZipFile(D+'gtfs.zip').extractall(D+'gtfs')
SPOTS=json.load(open(HERE/'places.json'))
OLD=json.load(open(HERE/'trains.json'))
tag=json.load(gzip.open(D+'tag.gz'))['trains']
trips={t['trip_id']:t for t in csv.DictReader(open(D+'gtfs/trips.txt'))}
cal={c['service_id']:c for c in csv.DictReader(open(D+'gtfs/calendar.txt'))}
stops={s['stop_id']:s for s in csv.DictReader(open(D+'gtfs/stops.txt'))}
names={r['route_id']:r['route_long_name'] for r in csv.DictReader(open(D+'gtfs/routes.txt'))}
one=collections.defaultdict(list)
for t in tag:
    if '1A' in (t['classes'] or []) and t['n'][0]!='0' and t['n'] in trips: one[t['n']].append(t)
ends={}
for r in csv.DictReader(open(D+'gtfs/stop_times.txt')):
    e=ends.setdefault(r['trip_id'],[r['stop_id'],None]); e[1]=r['stop_id']
seen={t['n'] for t in tag if t['classes']}
added=[]
for n in list(one):
    for p in (str(int(n)+1),str(int(n)-1)):
        if len(p)==5 and p in ends and p not in seen and p not in one and ends[p][0]==ends[n][1] and ends[p][1]==ends[n][0]:
            one[p]=[dict(n=p,name=names[p].title(),pair=1,valid=None,stops=[])]; added.append((p,names[p]))
print('added pairs',added)
st=collections.defaultdict(list)
for s in csv.DictReader(open(D+'gtfs/stop_times.txt')):
    if s['trip_id'] in one: st[s['trip_id']].append(s)
def m(x): h,a=x.split(':')[:2]; return int(h)*60+int(a)
KR=set('MNI KHED CHI SGR RN KKW KUDL SWV PERN THVM KRMI MAO KAWR ANKL GOK KT HNA MRDW BTJL BYNR KUDA BKJ UD MULK SL TOK CNO'.split())
out=[];krn=[]
raj={'12423','12424'}
for n,vs in one.items():
    s=sorted(st[n],key=lambda s:int(s['stop_sequence']))
    if not s: continue
    rows=[[x['stop_id'],m(x['arrival_time']),m(x['departure_time']),round(float(x['shape_dist_traveled']))] for x in s]
    kr=sum(r[0] in KR for r in rows)>=3
    if kr:
        reg=[v for v in vs if v.get('valid') and v['valid']['from']>'10-15'] or [v for v in vs if not v.get('valid') and v['stops']]
        if not reg: krn.append((n,'noreg'));continue
        km={r[0]:r[3] for r in rows}; mao=km.get('MAO'); 
        if mao is None: krn.append((n,'nomao'));continue
        nr=[];prev=-1;bad=False
        for c,_,a,d,day,_x in reg[0]['stops']:
            if c not in km: continue
            base=((day or 1)-1)*1440
            A=m(a)+base if a else None; Dp=m(d)+base if d else None
            if A is None:A=Dp
            if Dp is None:Dp=A
            if Dp<A:Dp+=1440
            if A<prev: bad=True
            prev=Dp; nr.append([c,A,Dp,km[c]])
        krn.append((n,'tag',len(nr),len(rows),'BAD' if bad else '',round((rows[-1][1]-rows[0][2])/60,1),round((nr[-1][1]-nr[0][2])/60,1)))
        if bad or len(nr)<2: continue
        i=[r[0] for r in rows].index('MAO'); iN=next((r for r in rows if r[0] in('PNVL','ROHA','CHI','RN')),None)
        southbound = iN[3]<mao if iN else True
        for r in nr:
            ch=435+(r[3]-mao)*(1 if southbound else -1)
            ch=max(0,min(738,ch)); 
            r.append(round(r[3]+0.4*(ch if southbound else 738-ch)))
        rows=nr
    else:
        for r in rows: r.append(r[3])
    if rows[-1][1]-rows[0][2]<1440: continue
    ds=trips[n]['service_id'].split('_')[0].split('-'); days=''.join('1' if d in ds else '0' for d in 'Mon Tue Wed Thu Fri Sat Sun'.split()); assert '1' in days,(n,ds)
    nm=' / '.join([v['name'] or '' for v in vs]+[names[n]])
    nm=nm.replace('  ',' ')
    if 'pair' in vs[0] or not vs[0]['name']:
        q=next((one[x][0]['name'] for x in (str(int(n)+1),str(int(n)-1)) if x in one and one[x][0]['name'] and 'pair' not in one[x][0]),nm)
        nm+=' '+q
    typ='Rajdhani' if 'rajdhani' in nm.lower() or n in raj|{'22413','22414','12431','12432'} else 'Duronto' if 'duronto' in nm.lower() else 'Express'
    out.append(dict(n=n,nm=nm,t=typ,sf=int(n[0]=='2' or n[:2]=='12'),d=days,kr=int(kr),p=int('pair' in vs[0]),s=rows))
print(len(out),'trains'); 
from shapely.geometry import shape,Point
from shapely.strtree import STRtree
import math,re
fs=json.load(open(D+'states.json'))['features']
G=[shape(f['geometry']) for f in fs];N=[f['properties']['st_nm'] for f in fs];tree=STRtree(G)
def state(c):
    p=Point(float(stops[c]['stop_lon']),float(stops[c]['stop_lat']))
    return N[tree.nearest(p)]
nice={x[0]:x[1] for x in json.load(gzip.open(D+'tag.gz'))['stations']}
fix={'MAS':'Chennai Central','SVDK':'Katra (Vaishno Devi)','MCTM':'Udhampur (MCTM)','LTT':'Mumbai Lokmanya Tilak (T)','CSMT':'Mumbai CSMT','BDTS':'Mumbai Bandra (T)','DR':'Mumbai Dadar','SMVB':'SMVT Bengaluru','YPR':'Bengaluru Yesvantpur','SBC':'KSR Bengaluru','NZM':'Delhi Hazrat Nizamuddin','ANVT':'Delhi Anand Vihar (T)','DEE':'Delhi Sarai Rohilla','DLI':'Old Delhi','NDLS':'New Delhi','VGLJ':'Jhansi (VGLJ)','TVC':'Thiruvananthapuram Central','TVCN':'Thiruvananthapuram North (Kochuveli)','DDU':'Pt. Deen Dayal Upadhyaya Jn (Mughalsarai)','RKMP':'Bhopal Rani Kamlapati','LKO':'Lucknow Charbagh','LJN':'Lucknow Jn','GTNR':'Lucknow Gomti Nagar','KOAA':'Kolkata (Chitpur)','SDAH':'Kolkata Sealdah','SHM':'Howrah Shalimar','SRC':'Howrah Santragachi','SC':'Secunderabad','CHZ':'Hyderabad Charlapalli','KCG':'Hyderabad Kacheguda','CPSN':'Chhatrapati Sambhajinagar (Aurangabad)','SSPN':'Sai P Nilayam','PRYJ':'Prayagraj Jn','SANG':'Sairang (Aizawl)','MS':'Chennai Egmore','YNRK':'Yog Nagari Rishikesh','NDPM':'Narmadapuram','KEA':'Katra (Bihar)' ,'ANG':'Ahilyanagar (Ahmednagar)'}
def nm(c):
    if c in fix: return fix[c]
    x=nice.get(c) or stops[c]['stop_name'].title()
    x=re.sub(r'\bJunction\b|\bJn\b\.?|\bJN\b\.?','Jn',x).replace('  ',' ').strip(' .')
    return x
heads=collections.defaultdict(list)
for sp in SPOTS:
    for c,k in sp['h']: heads[c].append(sp['id'])
bset=set();cov=collections.Counter();dests=collections.defaultdict(set);cnt=collections.Counter()
def hav(a,b):
    A,B=[(math.radians(float(stops[c]['stop_lat'])),math.radians(float(stops[c]['stop_lon']))) for c in(a,b)]
    return 12742*math.asin(math.sqrt(math.sin((A[0]-B[0])/2)**2+math.cos(A[0])*math.cos(B[0])*math.sin((A[1]-B[1])/2)**2))
odd=collections.Counter()
for t in out:
    R=t['s']
    for a,b in zip(R,R[1:]):
        if hav(a[0],b[0])>1.15*(b[3]-a[3])+12: odd[a[0]]+=1;odd[b[0]]+=1
        assert b[1]>=a[2] and b[3]>=a[3],(t['n'],a,b)
    for i,a in enumerate(R):
        for z in R[i+1:]:
            if z[1]-a[2]>=1440 and z[0] in heads:
                bset.add(a[0])
                for q in heads[z[0]]: cov[q]+=1;dests[a[0]].add(q)
print('odd coords',odd.most_common(20))
ST={}
for t in out:
    for r in t['s']:
        c=r[0]
        if c not in ST: ST[c]=[nm(c),state(c),round(float(stops[c]['stop_lat']),3),round(float(stops[c]['stop_lon']),3),0]
        cnt[c]+=1
for c in ST: ST[c][4]=len(dests[c])*1000+cnt[c]

known={'12621':'Tamil Nadu Express','12622':'Tamil Nadu Express','12615':'Grand Trunk Express','12616':'Grand Trunk Express'}
fam='Punjab Mail|Jnaneswari|Samarsata|Kerala Sampark Kranti|Karnataka Sampark Kranti|Tamil Nadu Sampark Kranti|Goa Sampark Kranti|Wainganga|Anga Exp|Ananya|Akal Takht|Gondwana|Raptisagar|Pushpak|Navjivan|Ganga Kaveri|Falaknuma|Telangana|Purushottam|Samta|Nandan Kanan|Coromandel|Neelanchal|Golden Temple|Paschim|Kavi Guru|Marusagar|South Bihar|Maurya|Sarnath|Vaishali|Garib Nawaz|Avadh Assam|Sambaleswari|Chhattisgarh|Yoga|Mahamana|Anuvrat|Arunachal|Andhra Pradesh AC|Kashi Tamil|Darshan|Capital|Humsafar|Duronto|Tejas Rajdhani|Rajdhani|AC Express|Mail'.split('|')
short=lambda c: re.sub(r' (Jn|Central|\\(.*\\)|Cantt\\.?|Town|City)$','',ST[c][0].replace('Chennai Central','Chennai').replace(' (T)',''))
for t in out:
    a,z=short(t['s'][0][0]),short(t['s'][-1][0]); f=next((x for x in fam if x.lower() in t['nm'].lower()),None)
    if t['n'] in known: t['nm']=known[t['n']]
    else:
        tail=(f if f in('Mail','AC Express','Punjab Mail','Golden Temple') else (f.replace(' Exp','')+' Express') if f else 'Express')
        if f=='Golden Temple': tail='Golden Temple Mail'
        t['nm']=tail if f and f not in('Mail','AC Express','Duronto','Rajdhani','Tejas Rajdhani','Capital','Humsafar') else a+' – '+z+' '+tail

bs=collections.defaultdict(list)
for c in bset: bs[ST[c][1]].append((len(dests[c]),c))
for k in sorted(bs): print(k,len(bs[k]),sorted(bs[k])[::-1][:7])
print('zero',[s['id'] for s in SPOTS if not cov[s['id']]])
feed=next(csv.DictReader(open(D+'gtfs/feed_info.txt')))
new={t['n']:t for t in out}; old={t['n']:t for t in OLD}
problems=[]
if len(out)<.85*len(OLD): problems.append(f'only {len(out)} trains, was {len(OLD)}')
if sum(1 for s in SPOTS if cov[s['id']])<.9*len(SPOTS): problems.append('too many places lost their trains')
if any(t['s'][-1][1]-t['s'][0][2]<1440 for t in out): problems.append('a train is shorter than 24 hours')
if problems: sys.exit('NOT UPDATED: '+'; '.join(problems))
diff={'added':sorted(set(new)-set(old)),'removed':sorted(set(old)-set(new)),'retimed':sorted(n for n in new if n in old and (new[n]['s']!=old[n]['s'] or new[n]['d']!=old[n]['d']))}
def dump(p,rows): open(HERE/p,'w').write('[\n'+',\n'.join(json.dumps(r,ensure_ascii=False,separators=(',',':')) for r in rows)+'\n]\n')
dump('trains.json',out); dump('stations.json',[[c]+v for c,v in sorted(ST.items())])
f=feed['feed_version'][:10]
json.dump({'timetable':f,'checked':datetime.date.today().isoformat(),'trains':len(out)},open(HERE/'meta.json','w'))
print('UPDATED',f,json.dumps(diff))
