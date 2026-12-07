"""Persistent shared quest screenshots. Public reads; uploads/deletes require code."""
import os, json, sqlite3, secrets, hmac, hashlib, base64, io, time, re
from pathlib import Path
from contextlib import closing
from PIL import Image, ImageOps
Image.MAX_IMAGE_PIXELS=24_000_000
ROOT=Path(__file__).resolve().parent
QUESTS=json.loads((ROOT/'quest-photo-quests.json').read_text())
DB=Path(os.getenv('QUEST_PHOTO_DB',str(ROOT/'quest-photos.sqlite3')))
CODE=os.getenv('QUEST_PHOTO_CODE','')
MAX_BYTES=4*1024*1024

def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(DB,timeout=15)
    db.row_factory=sqlite3.Row
    db.execute('CREATE TABLE IF NOT EXISTS photos (id TEXT PRIMARY KEY,quest TEXT NOT NULL,stage TEXT,name TEXT NOT NULL,created INTEGER NOT NULL,hash TEXT NOT NULL,image BLOB NOT NULL)')
    return db

def auth(data):
    code=data.get('code')
    if not CODE or not isinstance(code,str) or not hmac.compare_digest(code.encode(),CODE.encode()):
        raise PermissionError('Upload code invalid or uploads disabled')

def get(handler):
    if handler.path=='/quest-photos/index':
        with closing(connect()) as db:
            rows=[dict(r) for r in db.execute('SELECT id,quest,stage,name,created FROM photos ORDER BY created,id')]
        handler.reply(200,{'photos':rows});return
    m=re.fullmatch(r'/quest-photos/image/([a-f0-9]{32})',handler.path)
    if not m:handler.reply(404,{'error':'Not found'});return
    with closing(connect()) as db:r=db.execute('SELECT image FROM photos WHERE id=?',(m[1],)).fetchone()
    if r is None:handler.reply(404,{'error':'Not found'});return
    b=r['image'];handler.send_response(200);handler.send_header('Content-Type','image/webp');handler.send_header('Content-Length',str(len(b)));handler.send_header('X-Content-Type-Options','nosniff');handler.send_header('Cache-Control','public, max-age=60');handler.end_headers();handler.wfile.write(b)

def post(handler):
    n=int(handler.headers.get('Content-Length','0'))
    if not 0<n<=6*1024*1024:raise ValueError('Request too large')
    d=json.loads(handler.rfile.read(n));auth(d)
    if handler.path=='/quest-photos/delete':
        with closing(connect()) as db,db: db.execute('DELETE FROM photos WHERE id=?',(d.get('id'),))
        handler.reply(200,{'ok':True});return
    if handler.path!='/quest-photos/upload':handler.reply(404,{'error':'Unknown path'});return
    q=d.get('quest');s=d.get('stage')
    if q not in QUESTS or (s is not None and s not in QUESTS[q]):raise ValueError('Unknown quest or objective')
    b=base64.b64decode(d['image'],validate=True)
    if not 0<len(b)<=MAX_BYTES:raise ValueError('Image too large')
    try:
        with Image.open(io.BytesIO(b)) as im:
            if im.format not in ('JPEG','PNG','WEBP') or im.width*im.height>24_000_000:raise ValueError('Invalid image')
            im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((2400,2400));o=io.BytesIO();im.save(o,'WEBP',quality=88);b=o.getvalue()
    except Exception as e:raise ValueError('Invalid image') from e
    h=hashlib.sha256(b).hexdigest();name=str(d.get('name','Screenshot'))[:120];id=secrets.token_hex(16)
    with closing(connect()) as db,db:
        db.execute('BEGIN IMMEDIATE')
        prev=db.execute('SELECT id FROM photos WHERE quest=? AND stage IS ? AND hash=?',(q,s,h)).fetchone()
        if prev:id=prev['id']
        else:
            count,total=db.execute('SELECT COUNT(*),COALESCE(SUM(length(image)),0) FROM photos').fetchone()
            if count>=2000 or total+len(b)>512*1024*1024:raise ValueError('Gallery storage limit reached')
            if db.execute('SELECT COUNT(*) FROM photos WHERE quest=?',(q,)).fetchone()[0]>=60:raise ValueError('Quest photo limit reached')
            db.execute('INSERT INTO photos VALUES (?,?,?,?,?,?,?)',(id,q,s,name,int(time.time()*1000),h,b))
    handler.reply(200,{'id':id,'duplicate':bool(prev)})
