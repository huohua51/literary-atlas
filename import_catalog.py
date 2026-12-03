#!/usr/bin/env python3
"""Local, review-first bibliographic importer; Python 3.9+, standard library only."""
import argparse,csv,hashlib,json,re,unicodedata,zipfile,io
from pathlib import Path
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parent
SOURCES={x['id']:x for x in json.loads((ROOT/'sources.json').read_text(encoding='utf-8'))}
PAT=re.compile(r'window\.ATLAS_DATA=(\{.*?\});?</script>',re.S)
FIELDS=['review','source_id','url','external_work_id','external_author_id','author_id','new_author','author','author_original','country','province','title','original','first_year','genre','subtype','isbn','edition_date','edition_title','publisher','translator','notes']
GENRES={'小说','散文','诗歌','戏剧','随笔','自传','童话','散文诗','其他','文学评论','非虚构','待分类'}
def norm(s):return ' '.join(unicodedata.normalize('NFKC',str(s or '')).casefold().split())
def isbn(s):
 s=re.sub(r'[^0-9Xx]','',s or '').upper()
 if len(s)==13 and s.isdigit() and sum(int(c)*(1 if i%2==0 else 3) for i,c in enumerate(s))%10==0:return s
 if len(s)==10 and s[:9].isdigit() and sum((10-i)*(10 if c=='X' else int(c)) for i,c in enumerate(s))%11==0:return s
 return ''
def load(p):
 html=Path(p).read_text(encoding='utf-8');m=PAT.search(html)
 if not m:raise ValueError('找不到 ATLAS_DATA')
 return html,m,json.loads(m[1])
def save(p,html,m,d):
 payload=json.dumps(d,ensure_ascii=False,separators=(',',':')).replace('<','\\u003c').replace('\u2028','\\u2028').replace('\u2029','\\u2029')
 Path(p).write_text(html[:m.start(1)]+payload+html[m.end(1):],encoding='utf-8')
def csvout(p,rows):
 with open(p,'w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=FIELDS,extrasaction='ignore');w.writeheader();w.writerows(rows)
def rowsin(p):
 with open(p,encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def period(y):
 try:y=int(y)
 except:return '年代待定'
 return '1800年前' if y<1800 else '19世纪' if y<1900 else '1900–1945' if y<=1945 else '1946–1979' if y<=1979 else '1980–1999' if y<2000 else '2000年至今'
def merge(d,rows):
 report={'added':0,'enriched':0,'unchanged':0,'new_authors':0,'review_queue':[]};authors=d['authors'];books=d['books']; countries={x['id'] for x in d['world']}; provinces={x['name'] for x in d['provinces']}
 for i,r0 in enumerate(rows,2):
  r={k:str(v or '').strip() for k,v in r0.items() if k};sid=r.get('source_id','');url=r.get('url','');a=r.get('author','');t=r.get('title','');aid=r.get('author_id','');ao=r.get('author_original','');orig=r.get('original','');y=r.get('first_year','');c=r.get('country','');p=r.get('province','');g=r.get('genre','');why=''
  def reject(reason):report['review_queue'].append({'row':i,'reason':reason,'record':r})
  if r.get('review')!='approved':reject('尚未审核');continue
  if sid not in SOURCES or urlparse(url).scheme!='https' or not urlparse(url).netloc or not a or not t:reject('缺来源或书名作者');continue
  if r.get('isbn') and not isbn(r['isbn']):reject('ISBN 校验失败');continue
  if y and (not re.fullmatch(r'-?\d{1,4}',y) or int(y)==0 or int(y)>2100):reject('首发年应为空或可信整数');continue
  if aid:
   if aid not in authors or norm(authors[aid]['name'])!=norm(a):reject('作者 ID 与姓名不一致');continue
  else:
   hits=[k for k,v in authors.items() if norm(v['name'])==norm(a) and ao and norm(v.get('original'))==norm(ao)]
   if len(hits)==1:aid=hits[0]
   elif len(hits)>1:reject('作者身份冲突');continue
   elif any(norm(v['name'])==norm(a) or (ao and norm(v.get('original'))==norm(ao)) for v in authors.values()):reject('潜在别名/同名，需人工指定作者 ID');continue
   elif r.get('new_author')=='yes' and ao:aid='la_'+hashlib.sha256((a+'|'+ao).encode()).hexdigest()[:18]
   else:reject('未知作者，需明确核准新作者');continue
  matches=[b for b in books if b.get('author_id')==aid and (norm(b['title'])==norm(t) or (orig and norm(b.get('original'))==norm(orig)))]
  # Match ISBN within the same author only. Conflicting title aliases must be resolved manually.
  if matches and len({b['author']+'|'+b['title'] for b in matches})>1:reject('存在多条不同作品候选');continue
  if not matches and any(b['author']==a and b['title']==t for b in books):reject('旧收藏键冲突');continue
  if not matches and (c not in countries or (c=='CHN' and p not in provinces) or (c!='CHN' and p) or g not in GENRES):reject('新增作品需核准地域、体裁');continue
  external=r.get('external_work_id','');ib=isbn(r.get('isbn',''))
  if external and any(b not in matches and any(e.get('source_id')==sid and e.get('external_work_id')==external for e in b.get('catalogEvidence',[])) for b in books):reject('来源作品 ID 已绑定其他作品');continue
  if ib and any(b not in matches and (isbn(b.get('isbn',''))==ib or any(e.get('edition',{}).get('isbn')==ib for e in b.get('catalogEvidence',[]))) for b in books):reject('ISBN 与其他馆藏作品冲突');continue
  if matches and y and any(re.fullmatch(r'-?\d{1,4}',str(b.get('year',''))) and int(b['year'])!=int(y) for b in matches):reject('首发年份冲突，待人工处理');continue
  ev={'source_id':sid,'url':url,'external_work_id':r.get('external_work_id',''),'external_author_id':r.get('external_author_id',''),'fields':['title','author'],'notes':r.get('notes','')}
  if y:ev['fields'].append('first_year');ev['first_year']=y
  edition={k:r.get(k,'') for k in ('edition_title','edition_date','publisher','translator') if r.get(k)}
  if r.get('isbn'):edition['isbn']=isbn(r['isbn'])
  if edition:ev['edition']=edition
  if matches:
   changed=False
   for b in matches:
    e=b.setdefault('catalogEvidence',[])
    if ev not in e:e.append(ev);changed=True
    if not b.get('isbn') and edition.get('isbn'):b['isbn']=edition['isbn'];changed=True
    if y and b.get('year') in ('','待核对','年代待定',None):b['year']=y;b['period']=period(y);changed=True
   report['enriched' if changed else 'unchanged']+=1;continue
  if aid not in authors:
   authors[aid]={'name':a,'original':ao,'legacyName':ao,'aliases':[],'identityStatus':'local-provisional'};report['new_authors']+=1
  books.append(dict(country=c,province=p,author=a,authorOriginal=authors[aid]['original'],author_id=aid,title=t,original=orig or t,year=y or '待核对',genre=g,summary='书目已由所列来源核对，作品简介尚待补充。',isbn=edition.get('isbn',''),subtypes=[r['subtype']] if r.get('subtype') else [],styles=[],themes=[],traditions=[],period=period(y),catalogStatus='provisional',awards=[],prizes=[],source=url,catalogEvidence=[ev],relation='文学地域为编辑性关联，不等同国籍。'))
  report['added']+=1
 return report
def stage_aozora(path,out):
 if zipfile.is_zipfile(path):
  with zipfile.ZipFile(path) as z:
   names=[n for n in z.namelist() if n.lower().endswith('.csv')];assert len(names)==1,'ZIP 应包含一份 CSV';info=z.getinfo(names[0]);assert info.file_size<=100*1024*1024,'CSV 超过 100 MB';raw=z.read(info)
 else:raw=Path(path).read_bytes()
 reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')));required={'作品ID','作品名','人物ID','姓','名','役割フラグ','図書カードURL'}
 if not required.issubset(reader.fieldnames or []):raise ValueError('不是支持的青空文库 UTF-8 扩充目录')
 rows=[]
 for x in reader:
  if x['役割フラグ']!='著者':continue
  a=x['姓']+x['名'];t=x['作品名'];url=x['図書カードURL'].replace('http://','https://',1)
  rows.append(dict(review='pending',source_id='aozora',url=url,external_work_id=x['作品ID'],external_author_id=x['人物ID'],author=a,author_original=a,title=t,original=t,notes='初出原文：'+x.get('初出','')+'；待核实作者地域、中文译名、初出时间与作品/版本关系。'))
 csvout(out,rows);print(f'{len(rows)} 条著者书目进入审核 CSV；未直接发布。')
def stage_table(path,mapping,out):
 """Map a downloaded CSV or JSON list into review rows, never auto-approve."""
 cfg=json.loads(Path(mapping).read_text(encoding='utf-8'));sid=cfg['source_id']
 if sid not in SOURCES:raise ValueError('未知来源')
 if Path(path).suffix.lower()=='.json':
  data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
  for k in cfg.get('record_path',[]):data=data[k]
  if not isinstance(data,list):raise ValueError('JSON 记录路径应指向数组')
 else:
  with open(path,encoding=cfg.get('encoding','utf-8-sig'),newline='') as f:data=list(csv.DictReader(f))
 rows=[]
 for rec in data:
  if not isinstance(rec,dict):continue
  r={k:str(rec.get(v,'') or '') for k,v in cfg.get('fields',{}).items() if k in FIELDS and k not in ('review','source_id','new_author','author_id')}
  for k,v in cfg.get('defaults',{}).items():
   if k in FIELDS and k not in ('review','source_id','new_author','author_id'):r.setdefault(k,str(v))
  r.update(review='pending',source_id=sid);rows.append(r)
 csvout(out,rows);print(f'{len(rows)} 条原始书目已进入审核 CSV；没有发布。')
def main():
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
 q=sub.add_parser('stage-aozora');q.add_argument('file');q.add_argument('--out',required=True)
 q=sub.add_parser('stage-table');q.add_argument('file');q.add_argument('--mapping',required=True);q.add_argument('--out',required=True)
 q=sub.add_parser('apply');q.add_argument('html');q.add_argument('csv');q.add_argument('--out');q.add_argument('--report',required=True)
 q=sub.add_parser('authors');q.add_argument('html');q.add_argument('--out',required=True)
 a=p.parse_args()
 if a.cmd=='stage-aozora':stage_aozora(a.file,a.out);return
 if a.cmd=='stage-table':stage_table(a.file,a.mapping,a.out);return
 html,m,d=load(a.html)
 if a.cmd=='authors':
  with open(a.out,'w',encoding='utf-8-sig',newline='') as f:
   w=csv.writer(f);w.writerow(['author_id','author','author_original']);w.writerows((k,v['name'],v['original']) for k,v in d['authors'].items());return
 report=merge(d,rowsin(a.csv));Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 if a.out:
  if Path(a.out).resolve()==Path(a.html).resolve():raise ValueError('请输出新文件，不覆盖输入原版')
  save(a.out,html,m,d)
 print(json.dumps({k:v for k,v in report.items() if k!='review_queue'}|{'pending':len(report['review_queue']),'written':bool(a.out)},ensure_ascii=False))
if __name__=='__main__':main()
