#!/usr/bin/env python3
"""HUNGER companion: optional private, temporary rooms. Python 3.10+, no deps.
Run behind HTTPS reverse proxy for GitHub Pages; no game connection.
"""
import os, time, json, math, secrets, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from collections import defaultdict, deque
import quest_photos

HOST = os.getenv('HOST', '127.0.0.1')
PORT = int(os.getenv('PORT', '8765'))
ORIGINS = set(x.strip() for x in os.getenv('ALLOWED_ORIGINS', 'https://matorchik1.github.io,http://localhost:8000,http://127.0.0.1:8000').split(',') if x.strip())
REGIONS = {'sarlat', 'jacques', 'sombre'}
HEROES = {'otto', 'marie', 'eva', 'gabriel', 'hugo', 'serine', ''}
ROOM_TTL = 6*3600
MEMBER_TTL = 10*60
rooms = {}
lock = threading.RLock()
rates = defaultdict(deque)

def text(v, limit):
    return str(v if isinstance(v, str) else '')[:limit].strip()

def coords(seq, marks=False):
    if not isinstance(seq, list):
        raise ValueError('Invalid points')
    out=[]
    for p in seq[:30]:
        if not isinstance(p, dict): continue
        x,y=p.get('x'),p.get('y')
        if not all(isinstance(v,(float,int)) and not isinstance(v,bool) and math.isfinite(v) and 0<=v<=100 for v in (x,y)): continue
        row={'x':round(x,3),'y':round(y,3)}
        if marks: row['name']=text(p.get('name'),50) or 'Mark'
        out.append(row)
    return out

def new_member(name, hero):
    return {'name':name,'hero':hero,'quests':[],'route':[],'marks':[],'seen':time.time()}

def room_view(code, room):
    return {'code':code,'region':room['region'],'end':room['end'], 'members':[dict((k,v) for k,v in m.items() if k!='seen') for m in room['members'].values()]}

def prune(now):
    for code, r in list(rooms.items()):
        for k,m in list(r['members'].items()):
            if now-m['seen']>MEMBER_TTL: del r['members'][k]
        if not r['members'] or now-r['touched']>ROOM_TTL: del rooms[code]

def handle(action, data):
    now=time.time(); prune(now)
    code=text(data.get('code'),64)
    token=text(data.get('token'),128)
    if action in ('create','join'):
        name=text(data.get('name'),40); hero=text(data.get('hero'),20)
        if not name: raise ValueError('Name required')
        if hero not in HEROES: hero=''
        if action=='create':
            if len(rooms)>=500: raise ValueError('Room capacity reached')
            region=data.get('region')
            if region not in REGIONS: raise ValueError('Invalid map')
            code=secrets.token_urlsafe(18)
            rooms[code]={'region':region,'end':0,'touched':now,'members':{}}
        r=rooms.get(code)
        if not r: raise ValueError('Room not found or expired')
        if len(r['members'])>=3: raise ValueError('Room is full (3 players)')
        token=secrets.token_urlsafe(32);r['members'][token]=new_member(name,hero);r['touched']=now
        return {'token':token,'room':room_view(code,r)}
    r=rooms.get(code)
    if not r or token not in r['members']: raise PermissionError('Room membership expired or invalid')
    m=r['members'][token];m['seen']=now;r['touched']=now
    if action=='leave':
        del r['members'][token]
        if not r['members']: del rooms[code]
        return {'ok':True}
    if action=='update':
        if 'quests' in data:
            if not isinstance(data['quests'],list): raise ValueError('Invalid quests')
            m['quests']=list(dict.fromkeys(text(x,100) for x in data['quests'][:100] if isinstance(x,str)))
        if 'hero' in data and data['hero'] in HEROES: m['hero']=data['hero']
        if 'route' in data: m['route']=coords(data['route'])
        if 'marks' in data: m['marks']=coords(data['marks'],True)
        if 'end' in data:
            end=data['end']
            if not isinstance(end,(float,int)) or not math.isfinite(end) or not now*1000<=end<=now*1000+31*60000: raise ValueError('Invalid timer')
            r['end']=int(end)
    elif action!='poll': raise ValueError('Unknown action')
    return {'room':room_view(code,r)}

class Handler(BaseHTTPRequestHandler):
    server_version='HungerRooms/1.0'
    def log_message(self,*args): pass  # no room secrets, names or request data in logs
    def reply(self,status,obj):
        body=json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode('utf-8')
        self.send_response(status)
        origin=self.headers.get('Origin')
        if origin in ORIGINS: self.send_header('Access-Control-Allow-Origin',origin);self.send_header('Vary','Origin')
        self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_OPTIONS(self):
        origin=self.headers.get('Origin')
        if origin not in ORIGINS: self.reply(403,{'error':'Origin not allowed'});return
        self.send_response(204);self.send_header('Access-Control-Allow-Origin',origin);self.send_header('Vary','Origin');self.send_header('Access-Control-Allow-Methods','GET, POST, OPTIONS');self.send_header('Access-Control-Allow-Headers','Content-Type');self.send_header('Access-Control-Max-Age','600');self.end_headers()
    def do_GET(self):
        if self.path.startswith('/quest-photos/'):
            try: quest_photos.get(self)
            except Exception: self.reply(500,{'error':'Gallery unavailable'})
            return
        self.reply(200 if self.path=='/health' else 404,{'ok':self.path=='/health'})
    def do_POST(self):
        if self.headers.get('Origin') not in (None,*ORIGINS): self.reply(403,{'error':'Origin not allowed'});return
        if self.path.startswith('/quest-photos/'):
            try:
                with lock:
                    now=time.time(); q=rates[self.client_address[0]+':photos']
                    while q and now-q[0]>60:q.popleft()
                    if len(q)>=30:self.reply(429,{'error':'Photo rate limit'});return
                    q.append(now)
                quest_photos.post(self)
            except PermissionError as e:self.reply(403,{'error':str(e)})
            except (ValueError,TypeError,KeyError,AttributeError) as e:self.reply(400,{'error':str(e)[:200]})
            except Exception:self.reply(500,{'error':'Gallery unavailable'})
            return
        if not self.path.startswith('/api/'):self.reply(404,{'error':'Unknown path'});return
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=65536: raise ValueError('Invalid request size')
            data=json.loads(self.rfile.read(n))
            if not isinstance(data,dict):raise ValueError('Invalid request')
            with lock:
                now=time.time();ip=self.client_address[0];q=rates[ip]
                while q and now-q[0]>60:q.popleft()
                if len(q)>=180:self.reply(429,{'error':'Rate limit'});return
                q.append(now)
                result=handle(self.path[5:],data)
            self.reply(200,result)
        except PermissionError as e:self.reply(403,{'error':str(e)})
        except (ValueError,TypeError,KeyError,OverflowError,json.JSONDecodeError) as e:self.reply(400,{'error':'Invalid request' if not isinstance(e,ValueError) else str(e)[:200]})
        except Exception:self.reply(500,{'error':'Server error'})

if __name__=='__main__':
    print(f'HUNGER room server on {HOST}:{PORT}; allowed origins: {sorted(ORIGINS)}')
    ThreadingHTTPServer((HOST,PORT),Handler).serve_forever()
