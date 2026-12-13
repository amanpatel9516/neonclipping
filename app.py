from pathlib import Path
import json, subprocess, uuid, threading, shutil
import sys
import time
import os
# Ensure FFmpeg is on PATH if installed via WinGet
ffmpeg_bin = Path(os.environ.get('LOCALAPPDATA', '')) / 'Microsoft' / 'WinGet' / 'Packages'
if ffmpeg_bin.exists():
 for f in ffmpeg_bin.glob('**/ffmpeg.exe'):
  p_dir = str(f.parent)
  if p_dir not in os.environ.get('PATH', ''):
   os.environ['PATH'] = p_dir + os.pathsep + os.environ.get('PATH', '')
  break
import yt_dlp
from standalone import attach
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, RedirectResponse
import uvicorn
import math
from layouts import CATALOG, geometry, render_graph, text_positions
from captions import transcribe, large_v3, write as write_captions
ROOT=Path(__file__).resolve().parent
DATA=ROOT/'data';DATA.mkdir(exist_ok=True)
app=FastAPI()
state={}
def probe(p):
 r=subprocess.run(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(p)],capture_output=True,text=True,check=True)
 j=json.loads(r.stdout);v=next(x for x in j['streams'] if x['codec_type']=='video')
 return {'w':v['width'],'h':v['height'],'duration':float(j['format']['duration'])}
@app.get('/')
def home():
    return HTMLResponse(
        (ROOT/'index.html').read_text(encoding='utf-8'),
        headers={'Cache-Control': 'no-cache, no-store, must-revalidate', 'Pragma': 'no-cache'}
    )
attach(app,DATA,state,probe)
@app.get('/layouts')
def native_layouts(top:float=.32):
 try:return [{'id':key,'name':name,'description':description,**geometry(key,top),**text_positions(key,top)} for key,name,description in CATALOG]
 except ValueError as e:raise HTTPException(400,str(e))

@app.post('/upload')
async def upload(file:UploadFile=File(...)):
 id=uuid.uuid4().hex;p=DATA/(id+'.mp4')
 with p.open('wb') as out:
  while b:=await file.read(4*1024*1024):out.write(b)
 try:m=probe(p)
 except Exception:
  p.unlink(missing_ok=True);raise HTTPException(400,'Choose a playable video file.')
 return {'id':id,**m}
import projects, re
@app.get('/media/{id}')
def media(id:str):
 if not re.match(r'^[a-zA-Z0-9_\-\.]+$', id):raise HTTPException(404)
 p = projects.find_clip_file(id)
 if not p or not p.exists():raise HTTPException(404)
 return FileResponse(p,media_type='video/mp4')
@app.get('/assets/{path:path}')
def assets(path:str):
 no_cache_headers = {'Cache-Control': 'no-cache, no-store, must-revalidate', 'Pragma': 'no-cache'}
 p=(ROOT/'assets'/path).resolve()
 if p.exists() and p.is_file() and str(p).startswith(str((ROOT/'assets').resolve())):
  return FileResponse(p, headers=no_cache_headers)
 if path.startswith('projects/'):
  pp=(DATA/path).resolve()
  if pp.exists() and pp.is_file() and str(pp).startswith(str((DATA/'projects').resolve())):
   return FileResponse(pp, headers=no_cache_headers)
 p_root=(ROOT/path).resolve()
 if p_root.exists() and p_root.is_file() and str(p_root).startswith(str(ROOT.resolve())) and path in ('app.js','style.css','favicon.svg'):
  return FileResponse(p_root, headers=no_cache_headers)
 raise HTTPException(404)

@app.get('/favicon.ico')
def favicon():
 p=ROOT/'assets'/'favicon.svg'
 if p.exists():return FileResponse(p,media_type='image/svg+xml')
 raise HTTPException(404)
@app.get('/text/{id}/{kind}')
def text_file(id:str,kind:str):
 if not re.match(r'^[a-zA-Z0-9_\-\.]+$', id) or kind not in ('srt','ass'):raise HTTPException(404)
 p = projects.find_text_file(id, kind)
 if not p or not p.exists():raise HTTPException(404)
 return FileResponse(p,filename='apclip-'+id+'.'+kind)
@app.get('/library')
def library():
 records=[]
 groups=app.reedit_groups()
 for f in DATA.glob('*.json'):
  if f.name.endswith(('.state.json','.request.json','.words.json')):continue
  try:
   j=json.loads(f.read_text());result=j.get('result',{})
   if result.get('status')=='done' and not j.get('superseded_by') and (DATA/(f.stem+'.mp4')).exists():
    records.append({'id':f.stem,'title':j.get('settings',{}).get('title') or 'NeonClipping clip','created':f.stat().st_mtime,'meta':result.get('meta',{}),'settings':j.get('settings',{}),'srt':bool(result.get('srt')) and (DATA/(f.stem+'.srt')).exists(),**app.reedit_metadata(f.stem,j,groups)})
  except (ValueError,OSError):pass
 return sorted(records,key=lambda j:j['created'],reverse=True)

def source_range(b):
 id=str(b.get('id',''))
 if not id.isalnum() or not (DATA/(id+'.mp4')).exists():raise HTTPException(400,'Wait for source download, or upload a video.')
 src=DATA/(id+'.mp4');m=probe(src)
 try:start=float(b.get('start',0));end=float(b.get('end',min(30,m['duration'])))
 except (TypeError,ValueError):raise HTTPException(400,'Invalid time range.')
 if not all(map(math.isfinite,(start,end))) or not 0<=start<end<=m['duration']+.1:raise HTTPException(400,'Check start and end times.')
 if end-start>600:raise HTTPException(400,'Choose a clip shorter than 10 minutes.')
 return id,src,m,start,end

@app.post('/transcribe')
def caption_job(b:dict):
 id,src,m,start,end=source_range(b);job=uuid.uuid4().hex
 state[job]={'status':'running','message':'Starting local captions'}
 language=b.get('language') or None
 if language not in (None,'hi','en','hinglish'):raise HTTPException(400,'Choose Auto, Hinglish, Hindi or English.')
 def work():
  try:
   result=transcribe(src,start,end,DATA,lambda msg:state[job].update(message=msg),language)
   state[job]={'status':'done',**result,'source_id':id,'start':start,'end':end}
  except Exception as e:state[job]={'status':'error','error':'Caption generation failed: '+str(e)[-500:]}
 threading.Thread(target=work,daemon=True).start();return {'job':job}

@app.post('/export')
def export(b:dict):
 id,src,m,start,end=source_range(b)
 layout=b.get('layout','stack')
 if layout not in {x[0] for x in CATALOG}:raise HTTPException(400,'Choose a valid layout.')
 style=b.get('caption_style','gta')
 if style not in ('gta','bold','clean','hormozi','mrbeast'):raise HTTPException(400,'Choose a valid caption style.')
 try:
  top=float(b.get('top',.32));position=int(b.get('caption_y',1450))
  if not math.isfinite(top) or not .2<=top<=.5 or not 400<=position<=1750:raise ValueError()
  rects=[]
  for key in ['cam','game']:
   r=b[key];values=[float(r[k]) for k in ('x','y','w','h')]
   if not all(map(math.isfinite,values)) or min(values)<0 or values[2]<.01 or values[3]<.01:raise ValueError()
   x=max(0,min(m['w']-2,int(values[0]*m['w'])));y=max(0,min(m['h']-2,int(values[1]*m['h'])))
   w=max(2,min(m['w']-x,int(values[2]*m['w'])));h=max(2,min(m['h']-y,int(values[3]*m['h'])))
   rects.append((x,y,w,h))
 except (KeyError,ValueError,TypeError,OverflowError):raise HTTPException(400,'Check crop regions, face height and caption position.')
 graph=render_graph(layout,rects,top)
 job=uuid.uuid4().hex;out=DATA/(job+'.mp4');state[job]={'status':'running','message':'Preparing export'}
 def work():
  try:
   words=[]
   if b.get('captions',False):
    if isinstance(b.get('words'),list):
     for word in b['words'][:2000]:
      a=float(word['start']);z=float(word['end']);text=str(word['text'])[:100]
      if math.isfinite(a) and math.isfinite(z) and 0<=a<z<=end-start+.1:words.append({'start':a,'end':z,'text':text})
    else:words=transcribe(src,start,end,DATA,lambda msg:state[job].update(message=msg),b.get('language') or None)['words']
   placement=text_positions(layout,top,position);hook_y=placement['hook_y'];caption_pos=placement['caption_y']
   ass,srt=write_captions(words,style,DATA,job,str(b.get('hook','')),caption_pos,hook_y)
   import avatar_overlay, social_pack
   avatar_mode = b.get('avatar', 'mascot_auto')
   avatar_path, chosen_expr = avatar_overlay.pick_overlay(avatar_mode, b.get('features'))
   if avatar_path:
    avatar_in = ['-i', str(avatar_path)]
    fc = graph + f';[base]ass={ass}[v_sub];[1:v]scale=210:210[av];[v_sub][av]overlay=840:65[v]'
   else:
    avatar_in = []
    fc = graph + f';[base]ass={ass}[v]'
   state[job].update(message='Rendering vertical clip with '+style+' captions' if words else 'Rendering vertical clip')
   base = ['ffmpeg', '-y', '-v', 'error', '-threads', '0', '-ss', str(start), '-t', str(end-start), '-i', str(src)] + avatar_in + ['-filter_complex', fc, '-map', '[v]', '-map', '0:a?', '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart']
   encoders = [['-c:v', 'libx264', '-crf', '22', '-preset', 'veryfast', '-threads', '0']]
   if os.environ.get('NEONCLIPPING_USE_NVENC') == '1':
    encoders.insert(0, ['-c:v', 'h264_nvenc', '-preset', 'p4', '-cq', '21'])
   for encoder in encoders:
    r = subprocess.run(base + encoder + ['-pix_fmt', 'yuv420p', str(out)], capture_output=True, text=True, cwd=str(DATA))
    if r.returncode == 0: break
   if r.returncode: raise RuntimeError(r.stderr[-900:])
   clip_dir = DATA / 'clips' / job
   clip_dir.mkdir(parents=True, exist_ok=True)
   try: shutil.copy2(out, clip_dir / f'{job}.mp4')
   except Exception: pass
   proj_target = b.get('project_name') or b.get('project_id') or b.get('project_folder') or ''
   social = social_pack.generate_social_metadata(
    title=b.get('title') or b.get('hook') or 'Viral Highlight',
    hook=b.get('hook') or '',
    features=b.get('features') or {},
    job_id=job,
    output_dir=clip_dir,
    words=b.get('words'),
    source_title=b.get('source_title', ''),
    source_url=b.get('source_url', ''),
    project_name=proj_target
   )
   finished = {'status':'done','file':job,'meta':probe(out),'encoder':encoder[1],'caption_words':len(words),'srt':f'/text/{job}/srt' if words else None,'avatar':chosen_expr,'social':social,'folder':str(clip_dir)}
   if proj_target:
    try:
     p_obj = projects.get_or_create_project(proj_target, source_url=b.get('source_url', ''), source_title=b.get('source_title', ''))
     p_res = projects.add_clip_to_project(
      project_id_or_folder=p_obj['id'],
      clip_id=job,
      mp4_path=out,
      srt_path=(DATA / f"{job}.srt") if words else None,
      metadata=social,
      clip_settings=b
     )
     finished['project'] = p_obj['id']
     finished['project_folder'] = p_obj['folder']
     finished['project_path'] = p_obj['path']
     finished['folder'] = p_obj['path']
     if p_res and p_res.get('clips'):
      c_match = next((c for c in p_res['clips'] if c.get('id') == job), None)
      if c_match:
       finished['clip_name'] = c_match.get('clip_name')
       finished['subtitle'] = c_match.get('subtitle')
    except Exception as err:
     print('Project add_clip error:', err)
   (DATA/(job+'.json')).write_text(json.dumps({'source':id,'settings':{**b,'words':words,'caption_y':caption_pos},'result':finished},indent=2),encoding='utf-8')
   state[job]=finished
  except Exception as e:state[job]={'status':'error','error':str(e)}
 threading.Thread(target=work,daemon=True).start();return {'job':job}
PAD=4.0         # seconds fetched before a section: yt-dlp cuts on a keyframe, export trims exactly
FAST_OVER=600   # seconds: longer videos go audio-first, short ones are downloaded whole
def _yt(opts):
 return yt_dlp.YoutubeDL({'noplaylist':True,'quiet':True,'no_warnings':True,'socket_timeout':20,'retries':3,'fragment_retries':3,'concurrent_fragment_downloads':6,**opts})
def _dur(p):
 r=subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(p)],capture_output=True,text=True,check=True);return float(r.stdout.strip())

def _pcm(path,start=None,length=None):
 import numpy as np
 cmd=['ffmpeg','-v','error']+(['-ss',f'{max(0,start):.2f}'] if start is not None else [])+(['-t',f'{length:.2f}'] if length else [])+['-i',str(path),'-vn','-ac','1','-ar','8000','-f','s16le','pipe:1']
 return np.frombuffer(subprocess.run(cmd,capture_output=True).stdout,dtype=np.int16).astype('float32')
def section_start(audio_file,section_file,expected):
 """Where the downloaded section really begins in the source (it is cut on a keyframe), found by matching its sound to the audio track."""
 import numpy as np
 needle=_pcm(section_file,0,25)
 if len(needle)<8000*5 or float(np.abs(needle).mean())<20:return expected
 a0=max(0,expected-20);hay=_pcm(audio_file,a0,20+20+len(needle)/8000+2)
 if len(hay)<len(needle):return expected
 size=1<<(len(hay)+len(needle)).bit_length()
 corr=np.fft.irfft(np.fft.rfft(hay,size)*np.conj(np.fft.rfft(needle,size)),size)[:len(hay)-len(needle)+1]
 return a0+int(np.argmax(corr))/8000

def axes(f):
 """Four readable 0-100 axes from the scoring features (None = not measured for this clip)."""
 def mean(keys):
  v=[f[k] for k in keys if f.get(k) is not None]
  return round(100*sum(v)/len(v)) if v else None
 return {'energy':mean(('loud','shout')),'action':mean(('motion','flash','strobe')),'words':mean(('words',)),'ai':mean(('llm',)),'chat':mean(('chat',))}

@app.post('/make')
def make(b:dict):
 """One click. Short video: download, smart highlights, export. Long video (PeakCut-style): download AUDIO only, pick moments from
 audio + transcript, then fetch just those video sections. Clips stream into state[job]['clips']."""
 url,src0=app.neon['new_source'](b);save=app.neon['save']
 project_target=b.get('project_name') or b.get('project_id') or b.get('project_folder') or ''
 try:
  count=max(1,min(12,int(b.get('count',2))));max_len=max(10,min(180,float(b.get('max_len',b.get('length',35)))));min_len=max(5,min(max_len,float(b.get('min_len',20))))
 except (TypeError,ValueError):raise HTTPException(400,'Choose a valid clip count and length range.')
 mode='deep' if b.get('mode')=='deep' else 'fast'
 acc=b.get('accurate','accurate');acc='fast' if acc in (False,'fast') else 'best' if acc=='best' else 'accurate'
 layout=b.get('layout','blur');style=b.get('caption_style','gta');language=b.get('language') or None
 from translit import to_hinglish
 top_h=b.get('top');cam=b.get('cam') or {'x':0,'y':0,'w':.25,'h':.3};game=b.get('game') or {'x':.25,'y':0,'w':.75,'h':1}
 job=uuid.uuid4().hex;save(job,{'id':job,'status':'running','stage':'Starting','progress':0,'clips':[],'source':{'url':url}})
 def work():
  began=time.monotonic()
  try:
   from smart import find
   fast=False;title='';yt_words=None;video_lang=''
   if url:
    save(job,{'stage':'Reading video info','progress':.01})
    with _yt({'skip_download':True}) as y:info=y.extract_info(url,download=False)
    video_lang=str(info.get('language') or '')
    fast=float(info.get('duration') or 0)>FAST_OVER and mode=='fast';title=info.get('title') or ''
    try:
     from captions_yt import from_info
     yt_words=from_info(info);save(job,{'transcript_source':'YouTube captions' if yt_words else 'speech model'})
    except Exception:yt_words=None
   save(job,{'fast_path':fast,'title':title})
   nonlocal project_target
   if not project_target:
    project_target = projects.suggest_project_name(title, url)
   import learn, action
   from concurrent.futures import ThreadPoolExecutor as _TP
   W=learn.load_weights(DATA)
   def lowres_section(u,c):
    """A tiny 144p copy of just this candidate, only for looking at the action (motion, flashes, light strobes)."""
    from yt_dlp.utils import download_range_func
    name='lr_'+uuid.uuid4().hex
    with _yt({'format':'worst[ext=mp4]/bv*[height<=240][ext=mp4]/worst','outtmpl':str(DATA/(name+'.%(ext)s')),'merge_output_format':'mp4',
              'download_ranges':download_range_func(None,[(max(0,c['start']),c['end'])])}) as y:y.download([u])
    f=next(x for x in DATA.glob(name+'.*') if x.suffix not in ('.part','.ytdl'))
    return f,0.0
   def choose(pool_clips,locate):
    """Look at the action in the best candidates, re-rank with the learned weights, keep `count`."""
    K=min(len(pool_clips),count*2)
    top=pool_clips[:K];save(job,{'stage':'Checking action in the best moments','progress':.5})
    def one(c):
     tmp=None
     try:
      f,off=locate(c)
      tmp=f if str(f).startswith(str(DATA)) and Path(f).name.startswith('lr_') else None
      c['_act']=action.analyze(f,off,c['end']-c['start'])
     except Exception as e:c['_act']=None;c['reason']=c.get('reason','')+' (no action check)'
     finally:
      if tmp:Path(tmp).unlink(missing_ok=True)
    with _TP(max_workers=4) as ex:list(ex.map(one,top))
    for key in ('motion','flash','strobe','cuts'):
     vals=[c['_act'][key] for c in top if c.get('_act')]
     if not vals:continue
     lo,hi=min(vals),max(vals)
     for c in top:
      if c.get('_act'):
       v=c['_act'][key];c['features'][key]=round(.5*v+.5*((v-lo)/(hi-lo) if hi>lo else v),3)
    for c in top:
     c['rank']=learn.score(c['features'],W);c['score']=round(c['rank']*100)
     cues=[n for n,k,t in (('shouting','shout',.6),('loud jump','loud',.6),('exclamations','words',.5),('fast motion','motion',.7),('explosion/flash','flash',.5),('police-light flicker','strobe',.5)) if (c['features'].get(k) or 0)>=t]
     c['reason']=(('Cues: '+', '.join(cues)) if cues else 'Steady energy')+(f" · AI {c['llm']:g}/10" if c.get('llm') else '')
     c.pop('_act',None)
    top.sort(key=lambda c:-c['rank'])
    return top[:count]
   sections=None
   if fast:
    def hook(d):
     t=d.get('total_bytes') or d.get('total_bytes_estimate')
     if t and d.get('status')=='downloading':save(job,{'stage':f"Downloading audio {d['downloaded_bytes']/1048576:.0f}/{t/1048576:.0f} MB",'progress':.02+.1*d['downloaded_bytes']/t})
    with _yt({'format':'ba[ext=m4a]/ba/worst','outtmpl':str(DATA/(job+'.audio.%(ext)s')),'progress_hooks':[hook]}) as y:y.download([url])
    p=next(f for f in DATA.glob(job+'.audio.*') if f.suffix not in ('.part','.ytdl'));duration=_dur(p);sid=job
    save(job,{'meta':{'duration':duration},'stage':'Finding moments in audio','progress':.12})
    found,engine=find(p,duration,count,max_len,lambda f,m:save(job,{'stage':m,'progress':.12+.4*f}),language,DATA,min_len,False,yt_words,False,W,False)
    found=choose(found,lambda c:lowres_section(url,c))
    save(job,{'engine':engine+' (audio-first)','stage':'Fetching only the chosen sections','progress':.58,'candidates':len(found)})
    from concurrent.futures import ThreadPoolExecutor
    from yt_dlp.utils import download_range_func
    def section(i,c):
     name=uuid.uuid4().hex
     with _yt({'format':'bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/b','merge_output_format':'mp4','outtmpl':str(DATA/(name+'.%(ext)s')),
               'download_ranges':download_range_func(None,[(max(0,c['start']-PAD),c['end']+1)])}) as y:y.download([url])
     return name
    pool=ThreadPoolExecutor(max_workers=3);sections=[pool.submit(section,i,c) for i,c in enumerate(found)]
   else:
    if url:
     save(job,{'stage':'Downloading source','progress':.02});sid,p=app.neon['download'](url,job)
    else:sid,p=src0.stem,src0
    meta=probe(p);duration=meta['duration'];save(job,{'source_id':sid,'meta':meta,'stage':'Finding moments','progress':.1})
    found,engine=find(p,duration,count,max_len,lambda f,m:save(job,{'stage':m,'progress':.1+.5*f}),language,DATA,min_len,True,yt_words,mode=='deep',W,False)
    found=choose(found,lambda c:(p,c['start']))
    save(job,{'engine':engine,'stage':'Rendering clips','progress':.6,'candidates':len(found)})
   done=[]
   for i,c in enumerate(found):
    if sections:
     sid2=sections[i].result();real=section_start(p,DATA/(sid2+'.mp4'),max(0,c['start']-PAD));start=max(0,c['start']-real);end=min(_dur(DATA/(sid2+'.mp4')),start+c['end']-c['start']);words=c.get('words')
    else:sid2=sid;start=c['start'];end=c['end'];words=c.get('words')
    lang=language or ('hinglish' if (video_lang.startswith('hi') or c.get('language')=='hi') else None)
    body={'id':sid2,'start':start,'end':end,'layout':layout,'top':(top_h if isinstance(top_h,(int,float)) and .2<=top_h<=.5 else .32),'captions':True,'caption_style':style,'language':language,'hook':(' '.join(to_hinglish(w) for w in c.get('hook','').split()) if lang=='hinglish' else c.get('hook','')),
          'title':c.get('title',''),'post_caption':c.get('title',''),'batch_id':job,'source_url':url,'source_title':title,'cam':cam,'game':game,'features':c.get('features'),'weights_used':W,'avatar':b.get('avatar','auto'),'project_name':project_target}
    if acc=='fast' and c.get('words'):
     body['words']=c['words']
    elif acc=='fast':
     body['words']=transcribe(DATA/(sid2+'.mp4'),start,end,DATA,lambda m:None,lang,'base')['words']
    else:
     save(job,{'stage':f'Accurate captions {i+1}/{len(found)}'})
     body['words']=transcribe(DATA/(sid2+'.mp4'),start,end,DATA,lambda m:None,lang,(large_v3() if acc=='best' else None))['words']
    ej=export(body)['job']
    while state.get(ej,{}).get('status')=='running':time.sleep(.7)
    r=state[ej]
    done.append({'viral':min(99,c['score']),'axes':axes(c.get('features') or {}),'file':ej,'start':c['start'],'end':c['end'],'title':c.get('title') or 'Clip %d'%(i+1),'hook':c.get('hook',''),'score':c['score'],'reason':c.get('reason',''),
                 'error':r.get('error'),'srt':r.get('srt')})
    save(job,{'clips':list(done),'stage':f'Rendered {i+1}/{len(found)}','progress':.6+.4*(i+1)/len(found)})
   save(job,{'status':'done','stage':'Clips ready','progress':1,'elapsed_seconds':round(time.monotonic()-began,1)})
   try:
    p_obj = projects.get_project(project_target)
    target_dir = Path(p_obj['path']) if p_obj else (DATA / 'clips')
    subprocess.Popen(['explorer.exe', str(target_dir)])
   except Exception: pass
  except Exception as e:save(job,{'status':'error','error':str(e)[-600:]})
 threading.Thread(target=work,daemon=True).start();return {'job':job}
LIVE={}

def live_render(sess,start,dur,why,chat_feature):
 """Cut the backdated window out of the growing recording, caption it, write a hook, export with the user's layout."""
 import learn,excite
 from translit import to_hinglish
 o=sess.opts;name=uuid.uuid4().hex;out=DATA/(name+'.mp4')
 if not sess.rec.exists() or sess.rec.stat().st_size<10000:
  raise RuntimeError('Stream recording is not ready yet or disconnected.')
 total_dur=_dur(sess.rec)
 if total_dur<3:
  raise RuntimeError(f'Recording too short ({total_dur:.1f}s). Please wait a few moments before clipping.')
 dur=min(dur,total_dur)
 if start+dur>total_dur:
  start=max(0.0,total_dur-dur)
 for enc in (['-c:v','h264_nvenc','-preset','p4','-cq','21'],['-c:v','libx264','-preset','veryfast','-crf','21']):
  r=subprocess.run(['ffmpeg','-y','-v','error','-fflags','+genpts+discardcorrupt','-ss',f'{start:.2f}','-i',str(sess.rec),'-t',f'{dur:.2f}',*enc,'-c:a','aac','-b:a','160k',str(out)],capture_output=True,text=True)
  if r.returncode==0 and out.exists() and out.stat().st_size>10000:break
 else:raise RuntimeError('Could not cut the clip from the recording: '+r.stderr[-150:])
 real=_dur(out)
 lang=o.get('language') or None
 res=transcribe(out,0,real,DATA,lambda m:None,('hinglish' if lang=='hinglish' else lang),'base')
 words=res['words']
 if res.get('language')=='hi' and lang in (None,'hinglish'):
  words=[dict(w,text=to_hinglish(w['text'])) for w in words]
 text=' '.join(w['text'] for w in words)
 title,hook,llm='Live clip','',None
 try:
  import smart
  m=smart._model()
  if m and len(text.split())>=4:
   sc,t,h=smart._ask(m,text);title,hook,llm=t or title,h,sc/10
 except Exception:pass
 feats={'chat':chat_feature,'words':excite.window_score(words,real),'llm':llm}
 W=learn.load_weights(DATA);viral=min(99,round(100*learn.score(feats,W)))
 body={'id':name,'start':0,'end':real,'layout':o.get('layout','blur'),'captions':True,'caption_style':o.get('caption_style','gta'),'language':None,'hook':hook,
       'title':title,'post_caption':title,'cam':o['cam'],'game':o['game'],'top':o.get('top',.32),'words':words,'features':feats,'weights_used':W}
 ej=export(body)['job']
 while state.get(ej,{}).get('status')=='running':time.sleep(.7)
 r=state[ej]
 if r.get('error'):raise RuntimeError(r['error'])
 return {'file':ej,'title':title,'hook':hook,'why':why,'viral':viral,'axes':axes(feats),'at':int(sess.now()),'reason':why,'start':round(start),'end':round(start+real)}

@app.post('/live/start')
def live_start(b:dict):
 import live_session
 try:target=live_session.parse_target(str(b.get('url','')))
 except ValueError as e:raise HTTPException(400,str(e))
 before=max(10,min(60,float(b.get('before',24))));after=max(5,min(40,float(b.get('after',14))))
 for s_ in LIVE.values():
  if s_.state['status'] in ('starting','recording'):raise HTTPException(400,'A live session is already running. Stop it first.')
 sess=live_session.LiveSession(target,DATA,live_render,before,after)
 sess.opts={'layout':b.get('layout','blur'),'caption_style':b.get('caption_style','gta'),'language':b.get('language') or None,
            'cam':b.get('cam') or {'x':0,'y':0,'w':.25,'h':.3},'game':b.get('game') or {'x':.25,'y':0,'w':.75,'h':1},'top':b.get('top') if isinstance(b.get('top'),(int,float)) else .32}
 LIVE[sess.id]=sess;sess.start();return {'live':sess.id}

@app.get('/live-active')
def live_active():
 """The running live session, if any, so the page can re-attach to it after a reload."""
 for s_ in LIVE.values():
  if s_.state['status'] in ('starting','recording'):return {'live':s_.id}
 return {'live':None}

@app.get('/live/{lid}')
def live_state(lid:str):
 if lid not in LIVE:raise HTTPException(404,'Live session not found (the app was restarted).')
 return LIVE[lid].state

@app.post('/live/{lid}/clip-now')
def live_clip_now(lid:str):
 if lid not in LIVE:raise HTTPException(404,'Live session not found.')
 try:LIVE[lid].clip_now(30)
 except RuntimeError as e:raise HTTPException(400,str(e))
 return {'ok':True}

@app.post('/live/{lid}/stop')
def live_stop(lid:str):
 if lid not in LIVE:raise HTTPException(404,'Live session not found.')
 LIVE[lid].stop();return {'ok':True}

@app.get('/donate')
def donate():
 """Optional donate links (donate.json or NEONCLIPPING_DONATE_RAZORPAY / NEONCLIPPING_DONATE_PAYPAL). Only https links are served; nothing is unlocked by donating."""
 cfg={}
 try:cfg=json.loads((ROOT/'donate.json').read_text(encoding='utf-8'))
 except (OSError,ValueError):pass
 out={}
 for k in ('razorpay','paypal'):
  v=str(os.environ.get('NEONCLIPPING_DONATE_'+k.upper()) or cfg.get(k) or '').strip()
  if v.startswith('https://') and len(v)<300 and ' ' not in v:out[k]=v
 return out

@app.post('/feedback')
def feedback(b:dict):
 """A star rating (1-5) for a finished clip. Stored locally; the scoring weights are refitted from the ratings (learn.py)."""
 import learn
 file=str(b.get('file',''))
 try:rating=int(b.get('rating',0))
 except (TypeError,ValueError):rating=0
 if not file.isalnum() or not 1<=rating<=5:raise HTTPException(400,'Choose 1 to 5 stars for a finished clip.')
 f=DATA/(file+'.json')
 if not f.exists():raise HTTPException(404,'Clip not found.')
 m=json.loads(f.read_text(encoding='utf-8')).get('settings',{})
 if not m.get('features'):raise HTTPException(400,'This clip has no scoring data (made before ratings existed).')
 return learn.record(DATA,file,rating,m['features'],{'layout':m.get('layout'),'style':m.get('caption_style')})

@app.get('/feedback/summary')
def feedback_summary():
 import learn
 return learn.refit(DATA)

@app.get('/make/{job}')
def make_status(job:str):
 if job not in state:raise HTTPException(404,'Job unavailable after restart. Please retry.')
 return state[job]
@app.get('/status/{id}')
def status(id:str):return state.get(id,{'status':'error','error':'Server restarted. Paste the link again to retry.'})
from reedit import attach as attach_reedit
attach_reedit(app,DATA,state,probe,export,app.neon['save'])


@app.get('/open_folder/{id}')
def open_folder(id:str):
 p = DATA / 'clips' / id
 if not p.exists(): p = DATA / 'clips'
 if not p.exists(): p = DATA
 try: subprocess.Popen(['explorer.exe', str(p)])
 except Exception: pass
 return {'ok':True, 'path':str(p)}

@app.get('/social/{id}')
def get_social(id:str):
 res = {}
 for p_dir in projects.PROJECTS_DIR.iterdir():
  if p_dir.is_dir():
   meta_dir = p_dir / 'metadata'
   if (meta_dir / f"{id}_title.txt").exists():
    for fn in ('title', 'subtitle', 'instagram_caption', 'youtube_caption', 'youtube_title', 'youtube_description', 'hashtags', 'summary'):
     f = meta_dir / f"{id}_{fn}.txt"
     if f.exists(): res[fn] = f.read_text(encoding='utf-8')
    return res
   pj = p_dir / 'project.json'
   if pj.exists():
    try:
     pj_data = json.loads(pj.read_text(encoding='utf-8'))
     for c in pj_data.get('clips', []):
      if c.get('id') == id or c.get('clip_name') == id:
       return {
        'title': c.get('title', ''),
        'subtitle': c.get('subtitle', ''),
        'instagram_caption': c.get('instagram_caption', ''),
        'youtube_caption': c.get('youtube_caption', ''),
        'hashtags': c.get('hashtags', ''),
        'summary': c.get('summary', '')
       }
    except Exception: pass
 p = DATA / 'clips' / id
 if p.exists():
  for fn in ('title.txt', 'instagram_caption.txt', 'youtube_caption.txt', 'hashtags.txt', 'summary.txt'):
   f = p / fn
   if f.exists(): res[fn.replace('.txt','')] = f.read_text(encoding='utf-8')
  return res
 raise HTTPException(404, 'Clip metadata not found')


# --- AP CLIP STUDIO SMART PROJECT FOLDERS API ---
@app.get('/api/projects')
def api_projects_list():
 return projects.list_projects()

@app.post('/api/projects')
def api_projects_create(b:dict):
 name = b.get('name', '').strip()
 source_url = b.get('source_url', '').strip()
 source_title = b.get('source_title', '').strip()
 return projects.create_project(name, source_url, source_title)

@app.get('/api/projects/suggest')
def api_projects_suggest(title:str='', url:str=''):
 suggested = projects.suggest_project_name(title, url)
 return {'suggested': suggested, 'path': f"data/projects/{suggested}"}

@app.get('/api/projects/{id}')
def api_projects_get(id:str):
 p = projects.get_project(id)
 if not p: raise HTTPException(404, 'Project not found')
 return p

@app.post('/api/projects/{id}/rename')
def api_projects_rename(id:str, b:dict):
 new_name = b.get('name', '').strip()
 if not new_name: raise HTTPException(400, 'Project name cannot be empty')
 try: return projects.rename_project(id, new_name)
 except Exception as e: raise HTTPException(400, str(e))

@app.delete('/api/projects/{id}')
def api_projects_delete(id:str):
 try:
  ok = projects.delete_project(id)
  return {'ok': ok}
 except Exception as e: raise HTTPException(400, str(e))

@app.delete('/api/projects/{id}/clips/{clip_id}')
def api_projects_delete_clip(id:str, clip_id:str):
 try:
  ok = projects.delete_clip_from_project(id, clip_id)
  return {'ok': ok}
 except Exception as e: raise HTTPException(400, str(e))

@app.post('/api/projects/move_clip')
def api_projects_move_clip(b:dict):
 from_p = b.get('from_project')
 to_p = b.get('to_project')
 clip_id = b.get('clip_id')
 if not from_p or not to_p or not clip_id: raise HTTPException(400, 'Missing move parameters')
 try: return projects.move_clip_between_projects(from_p, to_p, clip_id)
 except Exception as e: raise HTTPException(400, str(e))

@app.get('/api/projects/{id}/open')
def api_projects_open(id:str):
 proj = projects.get_project(id)
 if not proj: raise HTTPException(404, 'Project not found')
 p = Path(proj['path'])
 try:
  subprocess.Popen(['explorer.exe', str(p)])
  return {'ok': True, 'path': str(p)}
 except Exception as e: return {'ok': False, 'error': str(e)}

@app.post('/api/clips/{clip_id}/upload_status')
def api_clip_upload_status(clip_id: str, b: dict):
 project_id = b.get('project_id', '')
 status = b.get('status', 'new')
 try: return projects.update_clip_upload_status(project_id, clip_id, status)
 except Exception as e: raise HTTPException(400, str(e))

@app.post('/api/clips/{clip_id}/regenerate_metadata')
def api_clip_regenerate_metadata(clip_id: str, b: dict):
 project_id = b.get('project_id', '')
 try: return projects.regenerate_clip_metadata(project_id, clip_id)
 except Exception as e: raise HTTPException(400, str(e))

@app.post('/api/clips/{clip_id}/upload_both')
def api_clip_upload_both(clip_id: str, b: dict):
 project_id = b.get('project_id', '')
 privacy_status = b.get('privacy_status', 'private')
 publish_at = b.get('publish_at')
 dry_run = b.get('dry_run', False)
 force = b.get('force', False)
 title = b.get('title')
 description = b.get('description')
 hashtags = b.get('hashtags')
 try:
  return projects.upload_clip_to_both(
   project_id_or_folder=project_id,
   clip_id=clip_id,
   privacy_status=privacy_status,
   publish_at=publish_at,
   dry_run=dry_run,
   force=force,
   title=title,
   description=description,
   hashtags=hashtags
  )
 except Exception as e:
  raise HTTPException(400, str(e))

@app.post('/api/clips/{clip_id}/metadata')
def api_clip_save_metadata(clip_id: str, b: dict):
 project_id = b.get('project_id', '')
 updates = b.get('updates', {})
 try:
  return projects.save_clip_metadata(project_id, clip_id, updates)
 except Exception as e:
  raise HTTPException(400, str(e))

@app.post('/api/clips/{clip_id}/rename')
def api_clip_rename(clip_id: str, b: dict):
 project_id = b.get('project_id', '')
 new_name = b.get('new_name', '')
 new_title = b.get('new_title')
 try:
  return projects.rename_clip(project_id, clip_id, new_name, new_title)
 except Exception as e:
  raise HTTPException(400, str(e))

@app.get('/api/clips/{clip_id}/open')
def api_clip_open(clip_id: str, project_id: str = ''):
 try:
  ok = projects.open_clip_folder(project_id, clip_id)
  return {'ok': ok}
 except Exception as e:
  raise HTTPException(400, str(e))

@app.get('/api/avatar/config')
def api_avatar_get_config():
 import avatar_overlay
 return avatar_overlay.get_avatar_config()

@app.post('/api/avatar/config')
def api_avatar_save_config(b: dict):
 import avatar_overlay
 zoom = b.get('zoom', 1.0)
 pan_x = b.get('pan_x', 0)
 pan_y = b.get('pan_y', 0)
 return avatar_overlay.save_avatar_config(zoom, pan_x, pan_y)

@app.get('/api/avatar/preview')
def api_avatar_preview(zoom: float = 1.0, pan_x: int = 0, pan_y: int = 0, expr: str = 'happy'):
 import avatar_overlay, io
 from starlette.responses import StreamingResponse
 img = avatar_overlay.render_avatar_badge(expression=expr, zoom=zoom, pan_x=pan_x, pan_y=pan_y, out_size=240)
 buf = io.BytesIO()
 img.save(buf, format='PNG')
 buf.seek(0)
 return StreamingResponse(buf, media_type='image/png')



# --- INSTAGRAM OAUTH & META UNIFIED LOGIN ---
import instagram_auth
try:
 instagram_auth.start_auth_gateway_server(8772)
except Exception as e:
 print("Auth gateway start note:", e)

@app.get('/api/auth/instagram/status')
def api_ig_status():
 return instagram_auth.get_auth_status()

@app.post('/api/auth/instagram/config')
def api_ig_save_config(b: dict):
 app_id = b.get('app_id', '').strip()
 app_secret = b.get('app_secret', '').strip()
 config_id = b.get('config_id', '').strip()
 instagram_auth.save_meta_config(app_id, app_secret, config_id)
 return instagram_auth.get_auth_status()

@app.get('/api/auth/instagram/login_url')
def api_ig_login_url():
 try:
  return instagram_auth.get_login_url()
 except Exception as e:
  raise HTTPException(400, str(e))

@app.post('/api/auth/instagram/disconnect')
def api_ig_disconnect():
 return instagram_auth.disconnect_instagram()

@app.post('/api/auth/instagram/tunnel')
def api_ig_tunnel(b: dict):
 t_url = b.get('tunnel_url', '').strip()
 if t_url:
  instagram_auth.save_tunnel_url(t_url)
 return instagram_auth.get_auth_status()

@app.post('/api/auth/instagram/exchange')
def api_ig_manual_exchange(b: dict):
 url_or_code = b.get('url_or_code', '') or b.get('code', '') or b.get('url', '')
 app_secret = b.get('app_secret')
 try:
  instagram_auth.complete_exchange_from_url_or_code(url_or_code=url_or_code, app_secret=app_secret)
  return instagram_auth.get_auth_status()
 except Exception as e:
  raise HTTPException(400, str(e))

# =============================================================
# YouTube OAuth & Publishing Endpoints
# =============================================================
import youtube_integration

@app.get('/api/auth/youtube/status')
def api_youtube_status():
 return youtube_integration.get_youtube_auth_status()

@app.get('/api/auth/youtube/login_url')
def api_youtube_login_url():
 try:
  return youtube_integration.generate_login_url()
 except Exception as e:
  raise HTTPException(400, str(e))

@app.get('/api/auth/youtube/login_redirect')
def api_youtube_login_redirect():
 try:
  info = youtube_integration.generate_login_url()
  return RedirectResponse(url=info['auth_url'], status_code=302)
 except Exception as e:
  return HTMLResponse(f"<h3>Could not start YouTube login: {str(e)}</h3>", status_code=400)

@app.post('/api/auth/youtube/exchange')
def api_youtube_exchange(b: dict):
 code = b.get('code', '').strip()
 state = b.get('state', '').strip()
 if not code:
  raise HTTPException(400, "Authorization code is required.")
 try:
  return youtube_integration.validate_and_exchange_code(code, state)
 except Exception as e:
  raise HTTPException(400, str(e))

@app.get('/api/auth/youtube/callback')
def api_youtube_callback(code: str = None, state: str = None, error: str = None):
 if error:
  return HTMLResponse(f"<h3>Google OAuth Error: {error}</h3>", status_code=400)
 if not code:
  return HTMLResponse("<h3>Missing authorization code</h3>", status_code=400)
 try:
  redirect_uri = "http://127.0.0.1:8770/api/auth/youtube/callback"
  youtube_integration.validate_and_exchange_code(code=code, state=state, redirect_uri=redirect_uri)
  ch = youtube_integration.get_cached_channel_profile() or {}
  title = ch.get('title', 'Your YouTube Channel')
  return HTMLResponse(f"""
  <html><body style="font-family:sans-serif;background:#0d0914;color:#f0eaf8;padding:40px;text-align:center;">
    <h2 style="color:#00f0ff;">⚡ AP CLIP STUDIO — YouTube Connected!</h2>
    <p style="font-size:18px;">Connected Channel: <b>{title}</b></p>
    <p style="color:#9d8baa;">Tokens securely stored locally. You can close this window now.</p>
    <script>setTimeout(() => window.close(), 3000);</script>
  </body></html>
  """)
 except Exception as e:
  return HTMLResponse(f"<h3>Connection failed: {str(e)}</h3>", status_code=500)

@app.get('/api/auth/youtube/channel')
def api_youtube_channel():
 try:
  return youtube_integration.fetch_and_cache_channel_profile()
 except Exception as e:
  raise HTTPException(400, str(e))

@app.post('/api/auth/youtube/disconnect')
def api_youtube_disconnect():
 return youtube_integration.disconnect_youtube()

@app.post('/api/youtube/upload')
def api_youtube_upload(b: dict):
 project_id = b.get('project_id', '')
 clip_id = b.get('clip_id', '')
 privacy_status = b.get('privacy_status', 'private')
 publish_at = b.get('publish_at')
 dry_run = b.get('dry_run', False)
 force = b.get('force', False)
 title = b.get('title')
 description = b.get('description')
 hashtags = b.get('hashtags')
 try:
  return projects.upload_clip_to_youtube(
   project_id_or_folder=project_id,
   clip_id=clip_id,
   privacy_status=privacy_status,
   publish_at=publish_at,
   dry_run=dry_run,
   force=force,
   title=title,
   description=description,
   hashtags=hashtags
  )
 except Exception as e:
  raise HTTPException(400, str(e))

@app.post('/api/youtube/bulk_schedule')
def api_youtube_bulk_schedule(b: dict):
 project_id = b.get('project_id', '')
 clip_ids = b.get('clip_ids')
 start_time_iso = b.get('start_time_iso')
 interval_hours = float(b.get('interval_hours', 1.0))
 dry_run = b.get('dry_run', True)
 force = b.get('force', False)
 try:
  return projects.schedule_bulk_youtube_uploads(
   project_id_or_folder=project_id,
   clip_ids=clip_ids,
   start_time_iso=start_time_iso,
   interval_hours=interval_hours,
   dry_run=dry_run,
   force=force
  )
 except Exception as e:
  raise HTTPException(400, str(e))

@app.get('/api/youtube/videos/status')
def api_youtube_videos_status(ids: str = '', force: bool = False):
 """Query verified privacyStatus from YouTube API for a comma-separated list of video IDs."""
 vids = [i.strip() for i in ids.split(',') if i.strip()]
 if not vids:
  return {'videos': {}}
 try:
  statuses = youtube_integration.verify_videos_status(vids, force=force)
  return {'videos': statuses}
 except Exception as e:
  raise HTTPException(400, str(e))

if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=int(os.environ.get('NEONCLIPPING_PORT','8770')))
