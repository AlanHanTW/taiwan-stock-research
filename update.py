#@title 2　資料整理與研究規則
import base64,lzma,json,os,math,re,time,gzip,statistics as st,html
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from lxml import html as lh
def save(f,x):
 tmp=f.with_suffix('.part')
 tmp.write_bytes(gzip.compress(json.dumps(x,ensure_ascii=False,allow_nan=False,separators=(',',':')).encode()))
 os.replace(tmp,f)
def read(f):
 return json.loads(gzip.decompress(f.read_bytes()))
def seed(root,data):
 root.mkdir(exist_ok=True,parents=True)
 f=root/'行情_201601_202611.json.gz'
 if not f.exists():save(f,json.loads(lzma.decompress(base64.b64decode(data))))
 ms=read(f)
 if len(ms)!=131 or sum(len(x[2]) for x in ms)!=234248:raise ValueError('底稿檢查失敗')
 for f in sorted(root.glob('月價_*.gz')):
  x=read(f)
  if x[0]!=str(pd.Period(ms[-1][0],'M')+1):raise ValueError('月份不連續 '+f.name)
  ms.append(x)
 return ms
def get(url):
 import requests
 r=requests.get(url,timeout=28)
 r.raise_for_status()
 return r.content
def weekly(raw,day):
 import io
 d=pd.read_csv(io.BytesIO(raw),dtype=str,encoding='utf-8-sig')
 if d.shape[1]!=6 or '持股分級' not in d.columns[2]:raise ValueError('集保格式不符')
 d.columns=['day','code','lv','people','shares','pct']
 if set(d.day.str.strip())!={day.replace('-','')}:raise ValueError('週別不符')
 return {c.strip():[float(p),int(n.replace(',',''))] for c,n,p in d.loc[d.lv.str.strip()=='15',['code','people','pct']].values if re.fullmatch('[1-9][0-9]{3}',c.strip()) and 0<=float(p)<=100}
def revenue(raw,m):
 y,mo=map(int,m.split('-'));out={}
 for enc in ['utf-8-sig','cp950']:
  s=raw.decode(enc,errors='replace')
  if '營收' in s:break
 tree=lh.fromstring(s)
 header=re.sub(r'\s+','',tree.text_content())[:1500]
 if not re.search(fr'{y-1911}年0?{mo}月',header) or '當月營收' not in header:raise ValueError('未確認營收年月 '+m)
 for row in tree.xpath('//tr'):
  cols=[''.join(td.itertext()).strip() for td in row.xpath('./td')]
  if len(cols)>=6 and re.fullmatch('[1-9][0-9]{3}',cols[0]):
   v=cols[2].replace(',','')
   if re.fullmatch('-?[0-9]+',v):out[cols[0]]=int(v)
 return out
def update_weeks(root,last):
 repo='wirelessr/tdcc-opendata-archive'
 try:
  tree=json.loads(get('https://api.github.com/repos/'+repo+'/git/trees/main?recursive=1'))['tree']
  fail=0
  for path in sorted([x['path'] for x in tree if re.fullmatch(r'snapshots/\d{4}/\d{4}-\d\d-\d\d.csv',x['path'])],reverse=True):
   day=Path(path).stem;f=root/('集保_'+day+'.gz')
   if f.exists() or day>last or day<(pd.Timestamp(last)-pd.Timedelta(days=70)).date().isoformat():continue
   try:
    x=weekly(get('https://raw.githubusercontent.com/'+repo+'/main/'+path),day)
    if len(x)<900:raise ValueError('集保筆數不足')
    save(f,x);fail=0
   except Exception as e:
    print(day,str(e)[:120]);fail+=1
    if fail>=3:break
   time.sleep(.6)
 except Exception as e:print('集保更新中斷',str(e)[:150])
 fail=0
def update_sales(root,last):
 fail=0
 for t in reversed(pd.period_range('2016-01',pd.Period(last[:7],'M')-1,freq='M')):
  f=root/('營收_'+str(t)+'.gz')
  if f.exists():continue
  try:
   a={}
   for market in ('sii','otc'):
    u=f'https://mopsov.twse.com.tw/nas/t21/{market}/t21sc03_{t.year-1911}_{t.month}_0.html'
    time.sleep(1.5)
    x=revenue(get(u),str(t))
    if len(x)<400:raise ValueError(market+' 筆數不足')
    a.update(x)
   save(f,a);fail=0;print('已存營收',t,len(a),flush=True)
  except Exception as e:
   fail+=1;print(t,str(e)[:130])
   if fail>=3:break
def universe(mode):
 import requests
 if mode=='40 檔連線測試':
  names="1101台泥 1102亞泥 1216統一 1301台塑 1303南亞 1326台化 1402遠東新 2002中鋼 2207和泰車 2301光寶科 2303聯電 2308台達電 2317鴻海 2327國巨 2330台積電 2345智邦 2357華碩 2379瑞昱 2382廣達 2395研華 2412中華電 2454聯發科 2603長榮 2609陽明 2615萬海 2801彰銀 2881富邦金 2882國泰金 2886兆豐金 2891中信金 2912統一超 3008大立光 3034聯詠 3045台灣大 3231緯創 3711日月光投控 4904遠傳 6488環球晶 8299群聯 8069元太"
  return {x[:4]+('.TWO' if x[:4] in ['6488','8299','8069'] else '.TW'):x[4:] for x in names.split()}
 out={}
 for suffix,url in [('.TW','https://openapi.twse.com.tw/v1/opendata/t187ap03_L'),('.TWO','https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O')]:
  r=requests.get(url,timeout=35);r.raise_for_status()
  part={}
  for row in r.json():
   row={k.strip():str(v).strip() for k,v in row.items()}
   c=row.get('公司代號') or row.get('SecuritiesCompanyCode') or row.get('CompanyCode','')
   if re.fullmatch('[1-9][0-9]{3}',c):part[c+suffix]=row.get('公司簡稱') or row.get('公司名稱') or row.get('CompanyName') or c
  if len(part)<400:raise RuntimeError('公司名單不完整，停止掃描。請檢查 '+url)
  print(suffix,len(part),'檔');out.update(part)
 return out

def group_quotes(frame):
 f=frame[['Open','Close','Adj Close','Volume']].dropna().copy()
 f=f[(f>0).all(axis=1)].sort_index()
 f=f[~f.index.duplicated(keep='last')]
 f['o']=f['Open']*(f['Adj Close']/f['Close'])
 f['v']=f['Volume']*f['Close']
 f['day']=f.index.strftime('%Y-%m-%d')
 return [[m,g.day.tolist(),float(g.o.iloc[0]),float(g['Adj Close'].iloc[-1]),float(g.v.sum())] for m,g in f.groupby(f.day.str[:7]) if all(math.isfinite(x) for x in [g.o.iloc[0],g['Adj Close'].iloc[-1],g.v.sum()])]
def picks(payload):
 ms=payload['months'][-13:]
 assert len(ms)==13
 m,days,rows=ms[-1]
 year,mo=map(int,m.split('-'))
 assert [x[0] for x in ms]==[f'{k//12}-{k%12+1:02d}' for k in range(year*12+mo-13,year*12+mo)]
 target=f'{year+mo//12}-{mo%12+1:02d}'
 db=[{x[0]:x for x in rr} for _,_,rr in ms]
 pool={}
 for c,name,f,l,o,p,v,k in rows:
  if l!=days[-1] or k<.7*len(days) or v/len(days)<5e6:continue
  h=[d.get(c) for d in db]
  if any(not r or r[3]!=ms[i][1][-1] or r[5]<=0 for i,r in enumerate(h)):continue
  pool[c]=[name,p/h[-2][5]-1,p/h[-4][5]-1,p/h[-7][5]-1,h[-2][5]/h[0][5]-1,v/len(days)]
 if len(pool)<10:raise ValueError('資料不足，無法排名')
 scores={c:0 for c in pool}
 for k,w in [(2,.3),(3,.4),(4,.3)]:
  arr=sorted(pool,key=lambda c:pool[c][k]);i=0
  while i<len(arr):
   j=i+1
   while j<len(arr) and pool[arr[i]][k]==pool[arr[j]][k]:j+=1
   for c in arr[i:j]:scores[c]+=w*50*(i+j-1)/(len(arr)-1)
   i=j
 codes=sorted(pool,key=lambda c:(-scores[c],c))[:10]
 return target,pool,scores,codes

def prices(root,ms,now):
 if str(pd.Period(ms[-1][0],'M')+1)>=now:return
 import yfinance as yf
 stocks=universe('上市櫃掃描')
 while str(pd.Period(ms[-1][0],'M')+1)<now:
  prev,days,rows=ms[-1];base={r[0]:r for r in rows}
  t=pd.Period(prev,'M')+1;m=str(t);end=str(t+1)+'-01'
  f=root/('進度_'+m+'.gz')
  data=read(f) if f.exists() else {}
  todo=sorted(set(stocks)-data.keys())
  for i in range(0,len(todo),20):
   batch=todo[i:i+20]
   df=yf.download(batch,start=days[-1],end=end,auto_adjust=False,group_by='ticker',threads=3,progress=False,multi_level_index=True,timeout=25)
   if df.empty:raise ValueError('行情無回應，保留已下載進度')
   for sym in batch:
    if sym not in df.columns.get_level_values(0):continue
    a=group_quotes(df[sym]);c=sym.split('.')[0]
    if not a or a[-1][0]!=m:continue
    scale=1
    if c in base and base[c][3]==days[-1]:
     if a[0][0]!=prev or a[0][1][-1]!=days[-1]:continue
     scale=base[c][5]/a[0][3]
    _,ds,o,p,v=a[-1];data[sym]=[ds,[c,stocks[sym],ds[0],ds[-1],o*scale,p*scale,v,len(ds)]]
   save(f,data);print(m,len(data),'/',len(stocks),flush=True);time.sleep(2)
  dates=sorted({d for ds,r in data.values() for d in ds})
  rr=[data[k][1] for k in sorted(data) if k in stocks]
  if not dates or sum(r[3]==dates[-1] for r in rr)<.9*len(stocks) or (pd.Timestamp(end)-pd.Timestamp(dates[-1])).days>7 or (pd.Timestamp(dates[0])-pd.Timestamp(m+'-01')).days>7:
   save(f,{k:v for k,v in data.items() if dates and v[1][3]==dates[-1] and v[1][2]==dates[0]} if dates and (pd.Timestamp(end)-pd.Timestamp(dates[-1])).days<=7 and (pd.Timestamp(dates[0])-pd.Timestamp(m+'-01')).days<=7 else {})
   raise ValueError('月初或月底行情覆蓋不足，暫不發新名單')
  item=[m,dates,rr];save(root/('月價_'+m+'.gz'),item);ms.append(item)
def factors(root,prefix):
 return {f.stem.split('_')[1]:read(f) for f in root.glob(prefix+'_*.gz')}
def rank13(h,rev,w):
 target,p,s,_=picks({'months':h})
 db=[{r[0]:r[5] for r in rows} for m,d,rows in h]
 top=sorted(p,key=lambda c:(-s[c],c))[:100]
 def vol(c):return st.stdev(b[c]/a[c]-1 for a,b in zip(db,db[1:]))
 low=sorted(top,key=vol)
 ref=pd.Timestamp(h[-1][1][-1])-pd.Timedelta(days=7)
 weeks=sorted(d for d in w if pd.Timestamp(d)<=ref)
 chip={};growth={}
 if weeks and (ref-pd.Timestamp(weeks[-1])).days<=7:
  end=weeks[-1];start=pd.Timestamp(end)-pd.Timedelta(weeks=4)
  d=min(weeks,key=lambda k:abs(pd.Timestamp(k)-start))
  if abs((pd.Timestamp(d)-start).days)<=3:
   chip={c:w[end][c][0]-w[d][c][0] for c in top if c in w[end] and c in w[d]}
 m=pd.Period(h[-1][0],'M')-1
 a,b=[rev.get(str(x),{}) for x in (m,m-12)]
 growth={c:a[c]/b[c]-1 for c in top if c in a and b.get(c,0)>0}
 def filt(order,fs):
  if sum(all(c in f for f in fs) for c in top)<90:return None
  return [c for c in order if all(f.get(c,-1)>0 for f in fs)]
 return target,p,{'A':top,'B':low,'C':filt(top,[chip]),'D':filt(top,[growth]),'E':filt(low,[chip,growth])}
def study(ms,root):
 rev=factors(root,'營收');w=factors(root,'集保')
 hist={};missing=[]
 for j in range(13,len(ms)+1):
  target,p,groups=rank13(ms[j-13:j],rev,w)
  if j==len(ms):break
  m,d,rows=ms[j];assert target==m
  r={x[0]:x[5]/x[4]*.994-1 for x in rows if x[0] in p and x[2]==d[0] and x[3]==d[-1]}
  if len(r)<.90*len(p):missing.append(m);continue
  hist[m]={}
  for k,L in groups.items():
   for n in (3,5,10):
    if L is not None and len(L)>=n and set(L[:n])<=r.keys():hist[m][k,n]=st.mean(r[c] for c in L[:n])
 return target,p,groups,hist,len(rev),len(w),missing
def scan(ms,w,asof):
 days=sorted(k for k in w if k<=asof)
 if not days:return '尚未取得集保週檔',[],0
 last=days[-1];d=pd.Timestamp(last)
 def week(n):
  target=d-pd.Timedelta(weeks=n)
  k=min(days,key=lambda x:abs(pd.Timestamp(x)-target))
  return k if abs((pd.Timestamp(k)-target).days)<=3 else None
 base=week(4)
 if not base:return last+' 缺少四週前對照檔',[],0
 prior={r[0]:r for r in ms[-2][2]};out=[];cnt=0
 for c,name,f,l,o,p,v,k in ms[-1][2]:
  if c not in w[base] or c not in w[last]:continue
  cnt+=1;a,n=w[last][c];b,h=w[base][c]
  seq=[w.get(week(i),{}).get(c,[None])[0] for i in range(5)]
  if a<=b and n<=h:continue
  streak=0
  for u,z in zip(seq,seq[1:]):
   if u is None or z is None or u<=z:break
   streak+=1
  ret=(p/prior[c][5]-1)*100 if l==ms[-1][1][-1] and c in prior and prior[c][3]==ms[-2][1][-1] else None
  out.append([c,name,round(a-b,4),n-h,round(a,4),n,streak,ret,b,h])
 return base+' → '+last+(' ｜資料已超過 10 天' if (pd.Timestamp(asof)-d).days>10 else ''),sorted(out,key=lambda r:(-r[2],-r[3],r[0])),cnt
def head(title):
 return '''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>'''+title+'''</title><style>
 body{max-width:1060px;margin:auto;padding:22px;background:#f3f7f6;color:#152f3c;font:16px/1.65 system-ui}
 h1{font-size:28px;line-height:1.3}h2{font-size:21px}b,small{color:#076e63}section{background:white;border:1px solid #dde6e3;padding:18px;border-radius:15px;margin:15px 0}p{font-size:15px}div{overflow:auto;max-height:65vh}
 table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;white-space:nowrap}th,td{padding:10px;text-align:right;border-bottom:1px solid #dae6e4}th{position:sticky;top:0;background:#e6f1ee}td:first-child,th:first-child{text-align:left}
 input,select{max-width:100%;padding:9px;border:1px solid #95b7ad;background:white;font:inherit;border-radius:8px;margin:4px}summary{cursor:pointer}tr:hover{background:#ecf9f5}
 </style><body><b>台股研究　/　個人觀察簿</b><h1>'''+title+'</h1>'
def watch(ms,w,asof):
 msg,rows,cnt=scan(ms,w,asof)
 page=head('千張大戶增加了哪些股票？')+f'<section><b>{msg}</b><p>以 {ms[-1][0]} 行情名單為範圍，{cnt:,} / {len(ms[-1][2]):,} 檔可比較。四週持股比提高 {sum(r[2]>0 for r in rows)} 檔，戶數增加 {sum(r[3]>0 for r in rows)} 檔，兩者都增 {sum(r[2]>0 and r[3]>0 for r in rows)} 檔。</p>'
 if not cnt:return page+'無法比較，請檢查集保連線與週檔日期。缺資料不等於無人增持。</section></body></html>'
 page+='''<select id="kind"><option>持股比增加</option><option>戶數增加</option><option>兩者都增加</option><option>任一增加</option></select><input type="search" id="q" placeholder="代號或公司名稱"><select id="ord"><option>依持股比增幅</option><option>依增加戶數</option><option>依連增週數</option><option>依月漲幅由低至高</option></select><p id="count"></p><div><table><thead><tr><th>股票</th><th>持股比變化</th><th>戶數變化</th><th>最新持股比</th><th>最新戶數</th><th>連增週數</th><th>'''+ms[-1][0]+''' 月漲跌</th><th>原持股比</th><th>原戶數</th></tr></thead><tbody id="list"></tbody></table></div></section>
 <p>集保第 15 級（超過 1,000 張）。持股比變化以百分點表示，連增週數計算持股比，最多看四週，缺週中止。月漲跌採最近完整月的還原收盤價對上月末，和集保週期可能不同。只列任一指標增加的股票，缺任一端週檔的股票排除。</p>
 <p>大戶級距變化可能來自跨過門檻、股本變化或持股移轉，不能直接推論為買超。資料來自臺灣集中保管結算所股權分散表（政府資料開放授權條款第 1 版，經 wirelessr/tdcc-opendata-archive 彙整）及 Yahoo 行情。固定快照，僅供研究。</p>
 <script>const rows='''+json.dumps(rows,ensure_ascii=False).replace('<',r'\u003c')+''';
 const el=id=>document.getElementById(id),sign=n=>(n>0?"+":"")+n;
 function show(){let kind=el('kind').selectedIndex,k=[2,3,6,7][el('ord').selectedIndex],q=el('q').value.trim().toLowerCase();
 let a=rows.filter(r=>[r[2]>0,r[3]>0,r[2]>0&&r[3]>0,true][kind]&&(r[0]+r[1]).toLowerCase().includes(q)).sort((a,b)=>k===7?(a[k]??Infinity)-(b[k]??Infinity):b[k]-a[k]);
 el('count').textContent='符合條件 '+a.length+' 檔';let t=el('list');t.replaceChildren();
 for(let r of a){let tr=t.insertRow();for(let v of [r[0]+' '+r[1],sign(r[2])+' 個百分點',sign(r[3]),r[4]+'%',r[5],r[6],r[7]==null?'—':sign(r[7].toFixed(2))+'%',r[8]+'%',r[9]])tr.insertCell().textContent=v}}
 document.addEventListener('input',show);show()</script></body></html>'''
 return page
def check(ms,w):
 data=[]
 for j in range(1,len(ms)):
  m,d,rows=ms[j]
  cutoff=(pd.Timestamp(ms[j-1][1][-1])-pd.Timedelta(days=7)).date().isoformat()
  days=sorted(x for x in w if x<=cutoff)
  if not days or (pd.Timestamp(cutoff)-pd.Timestamp(days[-1])).days>7:continue
  end=days[-1];t=pd.Timestamp(end)-pd.Timedelta(weeks=4)
  start=min(days,key=lambda x:abs(pd.Timestamp(x)-t))
  if abs((pd.Timestamp(start)-t).days)>3:continue
  r={x[0]:x[5]/x[4]*.994-1 for x in rows if x[2]==d[0] and x[3]==d[-1]}
  buckets=[[],[]];count=0
  for row in ms[j-1][2]:
   c=row[0]
   if c not in w[start] or c not in w[end]:continue
   count+=1
   if c in r:buckets[int(w[end][c][0]>w[start][c][0])].append(r[c])
  if count<.9*len(ms[j-1][2]) or sum(map(len,buckets))<.9*count or not all(buckets):continue
  data.append([m,end,*[(len(a),st.mean(x>=.10 for x in a),st.mean(x>0 for x in a)) for a in buckets[::-1]]])
 return data
def report(ms,root):
 t,p,groups,hist,nr,nw,skip=study(ms,root)
 a=check(ms,factors(root,'集保'))
 s=head('大戶持股比增加後，隔月比較容易大漲嗎？')
 s+=f'<p>行情 {ms[0][0]} 至 {ms[-1][0]}　·　{sum(len(x[2]) for x in ms):,} 筆　·　營收 {nr} 個月　·　集保 {nw} 週</p><section>'
 if not a:s+='沒有可配對的集保月份，無法判斷。下表僅顯示有資料的研究結果。'
 else:
  a1,a2=[st.mean(r[i][1] for r in a) for i in [2,3]]
  s+=f'<b>隔月淨漲達 10% 的比例，增持組 {a1:.1%}，未增加組 {a2:.1%}</b><p>各月等權，共 {len(a)} 個月，差 {(a1-a2)*100:+.2f} 個百分點。描述歷史，不代表未來機率。</p><div><table><tr><th>持有月</th><th>集保日</th><th>增持組檔數</th><th>漲達10%</th><th>獲利</th><th>未增加組檔數</th><th>漲達10%</th><th>獲利</th></tr>'
  for m,e,b,c in a:s+=f'<tr><td>{m}</td><td>{e}</td>'+''.join(f'<td>{n}</td><td>{v:.1%}</td><td>{g:.1%}</td>' for n,v,g in [b,c])+'</tr>'
  s+='</table></div>'
 s+='''<p>以前月行情名單比較四週持股比，只用距訊號月末至少 7 天的週檔（公告時間的保守假設）。不先篩動能。集保或首尾價格覆蓋不足 90% 則跳過該月，缺價股票排除。首日開盤買、月底收盤賣，還原價格比乘 0.994 再減 1。大漲按月底淨報酬計算。</p></section>
 <h2>五組月選策略</h2><p>A 動能　B 動能搭配低波動　C 動能與大戶　D 動能與營收　E 三者加低波動</p>
 <section><div><table><tr><th>策略</th><th>同時可比月數</th><th>獲利月份</th><th>月勝率</th><th>同期 A 勝率</th><th>平均月報酬</th><th>最差月</th></tr>'''
 for k in groups:
  for n in (3,5,10):
   pair=[(r[k,n],r['A',n]) for r in hist.values() if (k,n) in r and ('A',n) in r and ('A',10) in r]
   s+=f'<tr><td>{k}　{n} 檔</td><td>{len(pair)}</td>'
   if pair:
    x,y=zip(*pair);win=sum(v>0 for v in x)
    s+=f'<td>{win}</td><td>{win/len(x):.1%}</td><td>{st.mean(v>0 for v in y):.1%}</td><td>{st.mean(x):.2%}</td><td>{min(x):.2%}</td>'
   else:s+='<td colspan="5">資料或候選不足</td>'
   s+='</tr>'
 s+='''</table></div></section><p>各列限 A 前 10 檔及當列均有完整報酬的月份，等權計算，未滿指定檔數不計入。日均成交額至少 500 萬元、有連續 13 個月末價格且最近一月交易天數達 70%。動能依近 3、6 月及跳過最近月的長期報酬排名加權 30%、40%、30%。B、E 於動能前 100 檔按近 12 個月月報酬標準差由低到高挑選。C、E 要求四週持股比上升，D、E 要求訊號月之前一月營收年增為正。因子在前 100 名覆蓋須達 90%。營收採歷史彙總表，無逐筆公告與更正時點，僅供探索。名單有存活者偏差。資料來自 Yahoo、公開資訊觀測站、臺灣集中保管結算所（經 wirelessr/tdcc-opendata-archive，政府資料開放授權條款第 1 版）。</p></body></html>'''
 return s

def dashboard(page,now,day,month,count,total,preview=False):
 slug=os.getenv('GITHUB_REPOSITORY','alanhan0616-source/taiwan-stock-research')
 if not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+',slug):raise ValueError('Invalid repository')
 repo='https://github.com/'+slug+'/actions'
 event={'schedule':'自動排程','workflow_dispatch':'手動執行'}.get(os.getenv('GITHUB_EVENT_NAME'),'本機產生')
 stamp=now.strftime('%Y/%m/%d %H:%M')
 if preview: stamp='預覽模式';event='示範資料'
 new=f"""<style>
 #status{{padding:20px;background:#103b40;color:#f5fffa;margin-top:18px}}
 #status a{{color:#c2f5dc;font-size:14px;text-underline-offset:4px}}
 #status header{{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}}
 #status dl{{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:16px 0;border-block:1px solid #ffffff36;padding:14px 0}}
 #status dt{{font-size:13px;color:#b4d6d1}}#status dd{{margin:2px 0 0;font-weight:600;font-size:17px;font-variant-numeric:tabular-nums}}
 #status p{{margin:5px 0;font-size:14px}}#signal{{background:#dcf8e9;color:#114c39;border-radius:7px;padding:5px 10px}}
 #signal.alert{{background:#ffe3df;color:#942819}}#signal.warn{{background:#fff0c7;color:#744400}}
 @media(max-width:580px){{body{{padding:12px}}#status{{padding:14px}}#status dl{{grid-template-columns:1fr 1fr}}#status dd{{font-size:15px}}}}
 </style><section id="status"><header><strong id="signal" role="status">正在檢查資料日期</strong>
 <a href="{repo}/workflows/update.yml" target="_blank" rel="noopener">查看執行紀錄 ↗</a></header>
 <dl>"""
 for key,val in [('本頁產生時間（台灣）',stamp),('最新集保日',day),('月行情',month),('可比較比例',f'{count/total:.1%}（{count:,}/{total:,}）'),('下次排程（台灣）','<span id="nextRun">計算中</span>')]:
  new+=f'<div style="overflow:visible"><dt>{key}</dt><dd>{val}</dd></div>'
 new+=f"""</dl><p>本頁來源 · {event}　<span id="runInfo"></span></p>
 <p>每週六及每月 1 日 10:30 預計執行。來源尚未公布新資料時，集保日可能維持不變。</p>
 <noscript>請啟用 JavaScript 或點選執行紀錄確認狀態。</noscript></section>
 <script>(()=>{{const slug={json.dumps(slug)}, built={int(now.timestamp()*1000)}, chip="{day}", month="{month}", demo={json.dumps(preview)};
 """+r"""
 const oneDay=86400000, offset=28800000, signal=document.querySelector('#signal'), info=document.querySelector('#runInfo');
 function slot(t){
   const d=new Date(t+offset);
   d.setUTCHours(10,30,0,0);
   while(d.getTime()-offset<=t || (d.getUTCDay()!==6 && d.getUTCDate()!==1))d.setUTCDate(d.getUTCDate()+1);
   return d.getTime()-offset;
 }
 function fmt(t){return new Date(t+offset).toISOString().slice(0,16).replace('T',' ').replaceAll('-','/')}
 function showState(v,cls=''){signal.className=cls;signal.textContent=v}
 async function inspect(){
   const now=demo?built:Date.now(), tw=new Date(now+offset);
   document.querySelector('#nextRun').textContent=fmt(slot(now));
   const old=Math.floor((now+offset)/oneDay)-Date.parse(chip+'T00:00:00Z')/oneDay>10;
   const prev=new Date(Date.UTC(tw.getUTCFullYear(),tw.getUTCMonth()-1,1)).toISOString().slice(0,7);
   let warnings=[];
   if(old)warnings.push('集保資料超過 10 天');
   if(month<prev)warnings.push('上月行情待更新');
   if(now>slot(built)+2*3600000)warnings.push('排程後尚未看到新版');
   const paint=()=>showState(warnings.join(' · ')||'資料在期限內',warnings.length?'alert':'');
   paint();
   if(demo){info.textContent='離線預覽，未查詢 GitHub';return}
   info.textContent='查詢執行紀錄中…';
   try{
     const res=await fetch('https://api.github.com/repos/'+slug+'/actions/workflows/update.yml/runs?branch=main&per_page=10',{cache:'no-store',signal:AbortSignal.timeout(8000)});
     if(!res.ok)throw Error();
     const runs=(await res.json()).workflow_runs, r=runs[0];
     const label=r.event==='schedule'?'排程':r.event==='workflow_dispatch'?'手動':'其他';
     const last=runs.find(x=>x.conclusion==='success');
     const state=r.status!=='completed'?'尚未完成':r.conclusion==='success'?'成功':r.conclusion==='failure'?'失敗':'未成功';
     info.textContent='最新執行 #'+r.run_number+'（'+label+'）'+state+(last?' ｜最近成功完成 '+fmt(Date.parse(last.updated_at)):'');
     if(r.status==='completed'&&r.conclusion!=='success')warnings.unshift('最新執行'+state);
     if(r.conclusion==='success'&&Date.parse(r.created_at)>built+60000)warnings.push('可能仍顯示舊頁，請重新整理');
     paint();
   }catch{
     info.textContent='暫時無法查詢 GitHub，請點上方執行紀錄。';
     if(!warnings.length)showState('資料在期限內 · 執行狀態未確認','warn');
   }
 }
 inspect();document.addEventListener('visibilitychange',()=>{if(!document.hidden)inspect()});
 })()</script>"""
 return page.replace('</h1>','</h1>'+new,1)

if __name__ == '__main__':
 root=Path(__file__).resolve().parent/'data'
 today=datetime.now(ZoneInfo('Asia/Taipei')).date().isoformat()
 ms=seed(root,'')
 update_weeks(root,today)
 prices(root,ms,today[:7])
 w=factors(root,'集保')
 msg,rows,cnt=scan(ms,w,today)
 if not w or (pd.Timestamp(today)-pd.Timestamp(max(w))).days>10 or cnt<.9*len(ms[-1][2]):
  raise RuntimeError('集保資料過期或覆蓋不足，保留原網站')
 page=watch(ms,w,today).replace('固定快照，僅供研究。','每週更新的資料快照，僅供研究。')
 page=dashboard(page,datetime.now(ZoneInfo('Asia/Taipei')),max(w),ms[-1][0],cnt,len(ms[-1][2]))
 out=root.parent/'index.html'
 tmp=out.with_suffix('.part');tmp.write_text(page,encoding='utf-8');os.replace(tmp,out)
 print(msg,cnt)
