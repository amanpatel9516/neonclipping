const $=id=>document.getElementById(id),v=$('video'),c=$('source'),ctx=c.getContext('2d'),pc=$('preview').getContext('2d');
let id=null,still=null,sourceW=0,sourceH=0,sourceDuration=0,mode='cam',layout='stack',style='gta',drag=null,highlights=[],words=null,wordRange='',pendingImport=null,importToken=0,selectedTime=0;
let rectEdited=false,layoutClicked=false,layoutSpecs={},editingClip=null;
let rect={cam:{x:0,y:0,w:.25,h:.3},game:{x:.25,y:0,w:.75,h:1}};
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const status=t=>$('status').textContent=t;
async function request(path,body){const response=await fetch(path,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});const data=await response.json();if(!response.ok)throw Error(data.detail||'Request failed');return data;}
function signature(){return [id,Number($('start').value),Number($('end').value),$('language').value].join(':');}
function clearWords(){words=null;wordRange='';$('words').replaceChildren();}
function setRange(start,end){$('start').value=start;$('end').value=end;clearWords();}
function setSource(j,seek=0){editingClip=null;$('saved-edit').hidden=true;id=j.id;sourceW=j.w;sourceH=j.h;sourceDuration=j.duration;still=null;v.onloadeddata=()=>{if(seek>0&&seek<v.duration)v.currentTime=seek;};v.src='/media/'+id;c.width=j.w;c.height=j.h;$('empty-source').hidden=true;$('source-mode').textContent='SOURCE READY';}
async function requireSource(){if(pendingImport&&!id){status('Source is downloading. Your layout is saved; this step will continue when ready.');await pendingImport;}if(!id)throw Error('Add a video link or upload a file first.');}
function showFrame(frame,meta,button){const image=new Image();image.onload=()=>{still=image;sourceW=image.naturalWidth;sourceH=image.naturalHeight;c.width=sourceW;c.height=sourceH;sourceDuration=meta.duration;selectedTime=frame.time;$('empty-source').hidden=true;$('source-mode').textContent=frame.kind.includes('storyboard')?'EARLY FRAME · LOW RES':'PREVIEW FRAME';v.pause();document.querySelectorAll('.frame-btn').forEach(b=>b.classList.remove('active'));button.classList.add('active');};image.src=frame.url;}
function addFrames(frames,meta){const current=$('frames').children.length;frames.slice(current).forEach((frame,index)=>{const button=document.createElement('button');button.className='frame-btn';const image=document.createElement('img');image.src=frame.url;image.alt='Source frame at '+frame.time+' seconds';const label=document.createElement('small');label.textContent=frame.time+'s';button.append(image,label);button.onclick=()=>showFrame(frame,meta,button);$('frames').append(button);if(current===0&&index===0&&!id){showFrame(frame,meta,button);if(Number($('end').value)>meta.duration)$('end').value=meta.duration;}});}
$('link').onclick=async()=>{
 const url=$('url').value.trim();if(!url){status('Paste a video link first.');return;}
 const token=++importToken;id=null;still=null;clearWords();$('frames').replaceChildren();$('link').disabled=true;$('progress-wrap').hidden=false;$('progress').style.width='2%';$('link-status').textContent='Getting early source frames…';
 const operation=(async()=>{const {job}=await request('/link',{url});let completed=false;
  for(;;){const s=await request('/status/'+job);if(token!==importToken)return;if(s.preview_frames)addFrames(s.preview_frames,s.preview_meta);
   if((s.title || s.meta?.title) && $('project-auto')?.checked) suggestProjectFolder(s.title || s.meta?.title, url);
   $('link-status').textContent=s.status==='done'?'Source ready. Your selected areas are preserved.':(s.message||s.stage||'Importing source');$('progress').style.width=(s.status==='done'?100:Math.min(95,(s.progress||.05)*300))+'%';
   if(s.status==='error')throw Error(s.error);
   if(s.status==='done'&&!completed){completed=true;setSource(s,selectedTime);if(!Number($('end').value)||Number($('end').value)>s.duration)$('end').value=Math.min(30,s.duration);$('link-status').textContent='Source ready. Your selected areas are preserved.';status('Source ready. Find highlights or export your selected range.');}
   if(completed&&(s.preview_status!=='loading'||s.preview_frames?.length>=4))break;
   await sleep(700);
  }
 })();pendingImport=operation;
 try{await operation;}catch(e){$('link-status').textContent=e.message;status(e.message);}finally{if(token===importToken){pendingImport=null;$('link').disabled=false;}}
 if(token===importToken&&id&&$('auto-analyze').checked&&!$('analyze').disabled)await $('analyze').onclick();
};
$('file').onchange=async()=>{try{if(!$('file').files[0])return;++importToken;pendingImport=null;id=null;still=null;$('link').disabled=false;$('frames').replaceChildren();status('Uploading source…');const form=new FormData();form.append('file',$('file').files[0]);const response=await fetch('/upload',{method:'POST',body:form});const j=await response.json();if(!response.ok)throw Error(j.detail);$('url').value='';setSource(j);setRange(0,Math.min(30,j.duration));
   if($('project-auto')?.checked && $('file')?.files[0]) suggestProjectFolder($('file').files[0].name.replace(/\.[^/.]+$/, ''), '');$('link-status').textContent='File ready';status('Draw the facecam and gameplay areas.');}catch(e){status(e.message);}};
function showHighlights(jobs){highlights=jobs.flatMap(job=>(job.clips||[]).map(clip=>({...clip,job:job.job||job.id,video:job.title})));const select=$('recent');select.replaceChildren();if(!highlights.length){const option=document.createElement('option');option.textContent='No highlights yet — add a video and Find highlights';select.append(option);}highlights.forEach((h,index)=>{const option=document.createElement('option');option.value=index;option.textContent=h.start.toFixed(1)+'–'+h.end.toFixed(1)+'s · '+h.title+(h.score!==undefined?' · activity '+h.score:'');select.append(option);});}
async function openHighlight(){const h=highlights[Number($('recent').value)];if(!h)return;const j=await request('/highlight-source',{job:h.job});setSource(j,h.start);setRange(h.start,h.end);status('Moment loaded. Review the source and selected areas.');}
$('import').onclick=()=>openHighlight().catch(e=>status(e.message));
$('analyze').onclick=async()=>{const button=$('analyze');button.disabled=true;try{if(!id&&!pendingImport&&$('url').value.trim()){await $('link').onclick();}await requireSource();status('Finding activity highlights locally…');const {job}=await request('/analyze',{id,count:Number($('count').value),length:Number($('length').value),min_len:Number($('minlen').value)});for(;;){const s=await request('/analysis/'+job);status((s.stage||s.status)+' · '+Math.round((s.progress||0)*100)+'%');if(s.status==='error')throw Error(s.error);if(s.status==='done'){showHighlights([s]);await openHighlight();status('Highlights ready. Choose a moment, review it and export.');break;}await sleep(900);}}catch(e){status(e.message);}finally{button.disabled=false;}};
['cam','game'].forEach(k=>$(k).onclick=()=>{mode=k;['cam','game'].forEach(x=>$(x).classList.toggle('active',x===k));});
function point(e){const b=c.getBoundingClientRect();return{x:Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),y:Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))};}
c.onpointerdown=e=>{if(!still&&v.readyState<2)return;drag=point(e);c.setPointerCapture(e.pointerId);};c.onpointermove=e=>{if(!drag)return;rectEdited=true;const p=point(e);rect[mode]={x:Math.min(p.x,drag.x),y:Math.min(p.y,drag.y),w:Math.max(.01,Math.abs(p.x-drag.x)),h:Math.max(.01,Math.abs(p.y-drag.y))};};c.onpointerup=()=>drag=null;c.onpointercancel=()=>drag=null;
$('save').onclick=()=>{localStorage.setItem('ajay-crop',JSON.stringify({rect,top:$('top').value,layout}));status('Layout saved in this browser.');};$('load').onclick=()=>{try{const j=JSON.parse(localStorage.getItem('ajay-crop')||'null');if(j){rect=j.rect;rectEdited=true;$('top').value=j.top;setLayout(j.layout||'stack');status('Saved layout loaded.');}else status('No saved layout yet.');}catch(e){status('Saved layout could not be read.');}};
function setLayout(value){layout=value;if($('edit-top'))$('edit-top').value=$('top').value;document.querySelectorAll('[data-layout]').forEach(b=>b.classList.toggle('active',b.dataset.layout===layout));$('height-control').hidden=['blur','fill','game'].includes(layout);}
document.querySelectorAll('[data-layout]').forEach(b=>b.onclick=()=>{layoutClicked=true;setLayout(b.dataset.layout);});document.querySelectorAll('[data-style]').forEach(b=>b.onclick=()=>{style=b.dataset.style;document.querySelectorAll('[data-style]').forEach(x=>x.classList.toggle('active',x===b));});
v.onplay=()=>still=null;v.ontimeupdate=()=>{const end=Number($('end').value);if(end>Number($('start').value)&&v.currentTime>end&&end<v.duration)v.pause();};
['start','end','language'].forEach(key=>$(key).addEventListener('change',()=>{clearWords();if(key==='start'&&id)v.currentTime=Math.max(0,Math.min(v.duration||Infinity,Number($('start').value)));}));
function cover(source,r,x,y,w,h){const sw=r.w*sourceW,sh=r.h*sourceH,ratio=Math.max(w/sw,h/sh),cw=w/ratio,ch=h/ratio;pc.drawImage(source,r.x*sourceW+(sw-cw)/2,r.y*sourceH+(sh-ch)/2,cw,ch,x,y,w,h);}
function captionPreview(){if(!$('captions').checked)return;let line='YOUR NEXT BIG MOMENT';if(words&&wordRange===signature()&&words.length){const time=Math.max(0,v.currentTime-Number($('start').value));let index=words.findIndex(w=>time>=w.start&&time<=w.end);if(index<0)index=0;line=words.slice(Math.floor(index/3)*3,Math.floor(index/3)*3+3).map(w=>w.text).join(' ');}pc.save();pc.textAlign='center';pc.textBaseline='middle';pc.font=(style==='clean'?'500 28px':'900 36px')+' Arial';const max=480;while(pc.measureText(line).width>max){const size=parseFloat(pc.font.match(/(\d+)px/)[1]);pc.font='900 '+Math.max(12,size-1)+'px Arial';if(size<=12)break;}const y=(Number($('caption-y').value)===1450?(layoutSpecs[layout]?.caption_y||1450):Number($('caption-y').value))/2;pc.lineWidth=5;pc.strokeStyle='#160b22';pc.shadowBlur=style==='gta'?10:0;pc.shadowColor='#ff4ba5';pc.strokeText(line,270,y);pc.fillStyle=style==='gta'?'#58e8f7':style==='bold'?'#d4fb58':'white';pc.fillText(line,270,y);pc.restore();}
function paint(){const source=still||(v.readyState>=2?v:null);if(source){if(!still){sourceW=v.videoWidth;sourceH=v.videoHeight;}if(sourceW&&sourceH){ctx.drawImage(source,0,0,c.width,c.height);['cam','game'].forEach(k=>{const r=rect[k];ctx.strokeStyle=k==='cam'?'#ff4ba5':'#58e8f7';ctx.lineWidth=Math.max(2,c.width/350);ctx.strokeRect(r.x*c.width,r.y*c.height,r.w*c.width,r.h*c.height);});pc.clearRect(0,0,540,960);drawNativeLayout(source);captionPreview();}}$('height-value').textContent=$('top').value+'%';requestAnimationFrame(paint);}paint();
function collectWords(){if(words&&wordRange===signature())return words;return null;}
function renderWords(){const editor=$('words');editor.replaceChildren();for(const word of words||[]){const input=document.createElement('input');input.value=word.text;input.title=word.start.toFixed(2)+'–'+word.end.toFixed(2)+'s';input.oninput=()=>word.text=input.value;editor.append(input);}}
async function generateSubtitles(){await requireSource();status('Starting local subtitles…');const range=signature();const {job}=await request('/transcribe',{id,start:Number($('start').value),end:Number($('end').value),language:$('language').value});for(;;){const s=await request('/status/'+job);status(s.message||s.status);if(s.status==='error')throw Error(s.error);if(s.status==='done'){if(signature()!==range)throw Error('Selected range changed. Generate subtitles for the current range.');words=s.words;wordRange=range;renderWords();const text=words.map(w=>w.text).join(' ');if(!$('clip-title').value)$('clip-title').value=text.split(/\s+/).slice(0,9).join(' ');if(!$('post-caption').value)$('post-caption').value=text.slice(0,220)+(text.length>220?'…':'')+'\n\n#Gaming #Clips';status(words.length?'Subtitles ready. Edit any word before exporting.':'No speech detected in this range.');return;}await sleep(1100);}}
$('transcribe').onclick=async()=>{$('transcribe').disabled=true;try{await generateSubtitles();}catch(e){status(e.message);}finally{$('transcribe').disabled=false;}};
// --- SMART PROJECT FOLDERS LOGIC ---
let currentViewProject = null;
let cachedProjects = [];
let pendingMoveClip = null;

function sanitizeNameInput(name){
  return (name||'').replace(/[<>:"/\\|?*]/g, '_').replace(/[\s_]+/g, '_').replace(/^[._]+|[._]+$/g, '');
}

function updateProjectPathDisplay(name){
  const clean = sanitizeNameInput(name);
  if($('project-path')) $('project-path').textContent = clean ? ('data/projects/' + clean) : 'data/projects/...';
}

async function suggestProjectFolder(title='', url=''){
  if(!$('project-auto')?.checked) return;
  try{
    const res = await request('/api/projects/suggest?title=' + encodeURIComponent(title) + '&url=' + encodeURIComponent(url));
    if(res && res.suggested && $('project-auto')?.checked){
      $('project-name').value = res.suggested;
      updateProjectPathDisplay(res.suggested);
    }
  }catch(e){}
}

if($('project-name')){
  $('project-name').oninput = () => updateProjectPathDisplay($('project-name').value);
}

if($('project-auto')){
  $('project-auto').onchange = () => {
    if($('project-auto').checked){
      suggestProjectFolder('', $('url')?.value || '');
    }
  };
}

if($('project-select')){
  $('project-select').onchange = () => {
    const val = $('project-select').value;
    if(val === '_new'){
      if($('project-auto')) $('project-auto').checked = true;
      suggestProjectFolder('', $('url')?.value || '');
    } else {
      const p = cachedProjects.find(x => x.id === val || x.folder === val);
      if(p){
        if($('project-auto')) $('project-auto').checked = false;
        $('project-name').value = p.folder;
        updateProjectPathDisplay(p.folder);
      }
    }
  };
}

// Auto suggest project folder when url is pasted or changed
let urlSuggestTimer = null;
if($('url')){
  $('url').addEventListener('input', () => {
    clearTimeout(urlSuggestTimer);
    urlSuggestTimer = setTimeout(() => {
      if($('project-auto')?.checked && $('url').value.trim()){
        suggestProjectFolder('', $('url').value.trim());
      }
    }, 600);
  });
}
if($('project-name') && !$('project-name').value){
  suggestProjectFolder('', '');
}

function exportSettings(source,start,end){
  const pName = ($('project-name')?.value || '').trim();
  const b = {
    id: source,
    ...rect,
    layout,
    top: Number($('top').value)/100,
    start,
    end,
    captions: $('captions').checked,
    caption_style: style,
    caption_y: Number($('caption-y').value),
    language: $('language').value,
    hook: $('hook').value,
    title: $('clip-title').value,
    post_caption: $('post-caption').value,
    project_name: pName,
    project_folder: pName
  };
  if(source===id && start===Number($('start').value) && end===Number($('end').value)){
    const edited = collectWords();
    if(edited!==null) b.words = edited;
  }
  return b;
}

async function runExport(body,prefix=''){
  const {job} = await request('/export', body);
  for(;;){
    const s = await request('/status/'+job);
    status(prefix + (s.message || 'Rendering…'));
    if(s.status === 'error') throw Error(s.error);
    if(s.status === 'done') return s;
    await sleep(1000);
  }
}

function showDownload(s){
  $('download').href = '/media/' + s.file;
  $('download').hidden = false;
  $('srt').hidden = !s.srt;
  if(s.srt) $('srt').href = s.srt;
}

$('export').onclick = async () => {
  const button = $('export');
  button.disabled = true;
  $('download').hidden = true;
  $('srt').hidden = true;
  try{
    await requireSource();
    const s = await runExport(exportSettings(id, Number($('start').value), Number($('end').value)));
    showDownload(s);
    status('Ready · 1080 × 1920 · ' + s.encoder + ' · ' + s.caption_words + ' caption words');
    await refreshLibrary();
  }catch(e){
    status(e.message);
  }finally{
    button.disabled = false;
  }
};

$('batch').onclick = async () => {
  const button = $('batch');
  button.disabled = true;
  $('export').disabled = true;
  try{
    await requireSource();
    const selected = highlights[Number($('recent').value)];
    if(!selected) throw Error('Find highlights first.');
    const candidates = highlights.filter(h => h.job === selected.job);
    const source = await request('/highlight-source', {job: selected.job});
    for(let i=0; i<candidates.length; i++){
      const h = candidates[i], body = exportSettings(source.id, h.start, h.end);
      body.title = ($('clip-title').value || 'Highlight') + ' ' + (i+1);
      const s = await runExport(body, 'Clip ' + (i+1) + ' / ' + candidates.length + ' · ');
      showDownload(s);
      await refreshLibrary();
    }
    status(candidates.length + ' clips exported. Open My clips to preview and download.');
  }catch(e){
    status(e.message);
  }finally{
    button.disabled = false;
    $('export').disabled = false;
  }
};

// --- MY CLIPS & SMART PROJECT FOLDERS BROWSER ---
async function refreshLibrary(){
  try{
    cachedProjects = await request('/api/projects');
  }catch(e){
    cachedProjects = [];
  }
  
  // Update total clips pill
  const totalClips = cachedProjects.reduce((sum, p) => sum + (p.clip_count || 0), 0);
  if($('library-count')) $('library-count').textContent = totalClips;

  // Update project-select dropdown in editor
  if($('project-select')){
    const currentVal = $('project-select').value;
    $('project-select').replaceChildren();
    const optNew = document.createElement('option');
    optNew.value = '_new';
    optNew.textContent = '+ Create New Project';
    $('project-select').append(optNew);
    
    for(const p of cachedProjects){
      const opt = document.createElement('option');
      opt.value = p.id;
      opt.textContent = '📁 ' + p.name + ' (' + p.clip_count + ')';
      if(p.id === currentVal || p.folder === currentVal) opt.selected = true;
      $('project-select').append(opt);
    }
  }

  // Render library views
  if(currentViewProject){
    await openProject(currentViewProject);
  } else {
    renderProjectsGrid();
  }
}

function renderProjectsGrid(){
  currentViewProject = null;
  if($('projects-view')) $('projects-view').hidden = false;
  if($('project-detail-view')) $('project-detail-view').hidden = true;
  if($('bc-sep')) $('bc-sep').hidden = true;
  if($('bc-current-title')) $('bc-current-title').hidden = true;

  const host = $('projects-grid');
  if(!host) return;
  host.replaceChildren();

  const query = ($('project-search')?.value || '').toLowerCase().trim();
  const sortMode = $('project-sort')?.value || 'newest';

  let list = [...cachedProjects];
  if(query){
    list = list.filter(p => (p.name||'').toLowerCase().includes(query) || (p.source_title||'').toLowerCase().includes(query) || (p.folder||'').toLowerCase().includes(query));
  }

  if(sortMode === 'newest') list.sort((a,b) => (b.updated_at||'').localeCompare(a.updated_at||''));
  else if(sortMode === 'oldest') list.sort((a,b) => (a.updated_at||'').localeCompare(b.updated_at||''));
  else if(sortMode === 'clips') list.sort((a,b) => (b.clip_count||0) - (a.clip_count||0));
  else if(sortMode === 'name') list.sort((a,b) => (a.name||'').localeCompare(b.name||''));

  if(!list.length){
    const empty = document.createElement('div');
    empty.className = 'empty-library';
    empty.style.gridColumn = '1 / -1';
    empty.innerHTML = '<h3>No project folders found</h3><p>Generate clips or create a new project folder to start organizing.</p>';
    host.append(empty);
    return;
  }

  for(const p of list){
    const card = document.createElement('article');
    card.className = 'project-card-item';

    const top = document.createElement('div');
    top.className = 'pci-top';

    const icon = document.createElement('div');
    icon.className = 'pci-folder-icon';
    icon.textContent = '📁';

    const info = document.createElement('div');
    info.className = 'pci-info';
    const h3 = document.createElement('h3');
    h3.textContent = p.name;
    const fldr = document.createElement('small');
    fldr.textContent = 'folder: ' + p.folder;
    const badge = document.createElement('span');
    badge.className = 'clip-pill';
    badge.textContent = p.clip_count + (p.clip_count === 1 ? ' clip' : ' clips');
    info.append(h3, fldr, badge);
    top.append(icon, info);

    const meta = document.createElement('div');
    meta.className = 'pci-meta';
    if(p.source_title){
      const st = document.createElement('div');
      st.textContent = '📹 ' + (p.source_title.length > 42 ? p.source_title.slice(0, 42) + '…' : p.source_title);
      st.title = p.source_title;
      meta.append(st);
    }
    const dt = document.createElement('div');
    dt.textContent = '🕒 ' + new Date(p.updated_at).toLocaleDateString() + ' ' + new Date(p.updated_at).toLocaleTimeString([], {hour:'2-digit',minute:'2-digit'});
    meta.append(dt);

    const actions = document.createElement('div');
    actions.className = 'pci-actions';

    const openBtn = document.createElement('button');
    openBtn.className = 'primary';
    openBtn.textContent = '📂 Open';
    openBtn.onclick = (e) => { e.stopPropagation(); openProject(p.id); };

    const expBtn = document.createElement('button');
    expBtn.className = 'secondary';
    expBtn.textContent = '💻 Explorer';
    expBtn.title = 'Open in Windows Explorer';
    expBtn.onclick = (e) => { e.stopPropagation(); request('/api/projects/' + p.id + '/open'); };

    const renBtn = document.createElement('button');
    renBtn.className = 'secondary';
    renBtn.textContent = '✏️ Rename';
    renBtn.onclick = (e) => { e.stopPropagation(); showRenameModal(p); };

    const delBtn = document.createElement('button');
    delBtn.className = 'secondary danger';
    delBtn.textContent = '🗑️ Delete';
    delBtn.onclick = (e) => { e.stopPropagation(); confirmDeleteProject(p); };

    actions.append(openBtn, expBtn, renBtn, delBtn);

    card.append(top, meta, actions);
    card.onclick = () => openProject(p.id);
    host.append(card);
  }
}

async function openProject(projectId){
  currentViewProject = projectId;
  let p = null;
  try{
    p = await request('/api/projects/' + projectId);
  }catch(e){
    status('Could not load project: ' + e.message);
    currentViewProject = null;
    renderProjectsGrid();
    return;
  }

  if($('projects-view')) $('projects-view').hidden = true;
  if($('project-detail-view')) $('project-detail-view').hidden = false;
  if($('bc-sep')) $('bc-sep').hidden = false;
  if($('bc-current-title')){
    $('bc-current-title').hidden = false;
    $('bc-current-title').textContent = p.name;
  }
  if($('project-detail-title')) $('project-detail-title').textContent = p.name;
  if($('project-detail-badge')) $('project-detail-badge').textContent = (p.clips||[]).length + ' clips';
  if($('project-detail-desc')){
    $('project-detail-desc').textContent = 'Location: ' + p.path + (p.source_title ? ' · Source: ' + p.source_title : '');
  }

  // Set active project reference
  window.activeProject = p;

  // Wire header buttons
  if($('btn-bulk-schedule-yt')){
    $('btn-bulk-schedule-yt').onclick = () => openYouTubeBulkModal(p);
  }
  if($('btn-open-proj-folder')){
    $('btn-open-proj-folder').onclick = () => request('/api/projects/' + p.id + '/open');
  }
  if($('btn-rename-proj')){
    $('btn-rename-proj').onclick = () => showRenameModal(p);
  }
  if($('btn-delete-proj')){
    $('btn-delete-proj').onclick = () => confirmDeleteProject(p);
  }

  // Wire filter and sort controls
  document.querySelectorAll('.status-filter-btn').forEach(b => {
    b.onclick = () => {
      document.querySelectorAll('.status-filter-btn').forEach(x => x.classList.toggle('active', x === b));
      currentClipStatusFilter = b.dataset.statusFilter || 'all';
      renderProjectClips(p);
    };
  });

  if($('clip-sort-select')){
    $('clip-sort-select').onchange = () => {
      currentClipSortMode = $('clip-sort-select').value;
      renderProjectClips(p);
    };
  }

  renderProjectClips(p);
}

let currentClipStatusFilter = 'all';
let currentClipSortMode = 'newest';
let myClipsViewMode = localStorage.getItem('myclips_view_mode') || 'grid';

function setViewMode(mode) {
  myClipsViewMode = mode;
  localStorage.setItem('myclips_view_mode', mode);
  if ($('view-mode-grid')) $('view-mode-grid').classList.toggle('active', mode === 'grid');
  if ($('view-mode-list')) $('view-mode-list').classList.toggle('active', mode === 'list');
  const host = $('project-clips-grid');
  if (host) {
    host.className = 'library-grid ' + (mode === 'list' ? 'view-list' : 'view-grid');
  }
}

// Close any open more dropdowns on outside click
document.addEventListener('click', (e) => {
  if (!e.target.closest('.clip-more-container')) {
    document.querySelectorAll('.clip-more-menu.open').forEach(m => m.classList.remove('open'));
  }
});

function formatISTDate(isoString) {
  if (!isoString) return '';
  try {
    const d = new Date(isoString);
    return d.toLocaleString('en-IN', {
      timeZone: 'Asia/Kolkata',
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
      hour12: true
    }) + ' IST';
  } catch(e) {
    return isoString;
  }
}

function getClipStatusInfo(clip) {
  const st = clip.upload_status || 'new';
  if (st === 'both') {
    return { cls: 'badge-both', label: '✅ Both Published', title: 'Published to YouTube Shorts and Instagram' };
  }
  if (st === 'ig') {
    return { cls: 'badge-ig', label: '📸 IG Published', title: 'Published to Instagram' };
  }
  
  // 1. Strict verified Public status: ONLY if YouTube Data API confirms privacyStatus === 'public'
  if (clip.youtube_privacy === 'public' && clip.youtube_video_id) {
    return { cls: 'badge-public', label: '🌐 Public Short', title: `Verified Public on YouTube: ID ${clip.youtube_video_id}` };
  }

  // 2. Scheduled status handling (never infer Public from elapsed time alone)
  if (clip.youtube_scheduled_time) {
    const isPast = new Date(clip.youtube_scheduled_time) <= new Date();
    // If the scheduled time has arrived/passed, but YouTube has not yet confirmed public status
    if (isPast) {
      return { 
        cls: 'badge-pending', 
        label: '⏳ Publication Pending', 
        title: `Scheduled release time (${formatISTDate(clip.youtube_scheduled_time)}) has arrived. Awaiting YouTube public status confirmation. ID: ${clip.youtube_video_id || ''}` 
      };
    }
    // Future scheduled release
    return { cls: 'badge-scheduled', label: `📅 Scheduled: ${formatISTDate(clip.youtube_scheduled_time)}`, title: `Scheduled to publish at ${formatISTDate(clip.youtube_scheduled_time)}` };
  }

  // 3. Uploaded as private without a scheduled timestamp
  if (clip.youtube_video_id || st === 'shorts' || clip.youtube_privacy === 'private') {
    return { cls: 'badge-private', label: '🔒 Private Short', title: `Uploaded as Private Short to @APGTAGaming: ID ${clip.youtube_video_id || ''}` };
  }
  if (st === 'failed') {
    return { cls: 'badge-failed', label: '❌ Failed', title: 'Upload failed. Click Publish to retry.' };
  }
  return { cls: 'badge-ready', label: '✨ Ready', title: 'Ready to preview, publish, or schedule' };
}

function renderProjectClips(p){
  const host = $('project-clips-grid');
  if(!host) return;
  setViewMode(myClipsViewMode);
  host.replaceChildren();

  // Wire view toggle buttons
  if ($('view-mode-grid')) $('view-mode-grid').onclick = () => { setViewMode('grid'); renderProjectClips(p); };
  if ($('view-mode-list')) $('view-mode-list').onclick = () => { setViewMode('list'); renderProjectClips(p); };

  const allClips = p.clips || [];

  // Update counts on filter pills
  const counts = { new: 0, ig: 0, shorts: 0, both: 0, failed: 0 };
  allClips.forEach(c => {
    const st = c.upload_status || 'new';
    if(st === 'both'){ counts.both++; counts.ig++; counts.shorts++; }
    else if(st === 'ig') counts.ig++;
    else if(st === 'shorts' || c.youtube_video_id || c.youtube_scheduled_time) counts.shorts++;
    else if(st === 'failed') counts.failed++;
    else counts.new++;
  });
  if($('count-status-new')) $('count-status-new').textContent = counts.new;
  if($('count-status-ig')) $('count-status-ig').textContent = counts.ig;
  if($('count-status-shorts')) $('count-status-shorts').textContent = counts.shorts;
  if($('count-status-both')) $('count-status-both').textContent = counts.both;
  if($('count-status-failed')) $('count-status-failed').textContent = counts.failed;

  // Filter clips
  let filtered = allClips.filter(c => {
    const st = c.upload_status || 'new';
    if(currentClipStatusFilter === 'all') return true;
    if(currentClipStatusFilter === 'new') return st === 'new' && !c.youtube_video_id && !c.youtube_scheduled_time;
    if(currentClipStatusFilter === 'shorts') return st === 'shorts' || st === 'both' || Boolean(c.youtube_video_id) || Boolean(c.youtube_scheduled_time);
    if(currentClipStatusFilter === 'ig') return st === 'ig' || st === 'both';
    if(currentClipStatusFilter === 'both') return st === 'both';
    if(currentClipStatusFilter === 'failed') return st === 'failed';
    return true;
  });

  // Sort clips
  if(currentClipSortMode === 'num_asc'){
    filtered.sort((a,b) => (a.clip_number || 0) - (b.clip_number || 0));
  } else if(currentClipSortMode === 'name_asc'){
    filtered.sort((a,b) => (a.clip_name || a.id).localeCompare(b.clip_name || b.id));
  } else if(currentClipSortMode === 'oldest'){
    filtered.sort((a,b) => new Date(a.created_at || (a.created*1000) || 0) - new Date(b.created_at || (b.created*1000) || 0));
  } else {
    filtered.sort((a,b) => new Date(b.created_at || (b.created*1000) || 0) - new Date(a.created_at || (a.created*1000) || 0));
  }

  if(!filtered.length){
    const empty = document.createElement('div');
    empty.className = 'empty-library';
    empty.style.gridColumn = '1 / -1';
    empty.innerHTML = `<h3>No clips match filter "${currentClipStatusFilter}"</h3><p>Try selecting "All Clips" above.</p>`;
    host.append(empty);
    return;
  }

  for(const clip of filtered){
    const card = document.createElement('article');
    const st = clip.upload_status || 'new';
    card.className = 'clip-card' + (st === 'new' ? ' is-new-clip' : '');

    const statusInfo = getClipStatusInfo(clip);

    // 1. Header with Badge & Project Pill (Grid View)
    const cardHead = document.createElement('div');
    cardHead.className = 'clip-card-header';

    const headLeft = document.createElement('div');
    headLeft.className = 'clip-card-header-left';

    const badge = document.createElement('span');
    badge.className = 'upload-badge ' + statusInfo.cls;
    badge.textContent = statusInfo.label;
    badge.title = statusInfo.title;

    const projPill = document.createElement('small');
    projPill.className = 'clip-pill';
    projPill.style.fontSize = '10px';
    projPill.textContent = '📁 ' + (clip.clip_name ? clip.clip_name.replace(/_\d+$/, '') : p.name);

    headLeft.append(badge, projPill);
    cardHead.append(headLeft);

    // 2. Video Thumbnail Preview with Duration Overlay
    const videoWrap = document.createElement('div');
    videoWrap.className = 'clip-video-wrap';
    videoWrap.title = 'Click to preview video';

    const video = document.createElement('video');
    video.src = '/media/' + (clip.canonical_file ? clip.clip_name : clip.id);
    video.controls = false;
    video.preload = 'metadata';
    video.muted = true;
    video.onmouseover = () => { try { video.play(); } catch(e){} };
    video.onmouseout = () => { try { video.pause(); video.currentTime = 0; } catch(e){} };

    const durPill = document.createElement('span');
    durPill.className = 'clip-duration-pill';
    durPill.textContent = (clip.duration || 30).toFixed(1) + 's';

    videoWrap.append(video, durPill);
    videoWrap.onclick = () => openClipPreview(p, clip);

    // 3. Titles & Info
    const infoWrap = document.createElement('div');
    infoWrap.className = 'clip-info-wrap';

    // List view top header
    const listHeader = document.createElement('div');
    listHeader.className = 'list-header-row';
    const badgeList = badge.cloneNode(true);
    const pillList = projPill.cloneNode(true);
    listHeader.append(badgeList, pillList);

    const title = document.createElement('h3');
    title.className = 'clip-main-name';
    title.textContent = clip.clip_name || ('Clip ' + clip.id.slice(0, 8));

    const sub = document.createElement('p');
    sub.className = 'clip-subtitle';
    sub.textContent = clip.subtitle || clip.title || '';

    const meta = document.createElement('p');
    meta.className = 'clip-timing';
    meta.textContent = (clip.duration || 30).toFixed(1) + 's · ' + new Date(clip.created_at || (clip.created*1000) || Date.now()).toLocaleDateString();

    infoWrap.append(listHeader, title, sub, meta);

    // 4. Simplified Primary Action Bar: [Preview | Publish | Schedule | ⋯ More]
    const actBar = document.createElement('div');
    actBar.className = 'clip-primary-actions-bar';

    // Action 1: Preview
    const btnPreview = document.createElement('button');
    btnPreview.className = 'btn-action-preview';
    btnPreview.innerHTML = '▶ Preview';
    btnPreview.title = 'Play completed clip preview';
    btnPreview.onclick = () => openClipPreview(p, clip);

    // Action 2: Publish
    const isUploaded = Boolean(clip.youtube_video_id || st === 'both');
    const btnPublish = document.createElement('button');
    btnPublish.className = 'btn-action-publish' + (isUploaded ? ' uploaded' : '');
    btnPublish.innerHTML = isUploaded ? '🚀 Publish ✓' : '🚀 Publish';
    btnPublish.title = isUploaded ? 'Clip is already published. Click to review or republish.' : 'Publish to YouTube, Instagram, or Both';
    btnPublish.onclick = () => openClipPublish(p, clip);

    // Action 3: Schedule
    const btnSchedule = document.createElement('button');
    btnSchedule.className = 'btn-action-schedule';
    btnSchedule.innerHTML = clip.youtube_scheduled_time ? '📅 Scheduled' : '📅 Schedule';
    btnSchedule.title = 'Schedule publication date and time in IST';
    btnSchedule.onclick = () => openClipSchedule(p, clip);

    // Action 4: ⋯ More Dropdown
    const moreWrap = document.createElement('div');
    moreWrap.className = 'clip-more-container';

    const moreBtn = document.createElement('button');
    moreBtn.className = 'btn-action-more';
    moreBtn.title = 'More options (copy, rename, move, download, delete)';
    moreBtn.textContent = '⋯';

    const moreMenu = document.createElement('div');
    moreMenu.className = 'clip-more-menu';

    moreBtn.onclick = (e) => {
      e.stopPropagation();
      const isOpen = moreMenu.classList.contains('open');
      document.querySelectorAll('.clip-more-menu.open').forEach(m => m.classList.remove('open'));
      if(!isOpen) moreMenu.classList.add('open');
    };

    // Item: Copy Title
    const miCopyTitle = document.createElement('button');
    miCopyTitle.className = 'clip-more-item';
    miCopyTitle.innerHTML = '📋 Copy Title';
    miCopyTitle.onclick = async () => {
      moreMenu.classList.remove('open');
      try {
        await navigator.clipboard.writeText(clip.title || clip.clip_name || '');
        status('✓ Copied Title to clipboard!');
      } catch(e){}
    };

    // Item: Copy Caption & Tags
    const miCopyCaption = document.createElement('button');
    miCopyCaption.className = 'clip-more-item';
    miCopyCaption.innerHTML = '📋 Copy Caption &amp; Tags';
    miCopyCaption.onclick = async () => {
      moreMenu.classList.remove('open');
      try {
        const text = clip.instagram_caption || clip.youtube_caption || `${clip.title}\n\n${clip.hashtags || ''}`;
        await navigator.clipboard.writeText(text);
        status('✓ Copied Caption & Tags to clipboard!');
      } catch(e){}
    };

    // Item: Regenerate Metadata
    const miRegen = document.createElement('button');
    miRegen.className = 'clip-more-item';
    miRegen.innerHTML = '🔄 Regenerate Metadata';
    miRegen.onclick = async () => {
      moreMenu.classList.remove('open');
      miRegen.disabled = true;
      status('Regenerating metadata for ' + (clip.clip_name || clip.id) + '...');
      try {
        const fresh = await request('/api/clips/' + clip.id + '/regenerate_metadata', { project_id: p.id });
        clip.title = fresh.title;
        clip.subtitle = fresh.subtitle;
        clip.summary = fresh.summary;
        clip.instagram_caption = fresh.instagram_caption;
        clip.youtube_caption = fresh.youtube_caption;
        clip.hashtags = fresh.hashtags;
        sub.textContent = clip.subtitle;
        title.textContent = clip.clip_name || fresh.title;
        status('✓ Fresh metadata generated for ' + (clip.clip_name || clip.id));
      } catch(e) {
        status('Regeneration failed: ' + e.message);
      } finally {
        miRegen.disabled = false;
      }
    };

    // Item: Rename Clip
    const miRename = document.createElement('button');
    miRename.className = 'clip-more-item';
    miRename.innerHTML = '✏️ Rename Clip';
    miRename.onclick = () => {
      moreMenu.classList.remove('open');
      openClipRename(p, clip);
    };

    // Item: Move Clip
    const miMove = document.createElement('button');
    miMove.className = 'clip-more-item';
    miMove.innerHTML = '📦 Move to Project';
    miMove.onclick = () => {
      moreMenu.classList.remove('open');
      showMoveClipModal(p.id, clip.id);
    };

    // Item: Open Folder in Explorer
    const miOpenFolder = document.createElement('button');
    miOpenFolder.className = 'clip-more-item';
    miOpenFolder.innerHTML = '📂 Open in Explorer';
    miOpenFolder.onclick = async () => {
      moreMenu.classList.remove('open');
      try {
        await request(`/api/clips/${clip.id}/open?project_id=${p.id}`);
        status('Opened folder in Explorer.');
      } catch(e){
        status('Explorer open note: ' + e.message);
      }
    };

    // Item: Download MP4
    const miMp4 = document.createElement('a');
    miMp4.className = 'clip-more-item';
    miMp4.href = '/media/' + (clip.canonical_file ? clip.clip_name : clip.id);
    miMp4.download = (clip.clip_name || ('apclip-' + clip.id)) + '.mp4';
    miMp4.innerHTML = '↓ Download MP4';

    // Item: Download SRT
    let miSrt = null;
    if(clip.srt){
      miSrt = document.createElement('a');
      miSrt.className = 'clip-more-item';
      miSrt.href = clip.srt;
      miSrt.innerHTML = '↓ Download SRT';
    }

    // Item: View on YouTube
    let miViewYt = null;
    if(clip.youtube_url || clip.youtube_video_id){
      miViewYt = document.createElement('a');
      miViewYt.className = 'clip-more-item';
      miViewYt.href = clip.youtube_url || ('https://youtube.com/shorts/' + clip.youtube_video_id);
      miViewYt.target = '_blank';
      miViewYt.rel = 'noopener';
      miViewYt.innerHTML = '▶️ View on YouTube';
    }

    // Item: Reset Status
    const miReset = document.createElement('button');
    miReset.className = 'clip-more-item';
    miReset.innerHTML = '↺ Reset to Ready';
    miReset.onclick = async () => {
      moreMenu.classList.remove('open');
      try {
        await request('/api/clips/' + clip.id + '/upload_status', { project_id: p.id, status: 'new' });
        clip.upload_status = 'new';
        clip.youtube_video_id = null;
        clip.youtube_scheduled_time = null;
        renderProjectClips(p);
        status('Status reset to Ready.');
      } catch(e) {
        status('Reset failed: ' + e.message);
      }
    };

    // Item: Delete Clip
    const miDelete = document.createElement('button');
    miDelete.className = 'clip-more-item danger';
    miDelete.innerHTML = '🗑️ Delete Clip';
    miDelete.onclick = async () => {
      moreMenu.classList.remove('open');
      if(confirm(`Are you sure you want to delete ${clip.clip_name || 'this clip'}? This cannot be undone.`)){
        try{
          await request('/api/projects/' + p.id + '/clips/' + clip.id, {}, 'DELETE');
          await openProject(p.id);
          status('Clip deleted.');
        }catch(e){
          status(e.message);
        }
      }
    };

    moreMenu.append(miCopyTitle, miCopyCaption, miRegen, miRename, miMove, miOpenFolder, miMp4);
    if(miSrt) moreMenu.append(miSrt);
    if(miViewYt) moreMenu.append(miViewYt);
    moreMenu.append(miReset, miDelete);
    moreWrap.append(moreBtn, moreMenu);

    actBar.append(btnPreview, btnPublish, btnSchedule, moreWrap);

    card.append(cardHead, videoWrap, infoWrap, actBar);
    host.append(card);
  }
}

// ==========================================
// 1. Dedicated Clip Preview Modal
// ==========================================
function openClipPreview(p, clip) {
  const dlg = $('clip-preview-modal');
  if (!dlg) return;

  const video = $('preview-modal-video');
  const modalName = $('preview-modal-name');
  const modalTitle = $('preview-modal-title');
  const modalSub = $('preview-modal-subtitle');
  const modalMeta = $('preview-modal-meta');
  const btnPub = $('preview-btn-publish');
  const btnSched = $('preview-btn-schedule');
  const btnDl = $('preview-btn-download');

  const mp4Url = '/media/' + (clip.canonical_file ? clip.clip_name : clip.id);

  if (video) {
    video.src = mp4Url;
    video.currentTime = 0;
    try { video.play(); } catch(e){}
  }

  if (modalName) modalName.textContent = clip.clip_name || clip.id;
  if (modalTitle) modalTitle.textContent = clip.title || clip.clip_name;
  if (modalSub) modalSub.textContent = clip.subtitle || '';
  if (modalMeta) {
    modalMeta.textContent = `Duration: ${(clip.duration || 30).toFixed(1)}s · Project: ${p.name} · Created: ${new Date(clip.created_at || (clip.created*1000) || Date.now()).toLocaleDateString()}`;
  }

  if (btnDl) {
    btnDl.href = mp4Url;
    btnDl.download = (clip.clip_name || clip.id) + '.mp4';
  }

  if (btnPub) {
    btnPub.onclick = () => {
      closeDialog(dlg);
      openClipPublish(p, clip);
    };
  }

  if (btnSched) {
    btnSched.onclick = () => {
      closeDialog(dlg);
      openClipSchedule(p, clip);
    };
  }

  const closeBtn = $('clip-preview-close');
  if (closeBtn) {
    closeBtn.onclick = () => {
      if (video) video.pause();
      closeDialog(dlg);
    };
  }

  openDialog(dlg);
}

// ==========================================
// 2. Dedicated Clip Publish Modal
// ==========================================
let currentPubPlatform = 'yt';

async function openClipPublish(p, clip) {
  const dlg = $('clip-publish-modal');
  if (!dlg) return;

  const resBox = $('pub-result-box');
  if (resBox) resBox.style.display = 'none';

  const titleInp = $('pub-title-input');
  const descInp = $('pub-desc-input');
  const hashInp = $('pub-hashtags-input');
  const privSel = $('pub-privacy-select');
  const confirmCheck = $('pub-approval-check');
  const confirmBtn = $('pub-confirm-btn');
  const testBtn = $('pub-test-btn');

  // Populate metadata
  if (titleInp) titleInp.value = clip.title || clip.clip_name || '';
  if (descInp) descInp.value = clip.youtube_caption || clip.instagram_caption || '';
  if (hashInp) hashInp.value = clip.hashtags || '#shorts #apgtagaming #amanpatel #viral';
  if (privSel) privSel.value = 'private';
  if (confirmCheck) confirmCheck.checked = false;

  // Platform selection tabs
  currentPubPlatform = 'yt';
  const tabs = document.querySelectorAll('.platform-tab');
  tabs.forEach(t => {
    t.classList.toggle('active', t.dataset.platform === currentPubPlatform);
    t.onclick = () => {
      currentPubPlatform = t.dataset.platform;
      tabs.forEach(x => x.classList.toggle('active', x === t));
      updatePlatformUI();
    };
  });

  const updatePlatformUI = () => {
    const accYt = $('pub-acc-yt');
    const accIg = $('pub-acc-ig');
    if (accYt) accYt.style.display = (currentPubPlatform === 'yt' || currentPubPlatform === 'both') ? 'flex' : 'none';
    if (accIg) accIg.style.display = (currentPubPlatform === 'ig' || currentPubPlatform === 'both') ? 'flex' : 'none';
  };
  updatePlatformUI();

  // Check accounts status
  try {
    const ytStatus = await request('/api/auth/youtube/status');
    const igStatus = await request('/api/auth/instagram/status');

    if ($('pub-yt-handle')) $('pub-yt-handle').textContent = ytStatus.channel?.title ? `${ytStatus.channel.title} (@APGTAGaming)` : 'AP GTA Gaming (@APGTAGaming)';
    if ($('pub-yt-status-badge')) {
      $('pub-yt-status-badge').className = 'upload-badge ' + (ytStatus.connected ? 'badge-ready' : 'badge-failed');
      $('pub-yt-status-badge').textContent = ytStatus.connected ? 'Connected' : 'Disconnected';
    }

    if ($('pub-ig-status-badge')) {
      $('pub-ig-status-badge').className = 'upload-badge ' + (igStatus.connected ? 'badge-ready' : 'badge-failed');
      $('pub-ig-status-badge').textContent = igStatus.connected ? 'Connected' : 'Disconnected';
    }
  } catch(e){}

  // Test Dry-Run Handler
  if (testBtn) {
    testBtn.disabled = false;
    testBtn.onclick = async () => {
      testBtn.disabled = true;
      testBtn.textContent = '⏳ Testing...';
      if (resBox) {
        resBox.style.display = 'block';
        resBox.style.background = '#130b20';
        resBox.style.color = '#00f0ff';
        resBox.innerHTML = '🧪 <b>Testing parameters and token authorization...</b>';
      }
      try {
        const titleVal = titleInp?.value || clip.title;
        const descVal = descInp?.value || clip.youtube_caption;
        const tagsVal = hashInp?.value || clip.hashtags;
        const privVal = privSel?.value || 'private';

        let res;
        if (currentPubPlatform === 'both') {
          res = await request(`/api/clips/${clip.id}/upload_both`, {
            project_id: p.id,
            privacy_status: privVal,
            dry_run: true,
            title: titleVal,
            description: descVal,
            hashtags: tagsVal
          });
        } else {
          res = await request('/api/youtube/upload', {
            project_id: p.id,
            clip_id: clip.id,
            privacy_status: privVal,
            dry_run: true,
            title: titleVal,
            description: descVal,
            hashtags: tagsVal
          });
        }
        if (resBox) {
          resBox.style.color = '#00ff88';
          resBox.innerHTML = `✅ <b>Dry-Run Test Passed!</b> Channel & video verified. Size: ${res.size_mb || 'OK'} MB. Ready to publish safely.`;
        }
      } catch(e) {
        if (resBox) {
          resBox.style.color = '#ff4b72';
          resBox.innerHTML = `❌ <b>Test Note:</b> ${e.message}`;
        }
      } finally {
        testBtn.disabled = false;
        testBtn.textContent = '🧪 Test (Dry-Run)';
      }
    };
  }

  // Publish Confirm Handler
  if (confirmBtn) {
    confirmBtn.disabled = false;
    confirmBtn.textContent = '🚀 Confirm & Publish';
    confirmBtn.onclick = async () => {
      if (confirmCheck && !confirmCheck.checked) {
        alert('Please review and check the confirmation box to approve publishing.');
        return;
      }

      confirmBtn.disabled = true;
      confirmBtn.textContent = '⏳ Publishing Video...';
      if (resBox) {
        resBox.style.display = 'block';
        resBox.style.background = '#130b20';
        resBox.style.color = '#00f0ff';
        resBox.innerHTML = '⏳ <b>Initiating verified API upload to target platforms...</b>';
      }

      try {
        const titleVal = titleInp?.value || clip.title;
        const descVal = descInp?.value || clip.youtube_caption;
        const tagsVal = hashInp?.value || clip.hashtags;
        const privVal = privSel?.value || 'private';

        let res;
        if (currentPubPlatform === 'both') {
          res = await request(`/api/clips/${clip.id}/upload_both`, {
            project_id: p.id,
            privacy_status: privVal,
            dry_run: false,
            title: titleVal,
            description: descVal,
            hashtags: tagsVal
          });
          clip.upload_status = res.status;
          if (res.youtube?.video_id) {
            clip.youtube_video_id = res.youtube.video_id;
            clip.youtube_url = res.youtube.video_url;
            clip.youtube_privacy = privVal;
          }
          if (resBox) {
            if (res.status === 'both') {
              resBox.style.color = '#00ff88';
              resBox.innerHTML = `🎉 <b>Published to both YouTube & Instagram!</b><br>YouTube Short: <a href="${clip.youtube_url}" target="_blank" style="color:#00f0ff">${clip.youtube_url}</a>`;
            } else if (res.status === 'shorts') {
              resBox.style.color = '#00ff88';
              resBox.innerHTML = `✅ <b>Uploaded to YouTube Shorts as ${privVal.toUpperCase()}!</b><br>Video ID: <b>${clip.youtube_video_id}</b><br><a href="${clip.youtube_url}" target="_blank" style="color:#00f0ff;">View Short: ${clip.youtube_url}</a><br><small style="color:var(--muted)">Note: Instagram disconnected (auth required in Settings).</small>`;
            } else {
              resBox.style.color = '#ff4b72';
              resBox.innerHTML = `⚠️ <b>Publish Result:</b> ${res.summary}`;
            }
          }
        } else {
          res = await request('/api/youtube/upload', {
            project_id: p.id,
            clip_id: clip.id,
            privacy_status: privVal,
            dry_run: false,
            title: titleVal,
            description: descVal,
            hashtags: tagsVal
          });
          clip.youtube_video_id = res.video_id;
          clip.youtube_url = res.video_url;
          clip.youtube_privacy = privVal;
          clip.upload_status = (privVal === 'public') ? 'public' : 'private';
          if (resBox) {
            resBox.style.color = '#00ff88';
            resBox.innerHTML = `🎉 <b>Successfully Uploaded Short to @APGTAGaming!</b><br>Privacy: <b>${privVal.toUpperCase()}</b> · Video ID: <b>${res.video_id}</b><br><a href="${res.video_url}" target="_blank" style="color:#00f0ff;font-weight:700;">▶️ Open Short on YouTube: ${res.video_url}</a>`;
          }
        }

        // Save customized metadata to local record
        clip.title = titleVal;
        clip.youtube_caption = descVal;
        clip.hashtags = tagsVal;
        await request(`/api/clips/${clip.id}/metadata`, {
          project_id: p.id,
          updates: { title: titleVal, youtube_caption: descVal, hashtags: tagsVal }
        });

        renderProjectClips(p);
      } catch(e) {
        if (resBox) {
          resBox.style.color = '#ff4b72';
          resBox.innerHTML = `❌ <b>Publishing Error:</b> ${e.message}`;
        }
      } finally {
        confirmBtn.disabled = false;
        confirmBtn.textContent = '🚀 Done';
      }
    };
  }

  const closeBtn = $('clip-publish-close');
  if (closeBtn) closeBtn.onclick = () => closeDialog(dlg);

  openDialog(dlg);
}

// ==========================================
// 3. Dedicated Clip Schedule Modal (IST)
// ==========================================
async function openClipSchedule(p, clip) {
  const dlg = $('clip-schedule-modal');
  if (!dlg) return;

  const info = $('sched-clip-info');
  const scopeSel = $('sched-scope-select');
  const dtInput = $('sched-datetime-input');
  const intWrap = $('sched-interval-wrap');
  const intSel = $('sched-interval-select');
  const timetableBox = $('sched-timetable-box');
  const resBox = $('sched-result-box');
  const confirmBtn = $('sched-confirm-btn');

  if (resBox) resBox.style.display = 'none';
  if (info) info.textContent = `Clip: ${clip.clip_name || clip.id} — "${clip.subtitle || clip.title || ''}"`;

  // Default datetime in IST: 2 hours from current time
  const defaultSlot = new Date(Date.now() + 2 * 3600 * 1000);
  const pad = (n) => String(n).padStart(2, '0');
  const localIso = `${defaultSlot.getFullYear()}-${pad(defaultSlot.getMonth()+1)}-${pad(defaultSlot.getDate())}T${pad(defaultSlot.getHours())}:${pad(defaultSlot.getMinutes())}`;
  if (dtInput) dtInput.value = localIso;

  if (scopeSel) {
    scopeSel.value = 'single';
    scopeSel.onchange = () => {
      const isBulk = scopeSel.value === 'bulk';
      if (intWrap) intWrap.style.display = isBulk ? 'flex' : 'none';
      if (timetableBox) timetableBox.style.display = isBulk ? 'block' : 'none';
      if (isBulk) renderBulkTimetable();
    };
  }

  const renderBulkTimetable = async () => {
    try {
      const interval = parseFloat(intSel?.value || '1.0');
      const startIso = dtInput?.value ? new Date(dtInput.value).toISOString() : undefined;
      const res = await request('/api/youtube/bulk_schedule', {
        project_id: p.id,
        interval_hours: interval,
        start_time_iso: startIso,
        dry_run: true
      });
      if (timetableBox) {
        if (!res.plan || !res.plan.length) {
          timetableBox.innerHTML = '<div style="color:var(--muted);padding:8px;">All clips in this project are already scheduled or uploaded!</div>';
        } else {
          timetableBox.innerHTML = res.plan.map((item, idx) => `
            <div style="display:flex;justify-content:space-between;padding:4px 6px;border-bottom:1px solid var(--line);">
              <span><b>Slot #${idx+1}</b> ${item.clip_name}</span>
              <span style="color:#00f0ff;">${formatISTDate(item.scheduled_time_utc)}</span>
            </div>
          `).join('');
        }
      }
    } catch(e) {
      if (timetableBox) timetableBox.innerHTML = `<div style="color:#ff4b72;">Timetable error: ${e.message}</div>`;
    }
  };

  if (intSel) intSel.onchange = renderBulkTimetable;
  if (dtInput) dtInput.onchange = () => { if (scopeSel?.value === 'bulk') renderBulkTimetable(); };

  if (confirmBtn) {
    confirmBtn.disabled = false;
    confirmBtn.textContent = '📅 Confirm Schedule (YouTube)';
    confirmBtn.onclick = async () => {
      confirmBtn.disabled = true;
      confirmBtn.textContent = '⏳ Scheduling...';
      if (resBox) {
        resBox.style.display = 'block';
        resBox.style.background = '#130b20';
        resBox.style.color = '#00f0ff';
        resBox.innerHTML = '⏳ <b>Sending scheduling request to YouTube Data API v3...</b>';
      }

      try {
        const isBulk = scopeSel?.value === 'bulk';
        const startIso = dtInput?.value ? new Date(dtInput.value).toISOString() : new Date(Date.now() + 2 * 3600 * 1000).toISOString();

        if (isBulk) {
          const interval = parseFloat(intSel?.value || '1.0');
          const res = await request('/api/youtube/bulk_schedule', {
            project_id: p.id,
            interval_hours: interval,
            start_time_iso: startIso,
            dry_run: false
          });
          if (resBox) {
            resBox.style.color = '#00ff88';
            resBox.innerHTML = `🎉 <b>Successfully scheduled ${res.count || res.success_count} Shorts in bulk!</b><br>Interval: ${interval} Hour(s) · Automated release slots active.`;
          }
          await openProject(p.id);
        } else {
          const res = await request('/api/youtube/upload', {
            project_id: p.id,
            clip_id: clip.id,
            privacy_status: 'private',
            publish_at: startIso,
            dry_run: false
          });
          clip.youtube_video_id = res.video_id;
          clip.youtube_url = res.video_url;
          clip.youtube_scheduled_time = res.publish_at || startIso;
          clip.upload_status = 'scheduled';
          if (resBox) {
            resBox.style.color = '#00ff88';
            resBox.innerHTML = `🎉 <b>Short Scheduled to @APGTAGaming!</b><br>Publish Slot: <b>${formatISTDate(clip.youtube_scheduled_time)}</b><br>Video ID: <b>${res.video_id}</b>`;
          }
          renderProjectClips(p);
        }
      } catch(e) {
        if (resBox) {
          resBox.style.color = '#ff4b72';
          resBox.innerHTML = `❌ <b>Scheduling Failed:</b> ${e.message}`;
        }
      } finally {
        confirmBtn.disabled = false;
        confirmBtn.textContent = '📅 Done';
      }
    };
  }

  const closeBtn = $('clip-schedule-close');
  if (closeBtn) closeBtn.onclick = () => closeDialog(dlg);
  const cancelBtn = $('sched-cancel-btn');
  if (cancelBtn) cancelBtn.onclick = () => closeDialog(dlg);

  openDialog(dlg);
}

// ==========================================
// 4. Rename Clip Modal
// ==========================================
function openClipRename(p, clip) {
  const dlg = $('clip-rename-modal');
  if (!dlg) return;

  const fnInput = $('rename-clip-filename');
  const titleInput = $('rename-clip-title');
  const saveBtn = $('rename-clip-save');
  const cancelBtn = $('rename-clip-cancel');
  const closeBtn = $('clip-rename-close');

  if (fnInput) fnInput.value = clip.clip_name || clip.id;
  if (titleInput) titleInput.value = clip.title || clip.clip_name;

  if (saveBtn) {
    saveBtn.onclick = async () => {
      const newName = fnInput?.value.trim() || clip.clip_name;
      const newTitle = titleInput?.value.trim() || clip.title;
      try {
        await request(`/api/clips/${clip.id}/rename`, {
          project_id: p.id,
          new_name: newName,
          new_title: newTitle
        });
        clip.clip_name = newName;
        clip.title = newTitle;
        closeDialog(dlg);
        renderProjectClips(p);
        status('✓ Clip renamed successfully!');
      } catch(e) {
        alert('Rename error: ' + e.message);
      }
    };
  }

  if (cancelBtn) cancelBtn.onclick = () => closeDialog(dlg);
  if (closeBtn) closeBtn.onclick = () => closeDialog(dlg);

  openDialog(dlg);
}

function openDialog(dlg) {
  if (!dlg) return;
  if (typeof dlg.showModal === 'function') {
    try { dlg.showModal(); } catch(e) { dlg.setAttribute('open', ''); }
  } else {
    dlg.setAttribute('open', '');
  }
  dlg.style.display = 'block';
}

function closeDialog(dlg) {
  if (!dlg) return;
  if (typeof dlg.close === 'function') {
    try { dlg.close(); } catch(e) { dlg.removeAttribute('open'); }
  } else {
    dlg.removeAttribute('open');
  }
  dlg.style.display = 'none';
}

// Modal handling
function showRenameModal(p){
  const diag = $('rename-proj-dialog');
  if(!diag) return;
  $('rename-proj-input').value = p.name;
  $('rename-proj-confirm').onclick = async () => {
    const val = $('rename-proj-input').value.trim();
    if(!val) return;
    try{
      await request('/api/projects/' + p.id + '/rename', {name: val});
      diag.close();
      await refreshLibrary();
      status('Project renamed to ' + val);
    }catch(e){
      status(e.message);
    }
  };
  $('rename-proj-cancel').onclick = () => diag.close();
  $('rename-proj-close').onclick = () => diag.close();
  diag.showModal();
}

async function confirmDeleteProject(p){
  if(confirm('Are you sure you want to delete the project "' + p.name + '" and ALL its clips? This cannot be undone.')){
    try{
      await request('/api/projects/' + p.id, {}, 'DELETE');
      currentViewProject = null;
      await refreshLibrary();
      status('Project deleted.');
    }catch(e){
      status(e.message);
    }
  }
}

function showNewProjectModal(){
  const diag = $('new-proj-dialog');
  if(!diag) return;
  $('new-proj-input').value = '';
  $('new-proj-confirm').onclick = async () => {
    const val = $('new-proj-input').value.trim();
    if(!val) return;
    try{
      const created = await request('/api/projects', {name: val});
      diag.close();
      await refreshLibrary();
      if(created && created.id) openProject(created.id);
      status('Project created: ' + val);
    }catch(e){
      status(e.message);
    }
  };
  $('new-proj-cancel').onclick = () => diag.close();
  $('new-proj-close').onclick = () => diag.close();
  diag.showModal();
}

function showMoveClipModal(sourceProjId, clipId){
  const diag = $('move-clip-dialog');
  const sel = $('move-clip-target-select');
  if(!diag || !sel) return;
  sel.replaceChildren();

  const others = cachedProjects.filter(x => x.id !== sourceProjId && x.folder !== sourceProjId);
  if(!others.length){
    alert('Create another project first to move this clip.');
    return;
  }
  for(const p of others){
    const opt = document.createElement('option');
    opt.value = p.id;
    opt.textContent = p.name + ' (' + p.folder + ')';
    sel.append(opt);
  }

  $('move-clip-confirm').onclick = async () => {
    const targetProjId = sel.value;
    try{
      await request('/api/projects/move_clip', {from_project: sourceProjId, to_project: targetProjId, clip_id: clipId});
      diag.close();
      await refreshLibrary();
      status('Clip moved successfully.');
    }catch(e){
      status(e.message);
    }
  };
  $('move-clip-cancel').onclick = () => diag.close();
  $('move-clip-close').onclick = () => diag.close();
  diag.showModal();
}

// Search and Sort listeners
if($('project-search')) $('project-search').oninput = () => renderProjectsGrid();
if($('project-sort')) $('project-sort').onchange = () => renderProjectsGrid();
if($('bc-all-projects')) $('bc-all-projects').onclick = () => { currentViewProject = null; renderProjectsGrid(); };
if($('btn-back-projects')) $('btn-back-projects').onclick = () => { currentViewProject = null; renderProjectsGrid(); };
if($('btn-new-project')) $('btn-new-project').onclick = () => showNewProjectModal();

document.querySelectorAll('[data-view]').forEach(b=>b.onclick=()=>{
  document.querySelectorAll('[data-view]').forEach(x=>x.classList.toggle('active',x===b));
  $('editor-view').hidden=b.dataset.view!=='editor';
  $('library-view').hidden=b.dataset.view!=='library';
  if(b.dataset.view==='library') refreshLibrary().catch(e=>status(e.message));
});
$('refresh-library').onclick=()=>refreshLibrary().catch(e=>status(e.message));
request('/highlights').then(showHighlights).catch(e=>status(e.message));
refreshLibrary().catch(e=>status(e.message));

$('make').onclick=async()=>{
  const url=$('url').value.trim();
  if(!url&&!id){status('Paste a video link or upload a file first.');return;}
  const b=$('make');
  b.disabled=true;
  $('make-results').hidden=false;
  $('make-grid').replaceChildren();
  $('make-progress').style.width='2%';
  const pName = ($('project-name')?.value || '').trim();
  try{
    const {job}=await request('/make',{
      ...(url?{url}:{id}),
      count:Number($('count').value),
      mode:$('mode').value,
      accurate:$('accurate').value,
      min_len:Number($('minlen').value),
      max_len:Number($('length').value),
      layout:makeLayout(),
      cam:rect.cam,
      game:rect.game,
      top:Number($('top').value)/100,
      caption_style:style,
      language:$('language').value==='auto'?'':$('language').value,
      avatar:$('avatar')?.value||'auto',
      project_name: pName,
      project_folder: pName
    });
  const shown=new Set();
  for(;;){const s=await request('/make/'+job);$('make-status').textContent=(s.stage||s.status)+' · '+Math.round((s.progress||0)*100)+'%';$('make-progress').style.width=Math.max(2,(s.progress||0)*100)+'%';
   (s.clips||[]).forEach(c=>{if(shown.has(c.file))return;shown.add(c.file);const d=document.createElement('div');d.className='mk';
    if(c.error){d.textContent='Failed: '+c.error.slice(0,120);}else{const vid=document.createElement('video');vid.src='/media/'+c.file;vid.controls=true;vid.preload='metadata';const t=document.createElement('b');t.textContent=c.title;const m=document.createElement('small');m.textContent=Math.round(c.start)+'–'+Math.round(c.end)+'s · score '+c.score+(c.hook?' · "'+c.hook+'"':'');const a=document.createElement('a');a.href='/media/'+c.file;a.download='apclip-'+c.file+'.mp4';a.textContent='Download MP4';const rs=document.createElement('small');rs.textContent=c.reason||'';const vb=document.createElement('div');vb.className='viral';const ax=c.axes||{};const fmt=v=>v==null?'–':v;vb.title='Viral score is a heuristic: loudness, shouting, what is said, on-screen action and a local AI read. Your star ratings tune it.';vb.innerHTML='<b>🔥 Viral '+(c.viral??'–')+'</b><span>Energy '+fmt(ax.energy)+'</span><span>Action '+fmt(ax.action)+'</span><span>Words '+fmt(ax.words)+'</span><span>AI '+fmt(ax.ai)+'</span>';const stars=document.createElement('div');stars.className='stars';stars.title='Rate this clip: it teaches NeonClipping what a good clip is';
    for(let n=1;n<=5;n++){const sb=document.createElement('button');sb.textContent='★';sb.onclick=async()=>{try{const r=await request('/feedback',{file:c.file,rating:n});[...stars.children].forEach((x,i)=>x.classList.toggle('on',i<n));fb.textContent='Thanks! Learning from '+r.ratings+' rating'+(r.ratings===1?'':'s')+(r.fitted?' · '+(r.insight[0]||''):' (needs 8 to start adapting)');}catch(e){fb.textContent=e.message;}};stars.append(sb);}
    const fb=document.createElement('small');fb.className='fb';fb.textContent='Rate this clip ↑';const edit=document.createElement('button');edit.textContent='Edit clip';edit.onclick=()=>openSavedClip(c.file).catch(e=>status(e.message));const ctools=document.createElement('div');ctools.style.cssText='display:flex;flex-wrap:wrap;gap:4px;margin:6px 0;';
     const ofBtn=document.createElement('button');ofBtn.className='secondary';ofBtn.style.cssText='font-size:11px;padding:3px 7px;';ofBtn.textContent='📂 Open Folder';ofBtn.onclick=()=>request('/open_folder/'+c.file);
     const cpBtn=(prop,txt)=>{const btn=document.createElement('button');btn.className='chip';btn.style.cssText='font-size:10px;padding:3px 6px;';btn.textContent=txt;btn.onclick=async()=>{try{const d=await request('/social/'+c.file);await navigator.clipboard.writeText(d[prop]||'');const o=btn.textContent;btn.textContent='✓ Copied!';setTimeout(()=>btn.textContent=o,1200);}catch(e){}};return btn;};
     ctools.append(ofBtn,cpBtn('title','📋 Title'),cpBtn('instagram_caption','📋 IG'),cpBtn('youtube_caption','📋 Shorts'),cpBtn('hashtags','📋 Tags'));
     d.append(vid,t,vb,m,rs,a,ctools,edit,stars,fb);}
    $('make-grid').append(d);});
   if(s.status==='error')throw Error(s.error);if(s.status==='done'){$('make-status').textContent='Done · '+(s.clips||[]).length+' clips in '+s.elapsed_seconds+'s · also in My clips ('+(s.engine||'')+')';if(!$('make-results').querySelector('.star-ask')){const q=document.createElement('div');q.className='star-ask';q.innerHTML='⚡ <b>AP CLIP STUDIO</b> by <b>Aman Patel</b>. Follow <a href="https://www.instagram.com/aman_patel7722/" target="_blank" rel="noopener">@aman_patel7722</a> on Instagram &amp; subscribe to <a href="https://www.youtube.com/@APGTAGaming" target="_blank" rel="noopener">@APGTAGaming</a> on YouTube!';$('make-results').append(q);}break;}
   await sleep(1000);}}catch(e){$('make-status').textContent=e.message;}finally{b.disabled=false;}};

const PRESETS={tl:{cam:{x:0,y:0,w:.24,h:.32},game:{x:.24,y:0,w:.76,h:1}},tr:{cam:{x:.76,y:0,w:.24,h:.32},game:{x:0,y:0,w:.76,h:1}},
 bl:{cam:{x:0,y:.68,w:.24,h:.32},game:{x:.24,y:0,w:.76,h:1}},br:{cam:{x:.76,y:.68,w:.24,h:.32},game:{x:0,y:0,w:.76,h:1}},bc:{cam:{x:.37,y:.68,w:.26,h:.32},game:{x:0,y:0,w:1,h:.68}}};
let preset=null;
function applyPreset(k,save=true){preset=k;document.querySelectorAll('[data-preset]').forEach(b=>b.classList.toggle('on',b.dataset.preset===k));
 if(k==='none'){$('preset-note').textContent='Blurred full frame, no separate facecam.';document.querySelector('[data-layout=blur]')?.click();}
 else{rectEdited=true;rect={cam:{...PRESETS[k].cam},game:{...PRESETS[k].game}};$('preset-note').textContent='Preset set. Fine-tune by drawing in step 03 if your cam sits a bit differently.';document.querySelector('[data-layout=stack]')?.click();}
 if(save)try{localStorage.setItem('neonclipping-preset',k);}catch(e){}}
document.querySelectorAll('[data-preset]').forEach(b=>b.onclick=()=>applyPreset(b.dataset.preset));
try{const k=localStorage.getItem('neonclipping-preset');if(k)applyPreset(k,false);}catch(e){}

// Make clips uses what the user set up: preset or drawn boxes -> that layout; else the layout they clicked; else blurred full frame.
function makeLayout(){return (layoutClicked||rectEdited)?layout:'blur';}

async function loadNativeLayouts(){
 const entries=await request('/layouts?top='+Number($('top').value)/100);
 layoutSpecs=Object.fromEntries(entries.map(x=>[x.id,x]));
 for(const host of [$('layouts'),$('edit-layouts')].filter(Boolean)){host.replaceChildren();
 for(const entry of entries){const button=document.createElement('button');button.className='choice';button.dataset.layout=entry.id;
 const icon=document.createElement('span');icon.className='mini native-layout-mini';icon.setAttribute('aria-hidden','true');
 if(entry.mode==='blur'){const backdrop=document.createElement('i');backdrop.className='layout-backdrop';const inset=document.createElement('i');inset.className='layout-inset';icon.append(backdrop,inset);}
 else for(const layer of entry.layers){const shape=document.createElement('i');shape.className='layout-'+layer.source+(layer.circle?' layout-circle':'');Object.assign(shape.style,{left:(layer.x/1080*100)+'%',top:(layer.y/1920*100)+'%',width:(layer.w/1080*100)+'%',height:(layer.h/1920*100)+'%'});icon.append(shape);}
 const name=document.createElement('b');name.textContent=entry.name;const desc=document.createElement('small');desc.textContent=entry.description;
 button.append(icon,name,desc);button.onclick=()=>{layoutClicked=true;setLayout(entry.id);};host.append(button);}}
 setLayout(layout);
}
function drawNativeLayout(source){
 const spec=layoutSpecs[layout];if(!spec)return;
 if(spec.mode==='blur'){pc.save();pc.filter='blur(16px)';cover(source,{x:0,y:0,w:1,h:1},-15,-15,570,990);pc.restore();const ratio=Math.min(540/sourceW,960/sourceH),w=sourceW*ratio,h=sourceH*ratio;pc.drawImage(source,0,0,sourceW,sourceH,(540-w)/2,(960-h)/2,w,h);}
 else{pc.fillStyle='#000';pc.fillRect(0,0,540,960);for(const layer of spec.layers){pc.save();if(layer.circle){pc.beginPath();pc.arc((layer.x+layer.w/2)/2,(layer.y+layer.h/2)/2,Math.min(layer.w,layer.h)/4,0,Math.PI*2);pc.clip();}cover(source,layer.source==='full'?{x:0,y:0,w:1,h:1}:rect[layer.source],layer.x/2,layer.y/2,layer.w/2,layer.h/2);pc.restore();}}
 if($('safe-zones')?.checked){pc.save();pc.fillStyle='#ff4ba52b';pc.fillRect(0,0,540,48);pc.fillRect(0,840,540,120);pc.fillRect(470,250,70,590);pc.fillStyle='#fff';pc.font='14px sans-serif';pc.fillText('Platform controls — preview only',12,927);pc.restore();}
}
$('top').addEventListener('input',()=>loadNativeLayouts().catch(e=>status(e.message)));
loadNativeLayouts().catch(e=>status(e.message));

async function openSavedClip(file){
 const saved=await request('/clips/'+file+'/edit'),s=saved.settings;
 document.querySelector('[data-view=editor]').click();
 setSource(saved.source,Number(s.start));setRange(s.start,s.end);rect={cam:{...s.cam},game:{...s.game}};rectEdited=true;layoutClicked=true;
 $('top').value=Math.round((s.top||.32)*100);$('edit-top').value=$('top').value;await loadNativeLayouts();setLayout(s.layout||'stack');
 style=s.caption_style||'gta';document.querySelectorAll('[data-style]').forEach(b=>b.classList.toggle('active',b.dataset.style===style));
 $('language').value=s.language||'';$('captions').checked=s.captions!==false;$('caption-y').value=s.caption_y||1450;
 $('hook').value=s.hook||'';$('clip-title').value=s.title||'';$('post-caption').value=s.post_caption||'';
 words=s.words||[];wordRange=signature();renderWords();editingClip=file;$('saved-edit').hidden=false;
 status('Saved clip loaded. Change framing or captions; saved source and words are reused.');
}
async function applySavedEdit(scope){
 if(!editingClip)throw Error('Open Edit clip from My clips first.');
 const settings=exportSettings(id,Number($('start').value),Number($('end').value));
 const changes={};for(const k of ['layout','top','cam','game','caption_style','caption_y','captions','hook','title','post_caption'])changes[k]=settings[k];
 const body={file:editingClip,scope,changes};const edited=collectWords();if(edited!==null)body.words=edited;
 $('apply-one').disabled=true;$('apply-video').disabled=true;
 try{const {job,clips}=await request('/clips/reedit',body);status('Updating '+clips+' saved clip(s) — no download, AI picking or transcription.');
 for(;;){const result=await request('/status/'+job);status(result.stage||result.status);if(result.status==='error')throw Error(result.error);if(result.status==='done'){if(result.clips?.length){const changed=result.clips.find(c=>c.previous===editingClip)||result.clips[0];editingClip=changed.file;showDownload({file:changed.file,srt:changed.srt});}await refreshLibrary();status(clips+' clip(s) updated in '+result.elapsed_seconds+'s. Source, moments and subtitles reused.');break;}await sleep(500);}}
 finally{$('apply-one').disabled=false;$('apply-video').disabled=false;}
}
$('apply-one').onclick=()=>applySavedEdit('one').catch(e=>status(e.message));
$('apply-video').onclick=()=>applySavedEdit('video').catch(e=>status(e.message));

$('edit-top').addEventListener('input',()=>{$('top').value=$('edit-top').value;loadNativeLayouts().catch(e=>status(e.message));});

// Credits modal
$('show-credits')?.addEventListener('click', ()=>$('credits-dialog')?.showModal());
$('credits-close')?.addEventListener('click', ()=>$('credits-dialog')?.close());

// ---- Live clipping (record + chat spikes + backdated clips)
let liveId=null,liveTimer=null;const liveShown=new Set();
function liveStars(d,file){const stars=document.createElement('div');stars.className='stars';const fb=document.createElement('small');fb.className='fb';fb.textContent='Rate this clip ↑';
 for(let n=1;n<=5;n++){const sb=document.createElement('button');sb.textContent='★';sb.onclick=async()=>{try{const r=await request('/feedback',{file,rating:n});[...stars.children].forEach((x,i)=>x.classList.toggle('on',i<n));fb.textContent='Thanks! Learning from '+r.ratings+' rating'+(r.ratings===1?'':'s');}catch(e){fb.textContent=e.message;}};stars.append(sb);}
 d.append(stars,fb);}
function liveCard(c){const d=document.createElement('div');d.className='mk';
 if(c.error){d.textContent='Clip failed: '+c.error;return d;}
 const vid=document.createElement('video');vid.src='/media/'+c.file;vid.controls=true;vid.preload='metadata';
 const t=document.createElement('b');t.textContent=c.title;
 const ax=c.axes||{},f=v=>v==null?'–':v;const vb=document.createElement('div');vb.className='viral';vb.innerHTML='<b>🔥 Viral '+(c.viral??'–')+'</b><span>Chat '+f(ax.chat)+'</span><span>Words '+f(ax.words)+'</span><span>AI '+f(ax.ai)+'</span>';
 const m=document.createElement('small');m.textContent=(c.why||'')+(c.hook?' · "'+c.hook+'"':'');
 const a=document.createElement('a');a.href='/media/'+c.file;a.download='apclip-live-'+c.file+'.mp4';a.textContent='Download MP4';
 d.append(vid,t,vb,m,a);liveStars(d,c.file);return d;}
function liveStatus(s){const mm=String(Math.floor((s.elapsed||0)/60)).padStart(2,'0')+':'+String((s.elapsed||0)%60).padStart(2,'0');
 if(s.status==='error')return '⚠ '+(s.error||'Could not start');
 if(s.status==='starting')return s.stage;
 if(s.status==='recording')return '● Recording '+mm+' · chat '+s.chat_now+' msgs/10 s (normal '+s.baseline+') · chat '+s.chat+' · spikes '+s.spikes+' · clips '+s.clips.length+(s.pending?' · cutting '+s.pending+'…':'');
 return s.stage+' · clips '+s.clips.length;}
async function livePoll(){if(!liveId)return;try{const s=await request('/live/'+liveId);$('live-stats').textContent=liveStatus(s);
 s.clips.forEach((c,i)=>{if(liveShown.has(i))return;liveShown.add(i);$('live-grid').prepend(liveCard(c));});
 if(['stopped','ended','error'].includes(s.status)){clearInterval(liveTimer);liveTimer=null;$('live-start').disabled=false;}}catch(e){$('live-stats').textContent=e.message;clearInterval(liveTimer);$('live-start').disabled=false;}}
$('live-start').onclick=async()=>{const url=$('live-url').value.trim();if(!url){$('live-stats').textContent='Paste a Twitch or YouTube Live link first.';$('live-box').hidden=false;return;}
 $('live-start').disabled=true;$('live-box').hidden=false;$('live-grid').replaceChildren();liveShown.clear();$('live-stats').textContent='Starting the recorder…';
 try{const r=await request('/live/start',{url,layout:makeLayout(),cam:rect.cam,game:rect.game,top:Number($('top').value)/100,caption_style:style,language:$('language').value});liveId=r.live;liveTimer=setInterval(livePoll,2000);livePoll();}
 catch(e){$('live-stats').textContent='⚠ '+e.message;$('live-start').disabled=false;if(/already running/.test(e.message)){try{const r=await request('/live-active');if(r.live){liveId=r.live;$('live-start').disabled=true;liveTimer=setInterval(livePoll,2000);livePoll();}}catch(_){}}}};
$('live-now').onclick=async()=>{if(!liveId)return;try{await request('/live/'+liveId+'/clip-now',{});$('live-stats').textContent='Cutting the last 30 s…';}catch(e){$('live-stats').textContent='⚠ '+e.message;}};
$('live-stop').onclick=async()=>{if(!liveId)return;try{await request('/live/'+liveId+'/stop',{});}catch(e){}livePoll();};

// Re-attach to a live session that is already running (after a page reload) so Stop always works.
(async()=>{try{const r=await request('/live-active');if(r.live){liveId=r.live;$('live-box').hidden=false;$('live-start').disabled=true;liveTimer=setInterval(livePoll,2000);livePoll();}}catch(e){}})();

// --- INSTAGRAM META OAUTH MODAL LOGIC ---
let igPollTimer = null;

async function checkInstagramStatus(){
  try{
    const s = await request('/api/auth/instagram/status');
    if($('ig-redirect-url-input')) $('ig-redirect-url-input').value = s.redirect_uri;
    if($('meta-app-id') && !$('meta-app-id').value) $('meta-app-id').value = s.raw_app_id || '2110719139810281';
    if($('meta-config-id') && !$('meta-config-id').value) $('meta-config-id').value = s.config_id || '2639984666421492';
    
    const banner = $('ig-status-banner');
    const dot = $('ig-status-dot');
    const text = $('ig-status-text');
    const disBtn = $('ig-disconnect-btn');
    const launchBtn = $('ig-launch-login-btn');
    const navBtn = $('btn-ig-oauth');

    if(s.connected){
      if(banner){ banner.className = 'ig-status-banner connected'; }
      if(dot){ dot.className = 'status-dot connected'; }
      if(text){ text.textContent = '✅ Connected as @' + (s.username || 'aman_patel7722') + ' · Token: ' + (s.expires_label || 'Never (SUAT)'); }
      if(disBtn) disBtn.style.display = 'block';
      if(launchBtn) launchBtn.textContent = '🔄 Re-connect / Switch Account';
      if(navBtn) navBtn.textContent = '🟢 @' + (s.username || 'aman_patel7722');
    } else {
      if(banner){ banner.className = 'ig-status-banner disconnected'; }
      if(dot){ dot.className = 'status-dot disconnected'; }
      if(text){ text.textContent = s.configured ? 'Instagram: Ready to connect' : 'Instagram: Enter Meta App ID & Secret below'; }
      if(disBtn) disBtn.style.display = 'none';
      if(launchBtn) launchBtn.textContent = '🚀 Connect with Meta Unified Login';
      if(navBtn) navBtn.textContent = '📸 Connect Instagram';
    }
  }catch(e){}
}

if($('btn-ig-oauth')){
  $('btn-ig-oauth').onclick = () => {
    $('ig-oauth-dialog').showModal();
    checkInstagramStatus();
    if(igPollTimer) clearInterval(igPollTimer);
    igPollTimer = setInterval(checkInstagramStatus, 2500);
  };
}

if($('ig-oauth-close')){
  $('ig-oauth-close').onclick = () => {
    $('ig-oauth-dialog').close();
    if(igPollTimer) clearInterval(igPollTimer);
  };
}

if($('ig-copy-url-btn')){
  $('ig-copy-url-btn').onclick = async () => {
    const input = $('ig-redirect-url-input');
    await navigator.clipboard.writeText(input.value);
    const orig = $('ig-copy-url-btn').textContent;
    $('ig-copy-url-btn').textContent = '✓ Copied!';
    setTimeout(() => $('ig-copy-url-btn').textContent = orig, 1500);
  };
}

if($('meta-save-config-btn')){
  $('meta-save-config-btn').onclick = async () => {
    const appId = $('meta-app-id').value.trim();
    const configId = $('meta-config-id')?.value.trim() || '2639984666421492';
    const appSecret = $('meta-app-secret').value.trim();
    try{
      await request('/api/auth/instagram/config', {app_id: appId, config_id: configId, app_secret: appSecret});
      $('meta-app-secret').value = '';
      if($('meta-config-saved-hint')) $('meta-config-saved-hint').textContent = '✓ Saved securely server-side!';
      setTimeout(() => { if($('meta-config-saved-hint')) $('meta-config-saved-hint').textContent = ''; }, 3000);
      checkInstagramStatus();
    }catch(e){
      alert(e.message);
    }
  };
}

if($('ig-launch-login-btn')){
  $('ig-launch-login-btn').onclick = async () => {
    try{
      const res = await request('/api/auth/instagram/login_url');
      if(res && res.auth_url){
        window.open(res.auth_url, '_blank', 'width=650,height=750');
      }
    }catch(e){
      alert('Could not start login: ' + e.message + '\n\nMake sure you have saved your Meta App ID and App Secret.');
    }
  };
}

if($('ig-disconnect-btn')){
  $('ig-disconnect-btn').onclick = async () => {
    if(confirm('Disconnect Instagram account?')){
      try{
        await request('/api/auth/instagram/disconnect', {});
        checkInstagramStatus();
      }catch(e){
        alert(e.message);
      }
    }
  };
}

// Initial status check
checkInstagramStatus();

// ==========================================
// Avatar Face Symbol Adjuster
// ==========================================
const avatarDialog = $('avatar-dialog');
const avatarDialogClose = $('avatar-dialog-close');
const btnAdjustAvatar = $('btn-adjust-avatar');
const avatarPreview = $('avatar-live-preview');
const zoomSlider = $('avatar-zoom-slider');
const zoomVal = $('avatar-zoom-val');
const xSlider = $('avatar-x-slider');
const xVal = $('avatar-x-val');
const ySlider = $('avatar-y-slider');
const yVal = $('avatar-y-val');
const resetAvatarBtn = $('avatar-reset-btn');
const saveAvatarBtn = $('avatar-save-btn');

let avatarDebounceTimer = null;

function updateAvatarPreview() {
  if (!avatarPreview) return;
  const zoom = zoomSlider ? zoomSlider.value : 1.0;
  const panX = xSlider ? xSlider.value : 0;
  const panY = ySlider ? ySlider.value : 0;

  if (zoomVal) zoomVal.textContent = parseFloat(zoom).toFixed(2) + 'x';
  if (xVal) xVal.textContent = panX + 'px';
  if (yVal) yVal.textContent = panY + 'px';

  if (avatarDebounceTimer) clearTimeout(avatarDebounceTimer);
  avatarDebounceTimer = setTimeout(() => {
    avatarPreview.src = `/api/avatar/preview?zoom=${zoom}&pan_x=${panX}&pan_y=${panY}&t=${Date.now()}`;
  }, 100);
}

if (btnAdjustAvatar && avatarDialog) {
  btnAdjustAvatar.onclick = async () => {
    try {
      avatarDialog.showModal();
      const res = await fetch('/api/avatar/config');
      if (res.ok) {
        const cfg = await res.json();
        if (zoomSlider) zoomSlider.value = cfg.zoom || 1.0;
        if (xSlider) xSlider.value = cfg.pan_x || 0;
        if (ySlider) ySlider.value = cfg.pan_y || 0;
        updateAvatarPreview();
      }
    } catch (e) {
      console.warn('Failed to load avatar config', e);
    }
  };
}

if (avatarDialogClose && avatarDialog) {
  avatarDialogClose.onclick = () => avatarDialog.close();
}

if (zoomSlider) zoomSlider.oninput = updateAvatarPreview;
if (xSlider) xSlider.oninput = updateAvatarPreview;
if (ySlider) ySlider.oninput = updateAvatarPreview;

if (resetAvatarBtn) {
  resetAvatarBtn.onclick = () => {
    if (zoomSlider) zoomSlider.value = 1.0;
    if (xSlider) xSlider.value = 0;
    if (ySlider) ySlider.value = 0;
    updateAvatarPreview();
  };
}

if (saveAvatarBtn) {
  saveAvatarBtn.onclick = async () => {
    const orig = saveAvatarBtn.textContent;
    saveAvatarBtn.textContent = '⏳ Saving...';
    try {
      const zoom = parseFloat(zoomSlider ? zoomSlider.value : 1.0);
      const panX = parseInt(xSlider ? xSlider.value : 0);
      const panY = parseInt(ySlider ? ySlider.value : 0);

      const res = await fetch('/api/avatar/config', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({zoom: zoom, pan_x: panX, pan_y: panY})
      });

      if (res.ok) {
        saveAvatarBtn.textContent = '✓ Saved & Applied!';
        setTimeout(() => {
          saveAvatarBtn.textContent = orig;
          avatarDialog.close();
        }, 600);
      } else {
        alert('Failed to save avatar settings');
        saveAvatarBtn.textContent = orig;
      }
    } catch (e) {
      alert('Error saving avatar settings: ' + e.message);
      saveAvatarBtn.textContent = orig;
    }
  };
}

// ==========================================
// YouTube Shorts Upload & Bulk Scheduling
// ==========================================

function openYouTubeUploadModal(p, clip) {
  const dlg = $('yt-upload-dialog');
  if (!dlg) return;
  
  if ($('yt-upload-clip-name')) {
    $('yt-upload-clip-name').textContent = (clip.clip_name || clip.id) + ' (' + (p.name || p.id) + ')';
  }
  if ($('yt-upload-title')) {
    $('yt-upload-title').value = clip.title || (clip.clip_name + ' #shorts');
  }
  if ($('yt-upload-desc')) {
    $('yt-upload-desc').value = clip.youtube_caption || '';
  }
  if ($('yt-upload-tags')) {
    $('yt-upload-tags').value = clip.hashtags || '#shorts #apgtagaming #apclipstudio #amanpatel #viral';
  }
  if ($('yt-upload-privacy')) {
    $('yt-upload-privacy').value = 'private';
  }
  const resBox = $('yt-upload-result-box');
  if (resBox) resBox.style.display = 'none';

  // Dry-run button
  if ($('yt-dryrun-btn')) {
    $('yt-dryrun-btn').onclick = async () => {
      $('yt-dryrun-btn').textContent = '⏳ Verifying...';
      try {
        const res = await request('/api/youtube/upload', {
          project_id: p.id,
          clip_id: clip.id,
          privacy_status: $('yt-upload-privacy').value,
          dry_run: true
        });
        resBox.style.display = 'block';
        resBox.style.color = '#00f0ff';
        resBox.innerHTML = `✅ <b>Dry-Run Passed! Ready for Upload:</b><br>
          • Video Size: <b>${res.size_mb} MB</b><br>
          • Target Channel: <b>${res.channel}</b><br>
          • Privacy Mode: <b>${res.privacy_status.toUpperCase()}</b><br>
          • Shorts Title: <i>${res.metadata.title}</i>`;
      } catch(e) {
        resBox.style.display = 'block';
        resBox.style.color = '#ff4b72';
        resBox.innerHTML = `❌ <b>Verification Failed:</b> ${e.message}`;
      } finally {
        $('yt-dryrun-btn').textContent = '🧪 Verify & Test Dry-Run';
      }
    };
  }

  // Confirm Upload button
  if ($('yt-confirm-upload-btn')) {
    $('yt-confirm-upload-btn').onclick = async () => {
      const priv = $('yt-upload-privacy').value;
      if (!confirm(`Upload "${clip.clip_name || clip.id}" to YouTube as ${priv.toUpperCase()}?\n\nThis will publish the video file to your connected YouTube channel.`)) {
        return;
      }
      $('yt-confirm-upload-btn').disabled = true;
      $('yt-confirm-upload-btn').textContent = '⏳ Uploading to YouTube...';
      try {
        const res = await request('/api/youtube/upload', {
          project_id: p.id,
          clip_id: clip.id,
          privacy_status: priv,
          dry_run: false
        });
        resBox.style.display = 'block';
        resBox.style.color = '#00ff88';
        resBox.innerHTML = `🎉 <b>Upload Successful!</b><br>
          • Video ID: <code>${res.video_id}</code><br>
          • Privacy: <b>${res.privacy_status}</b><br>
          • Link: <a href="${res.video_url}" target="_blank" style="color:#00f0ff;text-decoration:underline;">${res.video_url}</a>`;
        clip.youtube_video_id = res.video_id;
        clip.youtube_url = res.video_url;
        clip.upload_status = (clip.upload_status === 'ig') ? 'both' : 'shorts';
        renderProjectClips(p);
      } catch(e) {
        resBox.style.display = 'block';
        resBox.style.color = '#ff4b72';
        resBox.innerHTML = `❌ <b>Upload Failed:</b> ${e.message}`;
      } finally {
        $('yt-confirm-upload-btn').disabled = false;
        $('yt-confirm-upload-btn').textContent = '🚀 Upload to YouTube';
      }
    };
  }

  if (typeof dlg.showModal === 'function') {
    try { dlg.showModal(); } catch(e) { dlg.setAttribute('open', ''); }
  } else {
    dlg.setAttribute('open', '');
  }
  dlg.style.display = 'block';
}

let currentBulkPlan = null;

async function openYouTubeBulkModal(p) {
  const dlg = $('yt-bulk-dialog');
  if (!dlg) return;
  const timetable = $('yt-bulk-timetable');
  const resBox = $('yt-bulk-result-box');
  if (resBox) resBox.style.display = 'none';
  if (timetable) timetable.innerHTML = '<div style="color:var(--muted);padding:10px;">Loading clips and calculating timetable...</div>';

  const allClips = p.clips || [];

  // Function to get selected clip IDs
  const getSelectedIds = () => {
    const checked = timetable.querySelectorAll('.bulk-clip-check:checked');
    if (!checked.length) return [];
    return Array.from(checked).map(cb => cb.dataset.id);
  };

  const calculate = async () => {
    try {
      const selectedIds = getSelectedIds();
      const interval = parseFloat($('yt-bulk-interval')?.value || '1.0');
      
      const res = await request('/api/youtube/bulk_schedule', {
        project_id: p.id,
        clip_ids: selectedIds.length ? selectedIds : undefined,
        interval_hours: interval,
        dry_run: true
      });
      currentBulkPlan = res;
      
      if (!res.plan || res.plan.length === 0) {
        timetable.innerHTML = '<div style="color:var(--muted);padding:10px;text-align:center;">All clips in this project are already uploaded or scheduled!</div>';
        return;
      }

      timetable.innerHTML = res.plan.map((item, idx) => `
        <div style="display:flex;justify-content:space-between;align-items:center;padding:8px 10px;border-bottom:1px solid var(--line);gap:10px;">
          <div style="display:flex;align-items:center;gap:10px;">
            <input type="checkbox" class="bulk-clip-check" data-id="${item.clip_id}" checked style="cursor:pointer;width:16px;height:16px;">
            <div>
              <b style="color:#fff;">${item.clip_name}</b>
              <div style="color:var(--muted);font-size:11px;">${item.title}</div>
            </div>
          </div>
          <div style="text-align:right;">
            <span style="color:#00f0ff;font-weight:700;">Slot #${idx + 1}</span>
            <div style="color:#ff4b72;font-size:11px;">${new Date(item.scheduled_time_utc).toLocaleString()}</div>
          </div>
        </div>
      `).join('');

      // Wire checkboxes to recalculate slot times when selection changes
      timetable.querySelectorAll('.bulk-clip-check').forEach(cb => {
        cb.onchange = () => {
          // Recompute timetable for remaining selected
          recalculateSlots();
        };
      });
    } catch(e) {
      if (timetable) timetable.innerHTML = `<div style="color:#ff4b72;padding:10px;">Error calculating timetable: ${e.message}</div>`;
    }
  };

  const recalculateSlots = () => {
    const checked = Array.from(timetable.querySelectorAll('.bulk-clip-check'));
    let activeSlot = 0;
    const intervalHours = parseFloat($('yt-bulk-interval')?.value || '1.0');
    const baseTime = Date.now() + 15 * 60 * 1000;

    checked.forEach((cb) => {
      const row = cb.closest('div[style*="display:flex"]');
      const slotLabel = row.querySelector('span[style*="font-weight:700"]');
      const timeLabel = row.querySelector('div[style*="font-size:11px"]:last-child');
      
      if (cb.checked) {
        activeSlot++;
        const slotTime = new Date(baseTime + (activeSlot - 1) * intervalHours * 3600 * 1000);
        if (slotLabel) slotLabel.textContent = `Slot #${activeSlot}`;
        if (timeLabel) timeLabel.textContent = slotTime.toLocaleString();
        row.style.opacity = '1';
      } else {
        if (slotLabel) slotLabel.textContent = 'Excluded';
        if (timeLabel) timeLabel.textContent = '—';
        row.style.opacity = '0.45';
      }
    });
  };

  if ($('yt-bulk-select-all')) {
    $('yt-bulk-select-all').onclick = () => {
      timetable.querySelectorAll('.bulk-clip-check').forEach(cb => cb.checked = true);
      recalculateSlots();
    };
  }

  if ($('yt-bulk-deselect-all')) {
    $('yt-bulk-deselect-all').onclick = () => {
      timetable.querySelectorAll('.bulk-clip-check').forEach(cb => cb.checked = false);
      recalculateSlots();
    };
  }

  if ($('yt-bulk-preview-btn')) $('yt-bulk-preview-btn').onclick = calculate;
  if ($('yt-bulk-interval')) $('yt-bulk-interval').onchange = calculate;

  if ($('yt-bulk-dialog-close')) {
    $('yt-bulk-dialog-close').onclick = () => {
      if (typeof dlg.close === 'function') dlg.close();
      else dlg.removeAttribute('open');
      dlg.style.display = 'none';
    };
  }

  if ($('yt-bulk-dryrun-btn')) {
    $('yt-bulk-dryrun-btn').onclick = async () => {
      const selected = getSelectedIds();
      if (!selected.length) {
        alert('Please select at least one clip to schedule.');
        return;
      }
      const interval = parseFloat($('yt-bulk-interval')?.value || '1.0');
      try {
        const res = await request('/api/youtube/bulk_schedule', {
          project_id: p.id,
          clip_ids: selected,
          interval_hours: interval,
          dry_run: true
        });
        if (resBox) {
          resBox.style.display = 'block';
          resBox.style.color = '#00f0ff';
          resBox.innerHTML = `✅ <b>Verified ${res.count} selected clips scheduled at ${interval}-hour intervals.</b> Ready for scheduling!`;
        }
      } catch(e) {
        if (resBox) {
          resBox.style.display = 'block';
          resBox.style.color = '#ff4b72';
          resBox.innerHTML = `❌ Verification failed: ${e.message}`;
        }
      }
    };
  }

  if ($('yt-bulk-confirm-btn')) {
    $('yt-bulk-confirm-btn').onclick = async () => {
      const selected = getSelectedIds();
      if (!selected.length) {
        alert('Please select at least one clip to schedule.');
        return;
      }
      const interval = parseFloat($('yt-bulk-interval')?.value || '1.0');
      if (!confirm(`Schedule ${selected.length} Shorts to YouTube at ${interval}-hour intervals?\n\nEach Short will be uploaded as Private and set to publish automatically at its designated slot.`)) {
        return;
      }
      $('yt-bulk-confirm-btn').disabled = true;
      $('yt-bulk-confirm-btn').textContent = '⏳ Scheduling Shorts...';
      try {
        const res = await request('/api/youtube/bulk_schedule', {
          project_id: p.id,
          clip_ids: selected,
          interval_hours: interval,
          dry_run: false
        });
        if (resBox) {
          resBox.style.display = 'block';
          const successCount = res.success_count || res.count || 0;
          const failedCount = res.failed_count || 0;
          if (failedCount === 0) {
            resBox.style.color = '#00ff88';
            resBox.innerHTML = `🎉 <b>Successfully scheduled all ${successCount} Shorts!</b> Each clip has been uploaded as Private with automated 1-hour interval publishing slots.`;
          } else {
            resBox.style.color = '#ffaa00';
            resBox.innerHTML = `⚠️ <b>Scheduled ${successCount} Shorts (${failedCount} failed).</b> Check details in project.`;
          }
        }
        await openProject(p.id);
      } catch(e) {
        if (resBox) {
          resBox.style.display = 'block';
          resBox.style.color = '#ff4b72';
          resBox.innerHTML = `❌ <b>Bulk Scheduling Failed:</b> ${e.message}`;
        }
      } finally {
        $('yt-bulk-confirm-btn').disabled = false;
        $('yt-bulk-confirm-btn').textContent = '📅 Schedule Selected Shorts';
      }
    };
  }

  if (typeof dlg.showModal === 'function') {
    try { dlg.showModal(); } catch(e) { dlg.setAttribute('open', ''); }
  } else {
    dlg.setAttribute('open', '');
  }
  dlg.style.display = 'block';
  calculate();
}

// ==========================================
// Real Dual Upload Modal (YouTube + Instagram)
// ==========================================
let currentBothClip = null;

async function openBothUploadModal(p, clip) {
  const dlg = $('both-upload-dialog');
  if (!dlg) return;
  currentBothClip = clip;

  if ($('both-upload-clip-name')) {
    $('both-upload-clip-name').textContent = `📁 ${clip.clip_name || clip.id} — "${clip.subtitle || clip.title || ''}"`;
  }

  const resBox = $('both-upload-result-box');
  if (resBox) resBox.style.display = 'none';

  const ytBadge = $('both-yt-badge');
  const ytStatus = $('both-yt-status');
  const igBadge = $('both-ig-badge');
  const igStatus = $('both-ig-status');
  const confirmBtn = $('both-upload-confirm-btn');

  if (clip.youtube_video_id) {
    if (ytBadge) { ytBadge.className = 'upload-badge badge-both'; ytBadge.textContent = 'Already Uploaded'; }
    if (ytStatus) ytStatus.textContent = `Video ID: ${clip.youtube_video_id}`;
  } else {
    if (ytBadge) { ytBadge.className = 'upload-badge badge-ready'; ytBadge.textContent = 'Ready'; }
    if (ytStatus) ytStatus.textContent = 'Upload as Private Short to @APGTAGaming';
  }

  if (clip.upload_status === 'ig' || clip.upload_status === 'both') {
    if (igBadge) { igBadge.className = 'upload-badge badge-ig'; igBadge.textContent = 'Already Uploaded'; }
    if (igStatus) igStatus.textContent = 'Reel posted to Instagram';
  } else {
    if (igBadge) { igBadge.className = 'upload-badge badge-ready'; igBadge.textContent = 'Pending Check'; }
    if (igStatus) igStatus.textContent = 'Will verify Instagram connection';
  }

  if (confirmBtn) {
    confirmBtn.disabled = false;
    confirmBtn.textContent = '🚀 Upload to Both Now';
  }

  const closeDlg = () => {
    if (typeof dlg.close === 'function') dlg.close();
    else dlg.removeAttribute('open');
    dlg.style.display = 'none';
  };

  if ($('both-upload-close')) $('both-upload-close').onclick = closeDlg;
  if ($('both-upload-cancel-btn')) $('both-upload-cancel-btn').onclick = closeDlg;

  if (confirmBtn) {
    confirmBtn.onclick = async () => {
      confirmBtn.disabled = true;
      confirmBtn.textContent = '⏳ Executing Dual Upload...';
      if (resBox) {
        resBox.style.display = 'block';
        resBox.style.background = '#130b20';
        resBox.style.color = '#00f0ff';
        resBox.innerHTML = '⏳ <b>Step 1: Uploading to YouTube Shorts...</b>';
      }

      try {
        const res = await request('/api/clips/' + clip.id + '/upload_both', {
          project_id: p.id,
          privacy_status: 'private',
          force: false
        });

        // Update Step 1 YouTube UI
        if (res.youtube && res.youtube.ok) {
          if (ytBadge) { ytBadge.className = 'upload-badge badge-both'; ytBadge.textContent = '✓ Uploaded'; }
          if (ytStatus) ytStatus.textContent = `Uploaded! Video ID: ${res.youtube.video_id || clip.youtube_video_id}`;
        } else {
          if (ytBadge) { ytBadge.className = 'upload-badge badge-failed'; ytBadge.textContent = '❌ Failed'; }
          if (ytStatus) ytStatus.textContent = res.youtube?.error || 'YouTube upload error';
        }

        // Update Step 2 Instagram UI
        if (res.instagram && res.instagram.ok) {
          if (igBadge) { igBadge.className = 'upload-badge badge-both'; igBadge.textContent = '✓ Uploaded'; }
          if (igStatus) igStatus.textContent = 'Instagram upload completed';
        } else {
          if (igBadge) { igBadge.className = 'upload-badge badge-failed'; igBadge.textContent = '⚠️ Not Connected'; }
          if (igStatus) igStatus.textContent = res.instagram?.error || 'Instagram not connected';
        }

        // Update result box & clip status
        clip.upload_status = res.status;
        if (res.youtube?.video_id) {
          clip.youtube_video_id = res.youtube.video_id;
          clip.youtube_url = res.youtube.video_url;
        }

        if (resBox) {
          if (res.status === 'both') {
            resBox.style.color = '#00ff88';
            resBox.innerHTML = '🎉 <b>Success! Uploaded to both YouTube and Instagram!</b>';
          } else if (res.status === 'shorts') {
            resBox.style.color = '#00f0ff';
            resBox.innerHTML = `✅ <b>YouTube Shorts Uploaded!</b><br><span style="color:var(--muted);font-size:11px;">Instagram: ${res.instagram?.error || 'Not connected'}. Status updated to: "▶️ Uploaded to Shorts".</span>`;
          } else if (res.status === 'ig') {
            resBox.style.color = '#ff4ba5';
            resBox.innerHTML = `✅ <b>Instagram Reel Uploaded!</b><br><span style="color:var(--muted);font-size:11px;">YouTube: ${res.youtube?.error || 'Not uploaded'}. Status updated to: "📸 Uploaded to IG".</span>`;
          } else {
            resBox.style.color = '#ff4b72';
            resBox.innerHTML = `❌ <b>Upload failed:</b> ${res.summary}`;
          }
        }

        renderProjectClips(p);
      } catch(e) {
        if (resBox) {
          resBox.style.display = 'block';
          resBox.style.color = '#ff4b72';
          resBox.innerHTML = `❌ <b>Dual Upload Failed:</b> ${e.message}`;
        }
      } finally {
        confirmBtn.disabled = false;
        confirmBtn.textContent = '🚀 Done';
      }
    };
  }

  if (typeof dlg.showModal === 'function') {
    try { dlg.showModal(); } catch(e) { dlg.setAttribute('open', ''); }
  } else {
    dlg.setAttribute('open', '');
  }
  dlg.style.display = 'block';
}

// ==========================================
// YouTube OAuth Connection UI
// ==========================================
let ytPollTimer = null;

async function checkYouTubeStatus() {
  try {
    const s = await request('/api/auth/youtube/status');
    const banner = $('yt-status-banner');
    const dot = $('yt-status-dot');
    const text = $('yt-status-text');
    const card = $('yt-channel-card');
    const thumb = $('yt-channel-thumb');
    const title = $('yt-channel-title');
    const handle = $('yt-channel-handle');
    const stats = $('yt-channel-stats');
    const disBtn = $('yt-disconnect-btn');
    const launchBtn = $('yt-launch-login-btn');
    const navBtn = $('btn-yt-oauth');

    if ($('yt-project-id')) $('yt-project-id').textContent = s.project_id || 'ap-clip-studio-youtube1';
    if ($('yt-client-id')) $('yt-client-id').textContent = s.client_id_prefix || '322398034081...';

    if (s.connected && s.channel) {
      if (banner) banner.className = 'ig-status-banner connected';
      if (dot) dot.className = 'status-dot connected';
      if (text) text.textContent = '✅ Connected to YouTube';
      if (card) card.style.display = 'flex';
      if (thumb && s.channel.thumbnail) thumb.src = s.channel.thumbnail;
      if (title) title.textContent = s.channel.title || 'YouTube Channel';
      if (handle) handle.textContent = s.channel.custom_url || s.channel.channel_id;
      if (stats) stats.textContent = `${Number(s.channel.subscriber_count || 0).toLocaleString()} subscribers · ${s.channel.video_count || 0} videos`;
      if (disBtn) disBtn.style.display = 'block';
      if (launchBtn) launchBtn.textContent = '🔄 Reconnect / Switch Channel';
      if (navBtn) navBtn.textContent = '▶️ ' + (s.channel.custom_url || s.channel.title || 'Connected');
    } else if (s.connected) {
      if (banner) banner.className = 'ig-status-banner connected';
      if (dot) dot.className = 'status-dot connected';
      if (text) text.textContent = '✅ Connected (Fetching channel profile...)';
      if (disBtn) disBtn.style.display = 'block';
      if (navBtn) navBtn.textContent = '▶️ Connected';
    } else {
      if (banner) banner.className = 'ig-status-banner disconnected';
      if (dot) dot.className = 'status-dot disconnected';
      if (text) text.textContent = 'YouTube: Not Connected';
      if (card) card.style.display = 'none';
      if (disBtn) disBtn.style.display = 'none';
      if (launchBtn) launchBtn.textContent = '🚀 Connect YouTube Channel';
      if (navBtn) navBtn.textContent = '▶️ Connect YouTube';
    }
  } catch(e) {}
}

window.openYouTubeOAuthDialog = function() {
  const dlg = $('yt-oauth-dialog');
  if (dlg) {
    if (typeof dlg.showModal === 'function') {
      try { dlg.showModal(); } catch(e) { dlg.setAttribute('open', ''); }
    } else {
      dlg.setAttribute('open', '');
    }
    dlg.style.display = 'block';
    checkYouTubeStatus();
    if (ytPollTimer) clearInterval(ytPollTimer);
    ytPollTimer = setInterval(checkYouTubeStatus, 2500);
  }
};

if ($('btn-yt-oauth')) {
  $('btn-yt-oauth').onclick = window.openYouTubeOAuthDialog;
}

if ($('yt-oauth-close')) {
  $('yt-oauth-close').onclick = () => {
    const dlg = $('yt-oauth-dialog');
    if (dlg) {
      if (typeof dlg.close === 'function') dlg.close();
      dlg.removeAttribute('open');
      dlg.style.display = 'none';
    }
    if (ytPollTimer) clearInterval(ytPollTimer);
  };
}

if ($('yt-launch-login-btn')) {
  $('yt-launch-login-btn').onclick = () => {
    if (ytPollTimer) clearInterval(ytPollTimer);
    ytPollTimer = setInterval(checkYouTubeStatus, 2000);
  };
}

if ($('yt-exchange-code-btn')) {
  $('yt-exchange-code-btn').onclick = async () => {
    const code = $('yt-auth-code-input').value.trim();
    if (!code) {
      alert('Please paste the authorization code from Google.');
      return;
    }
    try {
      $('yt-exchange-code-btn').textContent = '⏳ Exchanging...';
      const res = await request('/api/auth/youtube/exchange', { code: code });
      alert('Connected to channel: ' + (res.channel?.title || 'Success'));
      $('yt-auth-code-input').value = '';
      checkYouTubeStatus();
    } catch(e) {
      alert('Exchange failed: ' + e.message);
    } finally {
      $('yt-exchange-code-btn').textContent = 'Exchange Code';
    }
  };
}

if ($('yt-disconnect-btn')) {
  $('yt-disconnect-btn').onclick = async () => {
    if (confirm('Disconnect YouTube account?')) {
      try {
        await request('/api/auth/youtube/disconnect', {});
        checkYouTubeStatus();
      } catch(e) {
        alert(e.message);
      }
    }
  };
}

if ($('yt-upload-dialog-close')) {
  $('yt-upload-dialog-close').onclick = () => {
    const dlg = $('yt-upload-dialog');
    if (dlg) {
      if (typeof dlg.close === 'function') dlg.close();
      dlg.removeAttribute('open');
      dlg.style.display = 'none';
    }
  };
}

if ($('yt-bulk-dialog-close')) {
  $('yt-bulk-dialog-close').onclick = () => {
    const dlg = $('yt-bulk-dialog');
    if (dlg) {
      if (typeof dlg.close === 'function') dlg.close();
      dlg.removeAttribute('open');
      dlg.style.display = 'none';
    }
  };
}

// Initial YouTube status check
checkYouTubeStatus();


