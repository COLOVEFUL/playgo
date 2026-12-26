// 所有选择只影响本页展示，刷新即复位。
const $ = id => document.getElementById(id);
const pages=['study','quiet','pair','home','library','play','setup','quiz','answer','preview','trial'];
let en=params.get('lang')==='en', scene='study', n=44, cursor=43, side=2, step=0, hints=true, split='played';
const example=Number(params.get('move'));
if(sample.tasks[example]){n=example;cursor=n-1;side=n%2?1:2}
let choice, source='study', route='top', noticeTimer, radius=19, clock=0, pvp=false;
let trialBase=43, activeTrial, showAll=false, parked=true, focusPoint=180;
let under='hints', pendingTrial;
const t=(zh,eng)=>en?eng:zh;
const stone=c=>'<i class="stone c'+c+'" aria-hidden="true"></i>';
const who=c=>c===1?t('黑','Black'):t('白','White');
const color=i=>i%2?1:2;
const move=i=>t(who(color(i))+'第 '+i+' 手',who(color(i))+' '+i);
const num=v=>Math.abs(v).toFixed(1);
const sign=v=>(+num(v)===0?'':v<0?'−':'+')+num(v);
const rate=(v,c)=>((c===1?v:1-v)*100).toFixed(1)+'%';
const swing=(a,b,c)=>(b-a)*(c===1?100:-100);
const unit=()=>t(' 目',' pts');
const delta=v=>'<b class="'+(v<-.049?'loss':v>.049?'gain':'')+'">'+sign(v)+'</b>';
const caption=(s,cls='')=>'<p class="small '+cls+'">'+s+'</p>';
const meta=()=>t('KataGo B10　每局面 160 次','KataGo B10　160 visits per position');
const pickList=()=>sample.picks[side];
function item(i){
  const before=sample.pos[i-1],after=sample.pos[i],best=before.slice(3),c=color(i);
  const actual=sample.moves[i-1][0], top=before[2];
  const loss=top===actual?0:Math.max(0,(best[1]-after[1])*(c===1?1:-1));
  return {i,before,after,c,actual,top,best,loss,delta:swing(before[0],after[0],c),q:sample.tasks[i]};
}
function btn(action,content,cls='',title='',disabled=false){
  return '<button type="button" class="'+cls+'" data-do="'+action+'"'+(title?' aria-label="'+title+'" title="'+title+'"':'')+(disabled?' disabled':'')+'>'+content+'</button>';
}
const ib=(action,pic,title,disabled=false)=>btn(action,icon(pic),'sq',title,disabled);
const tab=(action,text,on)=>btn(action,text,on?'active':'').replace('<button ','<button aria-pressed="'+on+'" ');
function note(text) {
  const box=$('notice');
  box.textContent=text;
  clearTimeout(noticeTimer);
  noticeTimer=setTimeout(()=>box.textContent='',3300);
}
function goto(page){
  scene=page;
  if(location.hash.slice(1)!==page)history.replaceState(null,'','#'+page);
  render(true);
}
function exercise(i,mode='quiz'){
  n=i;
  choice=undefined;
  step=0;
  split='played';
  route='top';
  focusPoint=180;
  if(!pickList().includes(i))side=color(i);
  goto(mode);
}
function beginTrial(base,point){
  if(!parked){
    pendingTrial={base,point};
    dialog(t('试下前先保存对局','Save the game before trying a move'),
      '<p>'+t('19 路双人对弈已下 43 手，仍在计时。保存成功后双方停表，试下使用独立棋盘。','Your 19 × 19 game is running at move 43. Saving pauses both clocks. Trials use a separate board.')+'</p>'+
      '<div class="actions">'+btn('play',t('回到对局','Return to game'),'sub')+
      btn('close',t('取消','Cancel'),'sub')+btn('saveTrial',t('保存并试下','Save and try'),'primary')+'</div>');
    $('sheet').querySelector('[data-do="play"]').focus();
    return;
  }
  trialBase=base;
  activeTrial=point;
  focusPoint=180;
  goto('trial');
}
function goReview(k=cursor) {
  cursor=Math.max(0,Math.min(60,k));
  if(sample.tasks[cursor+1] && n!==cursor+1){choice=undefined;n=cursor+1}
  if(scene!=='study')goto('study');
  else render();
}
function header() {
  const on=['study','quiet','pair','answer','quiz','preview','trial'].includes(scene);
  const live=['setup','play'].includes(scene);
  const text=on?t('练习者  对  对手','Player vs Opponent'):scene==='play'?t('双人对弈','Local game'):t('本机棋谱','Local records');
  const brand='<img class="seal" src="../../../frontend/src/brand/ifgo.svg" alt="如弈"><span class="word">IfGo</span>';
  $('mast').innerHTML=btn('home',brand,'brand',t('回到棋桌','Home'))+
    '<nav class="tabs">'+tab('home',t('棋桌','Home'),scene==='home')+tab('play',t('对局','Play'),live)+
    tab('review',t('复盘','Review'),on)+tab('library',t('棋谱库','Library'),scene==='library')+'</nav>'+
    '<div class="player-names">'+(on?stone(1):'')+text+(on?stone(2):'')+'</div>'+
    '<div class="bar-end">'+(on||scene==='play'?'<span class="muted rule">'+t('19 路　贴 7.5 目','19 × 19　Komi 7.5')+'</span>':'')+
    btn('kit',icon('board')+'<span>'+t('棋具','Board style')+'</span>','plain kit-link',t('棋盘、棋子与 AI 标记','Board, stones and AI marks'))+
    btn('lang',en?'中':'EN','plain lang',t('English','简体中文'))+'</div>';
}
function deck() {
  const alt=scene==='quiet'?'quiet':scene==='pair'?'pair':'study';
  $('deck').innerHTML='<div class="edition"><b>IfGo 2.0</b><span>'+t('离线提案','Offline study')+'</span></div>'+
    '<div class="concepts">'+
    tab('a','<b>A</b> '+t('沉浸棋桌','Focus'),alt==='quiet')+
    tab('b','<b>B</b> '+t('单盘研习','Study'),alt==='study')+
    tab('c','<b>C</b> '+t('双盘对照','Compare'),alt==='pair')+'</div>'+
    '<div class="tools">'+btn('current',icon('eye')+'<span>'+t('看现版','Current UI')+'</span>','plain',t('看现版截图','Current screenshots'))+
    btn('about',icon('book')+'<span>'+t('设计说明','Design notes')+'</span>','plain',t('设计说明','Design notes'))+'</div>';
}
function frame(left,mid,right,kind='') {
  return '<div class="workspace '+kind+'"><aside class="side left">'+left+'</aside><div class="middle">'+mid+
    '</div><aside class="side right">'+right+'</aside></div>';
}
function arrows(id,i,max,desc){
  return '<div class="arrows">'+ib(id+'-0','first',t('起点','First'),!i)+
    ib(id+'-'+(i-1),'left',t('上一步','Previous'),!i)+'<b>'+desc+'</b>'+
    ib(id+'-'+(i+1),'right',t('下一步','Next'),i>=max)+ib(id+'-'+max,'last',t('末尾','Last'),i>=max)+'</div>';
}
function graph(){
  const y=i=>101-sample.pos[i][0]*94;
  const pts=sample.pos.map((v,i)=>[i*5,y(i).toFixed(2)].join(',')).join(' ');
  const markers=pickList().map(i=>dot(i*5,y(i),3.8,'#B34D41')).join('');
  const fill='<linearGradient id="shade" x2="0" y2="1"><stop stop-color="#3397a5" stop-opacity=".28"/><stop offset="1" stop-color="#3397a5" stop-opacity=".02"/></linearGradient>';
  return `<div class="graph">
    <div class="line"><h3>${t('黑方胜率','Black win rate')}</h3><b class="number">${rate(sample.pos[cursor][0],1)}</b></div>
    <div class="plot"><svg viewBox="0 0 300 108" preserveAspectRatio="none" aria-hidden="true">
      <defs>${fill}</defs>
      <path d="M0 7H300M0 101H300" stroke="currentColor" opacity=".12"/>
      <path d="M0 54H300" stroke="currentColor" opacity=".27" stroke-dasharray="3 3"/>
      <polygon points="0,101 ${pts} 300,101" fill="url(#shade)"/>
      <polyline points="${pts}" fill="none" stroke="currentColor" stroke-width="2.25" stroke-linejoin="round"/>
      <path d="M${cursor*5} 1v106" stroke="#142d38" stroke-width="1.4"/>
      ${markers}${dot(cursor*5,y(cursor),5,'#142d38')}${dot(cursor*5,y(cursor),2.4,'white')}
    </svg><input id="seek" type="range" min="0" max="60" value="${cursor}" aria-label="${t('跳到原谱手数','Go to move')}"></div>
    ${arrows('go',cursor,60,cursor+' <span>/ 60</span>')}
  </div>`;
}
function keyRows() {
  const choices=showAll?sample.all.filter(i=>!side||side===color(i)):pickList();
  const label=showAll?t('精选','Picks'):t('全部','All');
  return `<section class="keys">
    <div class="line"><h3>${t('关键手','Key moves')}</h3><div class="seg">${[1,2,0].map(s=>tab('side-'+s,s?who(s):t('双方','Both'),side===s)).join('')}</div>
    ${btn('all',label,'link')}</div>
    <div class="krow legend"><span>${t('手数','Move')}</span><span>${t('变化 / 百分点','Δ pp')}</span><span>${t('较一选','vs best')}</span><span></span></div>
    <div class="rows">${choices.map(i=>{
      const r=item(i);
      return btn('task-'+i,'<strong>'+stone(r.c)+i+'</strong>'+delta(r.delta)+'<b>'+num(r.loss)+unit()+'</b><span class="verb">'+(r.q?t('重下','Retry'):t('回看','View'))+'</span>',
      'krow '+(cursor+1===i?'now':''),move(i)+' '+(r.q?t('重下','Retry'):t('回看','View')));
    }).join('')}</div>
  </section>`;
}
function currentMove(){
  if(!cursor)return '<div class="last"><h3>'+t('开局','Starting position')+'</h3></div>';
  const r=item(cursor);
  const grade=r.actual===r.top?t('命中一选','Top pick'):t('较一选少 ','Loss ')+num(r.loss)+unit();
  return '<section class="last"><div class="line"><h3>'+t('已落子','Last move')+'</h3><strong>'+stone(r.c)+move(cursor)+'　'+nameOf(r.actual)+'</strong></div>'+
    caption(t(who(r.c)+'胜率 ','Win rate ')+delta(r.delta)+t(' 个百分点',' pp')+'　'+grade)+'</section>';
}
function reviewLeft(){
  const i=cursor+1, c=color(i);
  const r=i<=60?item(i):null;
  const quick=r?.q, active=quick&&hints;
  const turn=r?'<h1>'+stone(c)+move(i)+'</h1>':'<h1>'+t('原谱结束','End of game')+'</h1>';
  let body='';
  if(active) {
    const base=quick.analysis[0];
    const candidates=quick.hints.map(([wr,lead,pv],idx)=>{
      const loss=Math.max(0,(quick.hints[0][1]-lead)*(c===1?1:-1));
      const letter='ABCDE'[idx];
      return btn('hint-'+idx,badge(letter,idx?'hint':'first',strength(quick.hints,idx,c),pv[0][0]===r.actual)+'<b>'+nameOf(pv[0][0])+'</b><span>'+rate(wr,c)+'</span>'+delta(swing(base,wr,c))+'<span>'+(idx?num(loss):t('一选','Best'))+'</span>','hrow',t('只读预览 ','Preview ')+letter);
    }).join('');
    body=`<div class="hints">
      <div class="line"><strong>${t('AI 推荐','AI moves')}</strong>${btn('toggle',t('收起','Hide'),'link')}</div>
      ${caption(t('当前快搜 80 次　','Quick search · 80 visits　')+who(c)+t('胜率 ',' ')+rate(base,c))}
      <div class="hrow legend"><span></span><span>${t('落点','Point')}</span><span>${t('胜率','Win')}</span><span>${t('变化','Δ pp')}</span><span>${t('损目','Loss')}</span></div>
      ${candidates}
      ${caption(t('点候选行，只读预览应手','Select a row to preview the line'),'explain')}
    </div>
    <div class="actual"><div class="line"><strong>${t('原谱实战','Played')}</strong><span class="small">${t('整谱 160 次','Full · 160 visits')}</span></div>
    ${btn('actual',badge(t('实','P'),'played')+'<b>'+nameOf(r.actual)+'</b><span>'+rate(r.after[0],c)+'</span>'+delta(r.delta)+'<span>'+num(r.loss)+'</span>','hrow',t('只读预览实战线','Preview played line'))}
    ${caption(t('整谱一选 ','Full review best: ')+ '<b>'+nameOf(r.top)+'</b>'+t('，实战比它少 ',' · played lost ')+num(r.loss)+unit())}
    ${caption(t('胜率变化与落子前比，单位为百分点。','Win-rate change in percentage points.'))}</div>`;
  } else if(r){
    body='<div class="calm">'+bowl(c)+caption(quick?t('推荐已收起','Suggestions hidden'):t('本手可回放，快搜只收录六道样题。','Replay available. Six positions have quick analysis.'))+
      (quick?btn('toggle',t('展开 AI 推荐','Show AI moves'),'sub'):btn('go-43',t('回到白 44 前','Before White 44'),'sub'))+'</div>';
  } else body='<div class="calm">'+bowl(2)+btn('go-0',t('从头回放','Start replay'),'sub')+'</div>';
  return `<div class="turn">${caption(t('下一手','To play'))}${turn}</div>${body}
    <div class="take">${quick?btn('trial',icon('edit')+t('从这里试下','Try a variation'),'sub fill')+caption(t('点棋盘空点也可开始试下','An empty point also starts a trial')):''}</div>`;
}
function study(){
  const r=cursor<60?item(cursor+1):null;
  const marks=r?.q&&hints?hintMarks(r.q.hints,r.actual,r.c):[];
  const context='<div class="arrows">'+ib('go-'+(cursor-1),'left',t('上一手','Previous'),!cursor)+
    '<b>'+cursor+' <span>/ 60</span></b>'+ib('go-'+(cursor+1),'right',t('下一手','Next'),cursor===60)+'</div>';
  const nav='<div class="mobile-quick"><div class="line">'+context+(r?.q?btn('task-'+(cursor+1),t('重下','Retry ')+move(cursor+1),'primary'):'')+'</div>'+
    '<div class="seg">'+tab('under-hints',t('候选','Moves'),under==='hints')+tab('under-keys',t('关键手','Key moves'),under==='keys')+
    tab('under-graph',t('曲线','Graph'),under==='graph')+(r?.q?btn('trial',t('空点试下','Try point')):'')+'</div></div>';
  const rhs=currentMove()+graph()+keyRows()+'<div class="status">'+caption(t('整谱已完成','Full review ready')+'　'+meta())+ib('recalc','retry',t('重算说明','Reanalysis details'))+'</div>';
  return frame(reviewLeft(),board(cursor,{marks,action:r?.q?'trial':'',alt:t('原谱已下 '+cursor+' 手','Record at '+cursor)+(r?.q?t('，选空点试下',', choose a point for trial play'):'')})+nav,rhs,'study under-'+under);
}

function nextPick(){return pickList().find(p=>p>n)}
function titleBlock(kicker,title,sub=''){
  return '<div class="intro">'+caption(kicker)+'<h1>'+title+'</h1>'+(sub?caption(sub):'')+'</div>';
}
function question(){
  const r=item(n);
  const pile='<div class="ceremony">'+bowl(r.c)+titleBlock(t('已下 '+(n-1)+' 手','After move '+(n-1)),stone(r.c)+move(n),t('请在棋盘落子','Choose a point'))+'</div>';
  const row=pickList().map(i=>tab('quiz-'+i,stone(color(i))+i,i===n)).join('');
  const right=`<div class="invite">
    <h2>${t('你会下在哪里？','Where would you play?')}</h2>
    ${caption(t('在这里落子只算一次练习，原谱不变。','Play a practice move. The game record stays intact.'))}
    <div class="actions">${btn('pass',t('停一手','Pass'),'sub')}${btn('reveal',icon('eye')+t('看对照','Reveal'),'primary')}</div>
    <div class="quizsteps"><div class="line">${t('精选关键手','Key moves')}</div><div class="seg">${row}</div></div>
    ${btn('back-n',icon('back')+t('回原谱第 '+n+' 手','Back to move '+n),'link')}
  </div>`;
  return frame(pile,board(n-1,{action:'guess',alt:move(n)+t('，请落子',' — choose a point')}),right,'question');
}
function resultTable(r){
  const cell=(tag,pt,x,loss)=>'<div class="resultline"><span>'+tag+'</span><b>'+nameOf(pt)+'</b>'+
    (x?delta(swing(r.before[0],x[0],r.c)):'<span>—</span>')+'<span>'+loss+'</span></div>';
  const you=choice!==undefined;
  const same=choice===r.top||choice===r.actual;
  return '<div class="result">'+caption(who(r.c)+t('方落子前胜率 ',' before ')+rate(r.before[0],r.c))+
    '<div class="resultline legend"><span></span><span>'+t('落点','Point')+'</span><span>'+t('变化','Δ pp')+'</span><span>'+t('较一选','vs best')+'</span></div>'+
    cell(t('实战','Game'),r.actual,r.after,num(r.loss)+unit())+
    (you?cell(t('我','Me'),choice,same?(choice===r.top?r.best:r.after):null,choice===r.top?t('命中','Match'):choice===r.actual?num(r.loss)+unit():t('未评分','Unrated')):'')+
    cell(t('一选','Best'),r.top,r.best,'0.0'+unit())+
    caption(t('变化为落子方胜率与落子前之差，单位为百分点。','Change in win rate for the player, in percentage points.'))+
    (you&&!same?caption(t('离线样本没有这个选点的估值。','No estimate for your move in this sample.')):'')+'</div>';
}
function answer(){
  const r=item(n);
  const left=titleBlock(t('重下对照','Practice result'),stone(r.c)+move(n),t('整谱分析　','Full review · ')+meta())+
    '<div class="impact">'+t('实战比一选预计少','Estimated loss vs best')+
    '<strong>'+num(r.loss)+'<small>'+unit()+'</small></strong></div>'+
    '<div class="routes">'+
    btn('pv-played',badge(t('实','P'),'played')+t('实战线','Played')+'　'+nameOf(r.actual)+icon('right'),'sub fill')+
    btn('pv-top',badge(t('荐','B'),'top')+t('一选线','Best')+'　'+nameOf(r.top)+icon('right'),'sub fill')+
    btn('dual',icon('pair')+t('双盘同步看','Compare lines'),'primary fill')+'</div>';
  const marks=[[r.actual,t('实','P'),'played'],[r.top,t('荐','B'),'top']];
  if(choice!=null && choice!==r.actual && choice!==r.top)marks.push([choice,t('我','M'),'mine']);
  const right='<div class="summary"><h2>'+t('这手差在哪里','Compare moves')+'</h2>'+resultTable(r)+
    '<div class="actions">'+btn('new-try',t('再试一次','Try again'),'sub')+
    btn('next',t('下一题','Next task'),'primary','',!nextPick())+'</div>'+
    btn('back-n',icon('back')+t('回原谱第 '+n+' 手','Back to move '+n),'link')+'</div>';
  return frame(left,board(n-1,{marks,alt:t('实战与一选落点','Played and best moves')}),right,'answer');
}
function lineInfo(){
  const r=item(n),quick=typeof route==='number';
  const played=route==='played';
  const path=quick?r.q.hints[route][2]:r.q[route];
  const title=quick?t('快搜候选 ','Quick move ')+'ABCDE'[route]:played?t('实战线','Played line'):t('一选线','Best line');
  return {path,title,quick,label:quick?'ABCDE'[route]:played?t('实','P'):t('荐','B')};
}
function preview(){
  const {title,path,quick,label}=lineInfo();
  const left=titleBlock(t('只读推演','Read-only preview'),title+'　'+nameOf(path[0][0]),move(n))+
    '<div class="impact">'+t('AI 应手','AI replies')+'<strong>'+step+'<small> / '+(path.length-1)+'</small></strong></div>'+
    caption(quick?t('快搜主线，最多展示已返回的应手。','Available quick-search replies only.'):t('从标记点开始，后续均为 AI 推演。','From the marked point, all replies are AI variations.'))+
    btn('exit',icon('back')+t('退出预览','Exit preview'),'sub fill');
  const right='<div class="variation"><h2>'+t('应手顺序','Continuation')+'</h2><div class="replygrid">'+path.map(([pt],idx)=>
    btn('step-'+idx,'<span>'+(idx||label)+'</span>'+stone(color(n+idx))+nameOf(pt),idx===step?'active':'')).join('')+
    '</div>'+arrows('step',step,path.length-1,t('第 '+step+' 步','Step '+step))+'</div>';
  return frame(left,board(n-1,{line:path.slice(0,step+1),label,alt:title}),right,'preview');
}
function pair(){
  const r=item(n);
  const box=(key,point,before)=>{
    const real=key==='played';
    const title=real?t('实战','Played'):t('一选','Best');
    const path=r.q[key];
    return '<section class="duo '+key+(split===key?' showing':'')+'"><div class="line"><h2>'+badge(real?t('实','P'):t('荐','B'),real?'played':'top')+
      title+'　'+nameOf(point)+'</h2><span class="small">'+who(r.c)+t('胜率 ',' ')+rate(before[0],r.c)+'　'+delta(swing(r.before[0],before[0],r.c))+t(' 个百分点',' pp')+'</span></div>'+
      board(n-1,{line:path.slice(0,step+1),label:real?t('实','P'):t('荐','B'),alt:title})+'</section>';
  };
  return `<div class="twin">
    <div class="pair-head">
      <h3>${stone(r.c)+move(n)}</h3><span>${t('实战比一选预计少 ','Estimated loss ')}<b>${num(r.loss)+unit()}</b></span>
      ${btn('show-result',icon('back')+t('回单盘','Single board'),'link')}
    </div>
    <div class="seg pair-toggle">${tab('split-played',t('实战 ','Played ')+nameOf(r.actual),split==='played')}${tab('split-top',t('一选 ','Best ')+nameOf(r.top),split==='top')}</div>
    <div class="pair-space">${box('played',r.actual,r.after)}${box('top',r.top,r.best)}</div>
    <div class="duo-controls">${caption(t('首手之后为 AI 推演','AI replies after move one'))}
      ${arrows('step',step,10,t('应手 ','Reply ')+step+' / 10')}
      ${caption(t('首手估值固定　B10 / 160 次','Initial estimates · B10 / 160'))}</div>
  </div>`;
}
function trial(){
  const c=color(trialBase+1);
  const left=titleBlock(t('不限时试下','Untimed trial'),stone(c)+t('原谱 '+trialBase+' 后','After '+trialBase),t('练习者 对 对手','Player vs Opponent'))+
    caption(t('试下与正式棋分开。这个离线稿演示第一手和返回路径。','Trial play is separate. The demo covers the first move and return.'))+
    btn('resume-record',icon('back')+t('回原谱第 '+trialBase+' 手','Back to move '+trialBase),'primary fill');
  const right='<div class="invite">'+bowl(c)+'<h2>'+(activeTrial===undefined?t('选一个空点','Select a point'):move(trialBase+1)+'　'+nameOf(activeTrial))+'</h2>'+
    btn('clear',icon('back')+t('撤回试下','Undo trial'),'sub','',activeTrial===undefined)+'</div>';
  const marks=activeTrial!==undefined?[[activeTrial,t('试','T'),'mine']]:[];
  return frame(left,board(trialBase,{action:'place',marks,alt:t('试下示意','Trial preview')}),right,'trial');
}

function home(){
  const prompt=parked?t('已暂离，双方停表','Paused, clocks stopped'):t('对局计时中','Clocks running');
  const resume=parked?t('继续对局','Resume game'):t('回到对局','Return to game');
  return `<div class="home">
    <section class="paused">
      <div class="home-copy">${caption(icon(parked?'pause':'time')+prompt)}
        <h1>${t('轮白棋落子','White to play')}</h1>
        <p>${t('双人对弈，19 路，已下 43 手。','Two players, 19 × 19, 43 moves.')}</p>
        ${caption(parked?t('保存于 12 月 21 日 15:18','Saved Dec 21, 15:18'):t('黑 18:42　白 16:08　示例时间','Black 18:42　White 16:08　Sample'))}
        ${btn('play',icon('play')+resume,'primary resume')}
      </div><div class="still">${bowl(2)}</div>
    </section>
    <section class="research">
      <div class="line"><h2>${t('继续研究','Resume study')}</h2>${btn('library',t('棋谱库','Library')+icon('right'),'link')}</div>
      ${btn('review','<span class="mini">'+board(43,{tiny:true,alt:t('样谱','Sample')})+'</span><span><b>'+t('练习者 对 对手','Player vs Opponent')+'</b><small>'+t('19 路　上次看到第 43 / 60 手','19 × 19　Move 43 of 60')+'</small></span><strong>'+t('复盘','Review')+icon('right')+'</strong>','filecard')}
      <h3>${t('这份棋谱的试下','Trials from this record')}</h3>
      ${[43,35].map((i,j)=>btn('branch-'+i,'<span>'+icon('edit')+(j?t('上一次','Previous'):t('最近一次','Latest'))+'</span><span>'+t('从第 '+i+' 手后','After '+i)+'　'+nameOf(sample.moves[i-1][0])+'</span>'+icon('right'),'branch')).join('')}
    </section>
    <section class="newgame"><h2>${t('另开一局','Start a game')}</h2>${btn('setup-ai',icon('ai')+t('人机对弈','Play AI'),'sub')}${btn('setup-pvp',icon('people')+t('双人对弈','Two players'),'sub')}
      ${btn('import',icon('upload')+t('导入棋谱','Import record'),'link')}
    </section>
    <div class="home-foot">${caption(t('本地样例　KataGo B10 轻量版','Local sample　KataGo B10'))}${btn('engine',t('引擎设置','Engine settings'),'link')}</div>
  </div>`;
}
function library(){
  return `<div class="library">
    <div class="line"><h1>${t('本地棋谱','Game records')}</h1>${btn('import',icon('upload')+t('导入棋谱','Import record'),'primary')}</div>
    ${caption(t('最近查看　1 份棋谱','Last viewed　1 game'))}
    <div class="recordrow">
      <div class="mini">${board(43,{tiny:true,alt:t('上次查看局面','Last position')})}</div>
      <div><h2>${stone(1)+t('练习者','Player')+stone(2)+t('对手','Opponent')}</h2>${caption(t('2026 年 12 月 19 日　19 路　60 手　结果未记','Dec 19, 2026　19 × 19　60 moves　No result'))}
        ${caption(t('已分析　上次看到第 43 手','Analyzed　Last viewed at 43'))}</div>
      <div class="actions">${btn('go-0',t('从头看','From start'),'sub')}${btn('go-43',t('继续复盘','Continue'),'primary')}</div>
    </div></div>`;
}
function previewGrid(){
  return board(0,{size:radius,alt:radius+' × '+radius});
}
function setup(){
  const time=[t('30 分钟','30 min'),t('快棋','Blitz'),t('长考','Long'),t('不限时','Free')];
  const sub=[t('读秒 60 秒 × 3','60 s × 3'),t('5 分钟，读秒 30 秒 × 3','5 min, 30 s × 3'),t('60 分钟，读秒 60 秒 × 5','60 min, 60 s × 5'),t('双方不计时','No clocks')];
  return `<div class="setup"><div class="setup-copy">
    <h1>${pvp?t('双人对弈','Two players'):t('人机对弈','Play AI')}</h1>
    ${btn('small',icon('time')+t('9 路不限时','9 × 9 untimed'),'link')}
    <h3>${t('路数','Board size')}</h3><div class="seg">${[9,13,19].map(i=>tab('size-'+i,t(i+' 路',i+' × '+i),i===radius)).join('')}</div>
    <h3>${t('用时','Clock')}</h3><div class="seg">${time.map((s,i)=>tab('clock-'+i,s,i===clock)).join('')}</div>${caption(sub[clock])}
    <div class="line">${caption((pvp?t('同屏轮流落子','Pass and play'):t('我执黑　快速练习约 10 级','I play Black　Quick · ~10k'))+t('　贴 7.5 目','　Komi 7.5'))}${btn('advanced',t('更多设置','Details'),'link')}</div>
    <div class="actions">${btn('home',t('取消','Cancel'),'sub')}${btn('guard',t('开始对局','Start game'),'primary')}</div>
  </div>${previewGrid()}</div>`;
}
function play(){
  const player=(c,clockValue)=>{
    const current=c===2;
    return '<div class="player '+(current?'running':'')+'">'+bowl(c)+'<h2>'+stone(c)+who(c)+(current?t('棋落子',' to play'):t('方',''))+'</h2>'+
      '<b class="clock">'+clockValue+'</b>'+caption(t('读秒 60 秒 × 3　提子 0','60 s × 3　Captures 0'))+'</div>';
  };
  const left=player(1,'18:42')+'<div class="playtools">'+btn('history',icon('tray')+t('最近着手','Recent moves'),'plain')+btn('playtools',icon('focus')+t('分析工具','Analysis'),'plain')+'</div>';
  const right=player(2,'16:08')+'<div class="playtools">'+btn('pause',icon('pause')+t('保存并暂离','Save & pause'),'primary')+btn('menu',t('回棋桌，继续计时','Home, keep clocks running'),'plain')+'</div>';
  return frame(left,board(43,{alt:t('对局第 43 手后','Game after move 43')}),right,'playing')+
    '<div class="playbar">'+caption(t('第 44 手　示例时钟','Move 44　Sample clocks'))+btn('demo',icon('back')+t('悔棋','Undo'),'sub')+btn('demo',t('停一手','Pass'),'sub')+btn('score',t('点目','Score'),'sub')+btn('resign',icon('flag')+t('认输','Resign'),'plain danger')+'</div>';
}
function render(reset=false){
  $('notice').textContent='';
  document.documentElement.lang=en?'en':'zh-CN';
  document.body.dataset.scene=scene;
  document.body.className=scene==='quiet'?'night':scene==='pair'?'violet':'day';
  header();
  deck();
  const active=document.activeElement?.dataset.do;
  $('scene').innerHTML=({home,study,quiet:question,pair,library,play,setup,quiz:question,answer,preview,trial})[scene]();
  if(reset)$('scene').scrollTop=0;
  else if(active)document.querySelector('#scene [data-do="'+active+'"]')?.focus({preventScroll:true});
}

const originals={
  busy:['多入口首页','Home'],setup:['开局','Setup'],play:['实战','Play'],records:['棋谱库','Library'],
  review:['关闭推荐','Hints off'],'review-ai':['开启推荐','Hints on'],practice:['重下','Retry'],compare:['揭晓','Reveal'],'rv-390':['窄屏','Narrow']
};
function dialog(title,content,wide=false){
  const d=$('sheet');
  d.className=wide?'wide':'';
  d.innerHTML='<div class="sheet-head"><h2 id="topic">'+title+'</h2>'+ib('close','close',t('关闭','Close'))+'</div>'+content;
  d.setAttribute('aria-labelledby','topic');
  if(!d.open)d.showModal();
  d.scrollTop=0;
  d.querySelector('button').focus();
}
function old(id){
  const row=Object.keys(originals).map(k=>tab('old-'+k,originals[k][+en],k===id)).join('');
  dialog(t('现版截图','Current UI'),'<div class="oldtabs">'+row+'</div><img src="current/'+id+'.jpg" alt="'+originals[id][+en]+'">'+
    caption(t('隔离实例，样谱 60 手。1366 × 768，窄屏为 390 × 844。按 Esc 返回设计稿。','Isolated app · 60-move sample · 1366 × 768 or 390 × 844 · Esc to return.')),true);
}
function explain(){
  dialog(t('为什么从白 44 开始','Why White 44?'),`<div class="notes">
    <p>${t('这手白棋落在 S14。胜率只下降了 2.8 个百分点，但和整谱一选 Q18 相比，预计少了 6.3 目。它值得重下，却容易在黑方胜率曲线上被忽略。','White played S14. Its win rate dropped by just 2.8 percentage points, yet the estimated loss against Q18 is 6.3 points. The graph alone can hide it.')}</p>
    <h3>${t('用三种方式看同一手棋','Explore the same position')}</h3>
    ${btn('a','A　'+t('沉浸棋桌　先独立落子，再看答案。','Focus　Play before seeing the answer.'),'plain')}
    ${btn('b','B　'+t('单盘研习　点候选看推演，点空处试下。','Study　Preview a row or try an empty point.'),'plain')}
    ${btn('c','C　'+t('双盘对照　用左右键比较两条应对。','Compare　Step through replies with arrow keys.'),'plain')}
    <h3>${t('这是离线设计稿','About this demo')}</h3>
    <p>${t('只用一份自编棋谱。支持整谱回放、六道精选重下题和对应变化。其他局面只读回看。每次切换底部方案以同一道样题为准。练习中切换到分析会看到答案。','One sample record, six exercises and their variations. Other positions support replay. Switching concepts keeps the exercise and may reveal its answer.')}</p>
    <p>${t('图表和练习取自 B10 每局面 160 次整谱分析。左侧快搜与应手续算为 80 次，两种计算可能给出不同一选。棋钟和管理操作为示意，不读写用户棋局。','Charts and exercises use B10 at 160 visits. Quick search and replies use 80 visits and may differ. Sample clocks and management actions never access your game.')}</p>
    ${btn('point44',t('回到白 44 示例','Reset to White 44'),'primary')}
  </div>`);
}
function detail(id) {
  const texts={
    recalc:[t('整谱重算','Reanalyze game'),t('正式版在此重算全谱。分析进行中可暂停或只看当前手，失败时原地重试。设计稿保留 160 次固定样本。','Reanalyze, pause, or retry here. The demo keeps fixed 160-visit samples.')],
    import:[t('导入棋谱','Import a game'),t('支持 SGF、GIB、NGF、UGF、UGI，单份不超过 2 MiB。正式版会创建副本。设计稿仅打开自编样谱。','SGF, GIB, NGF, UGF or UGI, up to 2 MiB. The prototype only opens the sample.')],
    engine:[t('引擎设置','Engine settings'),t('本例来自 KataGo v1.19.0，CPU Eigen，B10 轻量版。真实产品在这里管理版本、下载与切换。','Sample from KataGo v1.19.0, CPU Eigen, B10. Package changes are outside the demo.')],
    advanced:[t('更多开局设置','Game settings'),t('沿用上次、执子、棋风、棋力和贴目在这里调整。0.5 目只改变贴目。原型演示路数和用时。','Last settings, color, style, rank and komi live here. This demo covers board size and time.')],
    guard:[t('已有一盘暂存棋','A game is saved'),t('双人对弈，19 路，已下 43 手。新开正式棋需要另行确认放弃这盘。示例在此停下，不会覆盖棋局。','19 × 19, 43 moves. A second confirmation would be required. This demo keeps the original game.')],
    score:[t('点目审查','Scoring'),t('停表，等待判定。收到结果后可点棋子改判死活，再确认总分。这里仅展示入口。','The clocks stop. Review dead stones and confirm the score. Entry preview only.')],
    resign:[t('确认认输？','Resign?'),t('正式版需要再次确认。此处仅演示认输入口与常用操作的间距。','Confirmation is separate. No game is ended in this demo.')],
    playtools:[t('分析工具','Analysis tools'),t('推荐和形势可独立打开。需要比较时可以到样谱的同一手，查看候选和趋势。','Hints and territory work independently. See the same move in the sample review.')],
    history:[t('最近着手','Recent moves'),sample.moves.slice(37,43).map(([p],i)=>move(i+38)+'　'+nameOf(p)).join('<br>')]
  };
  const [title,body]=texts[id];
  const more=id==='guard'?btn('play',t('回到对局','Resume game'),'primary'):
    id==='import'?btn('go-0',t('打开样谱','Open sample'),'primary'):
    id==='playtools'?btn('point44',t('看同一手','View sample'),'primary'):'';
  dialog(title,'<p>'+body+'</p><div class="actions">'+btn('close',t('返回','Back'),'sub')+more+'</div>');
}
function navigate(action){
  const [id,key]=action.split('-');
  const v=Number(key);
  if(id==='old')return old(action.slice(4));
  if($('sheet').open)$('sheet').close();
  switch(id){
    case 'close': return;
    case 'kit':location.href='board.html?look='+lookKey(look)+'&move='+n+'&lang='+(en?'en':'zh');return;
    case 'lang': en=!en;return render();
    case 'a':return exercise(n,'quiet');
    case 'b':cursor=n-1;hints=true;showAll=false;under='hints';if(!pickList().includes(n))side=color(n);return goto('study');
    case 'c':step=0;split='played';return goto('pair');
    case 'point44':choice=undefined;n=44;side=2;return navigate('b');
    case 'about':return explain();
    case 'current':return old(({home:'busy',setup:'setup',library:'records',play:'play',study:hints?'review-ai':'review',quiet:'practice',quiz:'practice'})[scene]||'compare');
    case 'home':case 'library':return goto(id);
    case 'play':parked=false;return goto('play');
    case 'pause':parked=true;return goto('home');
    case 'menu':parked=false;return goto('home');
    case 'setup':pvp=key==='pvp';radius=19;clock=0;return goto('setup');
    case 'size':radius=v;return render();
    case 'clock':clock=v;return render();
    case 'small':radius=9;clock=3;return render();
    case 'demo':return note(t('对局为静态样例，可从复盘进入交互练习。','Sample game. Try an interactive exercise in Review.'));
    case 'review':return goReview(scene==='home'||scene==='library'||scene==='play'?43:cursor);
    case 'go':return goReview(v);
    case 'toggle':hints=!hints;return render();
    case 'side':side=v;return render();
    case 'all':showAll=!showAll;return render();
    case 'under':under=key;return render(true);
    case 'task':if(!sample.tasks[v]){goReview(v);$('scene').scrollTop=0;return;}return exercise(v);
    case 'quiz':return exercise(v,scene==='quiet'?'quiet':'quiz');
    case 'new':return exercise(n);
    case 'next':if(nextPick())exercise(nextPick());return;
    case 'back':return goReview(n);
    case 'pass':choice=null;return goto('answer');
    case 'reveal':choice=undefined;return goto('answer');
    case 'show':return goto('answer');
    case 'dual':split='played';step=0;return goto('pair');
    case 'split':split=key;return render();
    case 'step':step=Math.max(0,Math.min(v,scene==='pair'?10:lineInfo().path.length-1));return render();
    case 'actual':case 'hint':case 'pv':
      source=scene;
      if(scene==='study')n=cursor+1;
      route=id==='hint'?v:id==='pv'?key:'played';
      step=0;return goto('preview');
    case 'exit':return goto(source);
    case 'branch':case 'trial':return beginTrial(id==='branch'?v:cursor);
    case 'saveTrial':parked=true;return beginTrial(pendingTrial.base,pendingTrial.point);
    case 'clear':activeTrial=undefined;return render();
    case 'resume':return goReview(trialBase);
    default:return detail(id);
  }
}
function pointAt(svg,e){
  const r=svg.getBoundingClientRect();
  const x=Math.round((e.clientX-r.x)*20/r.width)-1,y=Math.round((e.clientY-r.y)*20/r.height)-1;
  return x<0||x>18||y<0||y>18?null:y*19+x;
}
function selectPoint(svg,p){
  if(p===null)return;
  const id=svg.dataset.board;
  const after=id==='guess'?n-1:id==='trial'?cursor:trialBase;
  const legal=(sample.tasks[after+1]?.legal||sample.other[after]);
  if(!legal || legal[p]!=='1')return note(t('请选一个合法空点','Choose a legal empty point'));
  if(id==='guess'){choice=p;return goto('answer')}
  if(id==='trial')return beginTrial(cursor,p);
  if(activeTrial!==undefined)return note(t('示例只演示第一手，可先撤回。','Undo the example move to try another.'));
  activeTrial=p;render();
}
function linkPoint(p,fromList=false){
  if(scene!=='study'||!hints)return;
  const r=sample.tasks[cursor+1];
  if(!r)return;
  const actual=sample.moves[cursor][0];
  for(const row of document.querySelectorAll('.study button.hrow')){
    const id=row.dataset.do;
    const pt=id==='actual'?actual:r.hints[Number(id.split('-')[1])][2][0][0];
    row.classList.toggle('linked',p===pt);
  }
  for(const target of document.querySelectorAll('.study .board-mark')){
    target.classList.toggle('linked',fromList&&p===Number(target.dataset.at));
  }
}
for(const type of ['pointerover','pointerout','focusin','focusout']){
  document.addEventListener(type,e=>{
    const row=e.target.closest('button.hrow');
    if(!row||row.contains(e.relatedTarget))return;
    if(type.endsWith('out'))return linkPoint(null);
    const id=row.dataset.do;
    const p=id==='actual'?sample.moves[cursor][0]:sample.tasks[cursor+1].hints[Number(id.split('-')[1])][2][0][0];
    linkPoint(p,true);
  });
}
function aim(svg,p){
  linkPoint(p);
  if(p==null)return svg.querySelector('.aim').setAttribute('visibility','hidden');
  focusPoint=p;
  const target=svg.querySelector('.aim');
  target.setAttribute('transform','translate('+((p%19+1)*32)+' '+((Math.floor(p/19)+1)*32)+')');
  target.setAttribute('visibility','visible');
  svg.setAttribute('aria-label',t('落点 ','Point ')+nameOf(p));
}
document.addEventListener('click',e=>{
  const button=e.target.closest('button[data-do]');
  if(button&&!button.disabled)return navigate(button.dataset.do);
  const svg=e.target.closest('[data-board]');
  if(svg)selectPoint(svg,pointAt(svg,e));
  if(e.target===$('sheet')){
    const b=e.target.getBoundingClientRect();
    if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)e.target.close();
  }
});
document.addEventListener('pointermove',e=>{
  const svg=e.target.closest('[data-board]');
  if(svg&&e.pointerType!=='touch')aim(svg,pointAt(svg,e));
});
document.addEventListener('pointerout',e=>{
  const svg=e.target.closest('[data-board]');
  if(svg&&!svg.contains(e.relatedTarget))aim(svg,null);
});
document.addEventListener('keydown',e=>{
  if(e.ctrlKey||e.altKey||e.metaKey||$('sheet').open)return;
  const key=e.key;
  if(key==='Escape'){
    const back=({preview:'exit',answer:'back',quiz:'back',trial:'resume',pair:'show',quiet:'back',setup:'home'})[scene];
    if(back)navigate(back);
    return;
  }
  const svg=e.target.closest('[data-board]');
  if(svg&&['ArrowLeft','ArrowRight','ArrowDown','ArrowUp','Enter',' '].includes(key)){
    e.preventDefault();
    if(key==='Enter'||key===' ')return selectPoint(svg,focusPoint);
    const clamp=x=>Math.max(0,Math.min(18,x));
    aim(svg,clamp(focusPoint%19+(key==='ArrowRight')-(key==='ArrowLeft'))+19*clamp(Math.floor(focusPoint/19)+(key==='ArrowDown')-(key==='ArrowUp')));
    return;
  }
  if(['ArrowRight','ArrowLeft'].includes(key)){
    e.preventDefault();
    const d=key==='ArrowRight'?1:-1;
    if(scene==='pair'||scene==='preview')navigate('step-'+Math.max(0,step+d));
    else if(scene==='study')goReview(cursor+d);
  }
});
document.addEventListener('change',e=>{if(e.target.id==='seek')goReview(+e.target.value)});
function loadPage(){
  const hash=location.hash.slice(1);
  scene=pages.includes(hash)?hash:'study';
  if(scene==='play')parked=false;
  render(true);
  if(hash==='current')old('review-ai');
}
window.addEventListener('hashchange',loadPage);
loadPage();
