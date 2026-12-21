// 设计稿共用的盘面与棋具，均在本地绘制。
const icons = {
  left:"M15 5l-7 7 7 7",right:"M9 5l7 7-7 7",first:"M5 5v14M17 5l-7 7 7 7",last:"M19 5v14M7 5l7 7-7 7",
  close:"M5 5l14 14M5 19L19 5",retry:"M4 10a8.2 8.2 0 1 1 1.2 6M4 4v6h6",
  tray:"M5 4h14v16H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M3 18a2 2 0 0 1 2-2h14M8 8h7m-7 4h4",
  back:"M9 5L3 11l6 6M3 11h11a6 6 0 0 1 6 6v2",
  play:"M7 4l12 8-12 8Z",pause:"M8 4v16M16 4v16",
  board:"M3 3h18v18H3zM9 3v18m6-18v18M3 9h18M3 15h18M9 7a2 2 0 1 1 0 4 2 2 0 0 1 0-4",
  edit:"M5 17l1-4L17 2l4 4-11 11-5 1zM14 5l4 4M4 22h16",
  focus:"M8 4H4v4m12-4h4v4m0 8v4h-4m-8 0H4v-4M12 8a4 4 0 1 1 0 8 4 4 0 1 1 0-8",
  book:"M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  swap:"M3 8h17l-4-4M21 16H4l4 4", pair:"M2 4h8v16H2zM14 4h8v16h-8z",
  file:"M5 3h9l5 5v13H5zM14 3v6h5M8 13h8m-8 4h6",
  upload:"M12 16V3m-5 5 5-5 5 5M4 14v6h16v-6",
  time:"M12 3a9 9 0 1 0 .1 0M12 7v5l4 2",
  check:"M4 12l5 5L20 6", info:"M12 3a9 9 0 1 0 .1 0M12 11v5m0-9v.5",
  plus:"M12 4v16M4 12h16", eye:"M2 12q10-16 20 0-10 16-20 0M12 9a3 3 0 1 0 .01 0",
  people:"M8 4a4 4 0 1 0 .01 0M2 21v-2a6 5 0 0 1 12 0v2m1-16a4 4 0 0 1 0 7m2 2q5 1 5 7",
  ai:"M4 9h16v12H4zM9 14v2m6-2v2M12 4v5m-1-5h2M2 13v4m20-4v4",
  flag:"M6 21V3q3-2 7 0t7 0v11q-3 2-7 0t-7 0", expand:"M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5",
  stairs:"M3 18h5v-5h6V8h7M3 5h18v15H3z"
};
function icon(name) {
  return '<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="'+icons[name]+'"/></svg>';
}
const xyz = 'ABCDEFGHJKLMNOPQRST';
const nameOf = p => p === null ? t('停一手','Pass') : xyz[p%19]+(19-Math.floor(p/19));
const dot = (x,y,r,fill) => '<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="'+fill+'"/>';
function randomFrom(seed) {
  return () => ((seed = (seed*16807)%2147483647)-1)/2147483646;
}

// 盘材、棋子和标记都可独立选择。只解析预设键，样式只保存在当前设计稿的链接里。
const looks=[
  {surface:'kaya',piece:'shell',signal:'blue'},
  {surface:'maple',piece:'jade',signal:'pine'},
  {surface:'slate',piece:'glass',signal:'iris'},
  {surface:'paper',piece:'print',signal:'ink'},
];
const surfaces={
  kaya:  {name:['榧木','Kaya'],base:'#E9BE81',line:'#56381D',label:'#5D3D21',edge:'#996033'},
  maple: {name:['浅枫','Maple'],base:'#F0DCC0',line:'#664D36',label:'#624B34',edge:'#BC946F'},
  slate: {name:['玄青','Slate'],base:'#344654',line:'#B0C2C9',label:'#DAE1E4',edge:'#202A35'},
  paper: {name:['纸谱','Paper'],base:'#F5F2E9',line:'#3D4040',label:'#56544E',edge:'#C3BEAF'},
};
const pieces={shell:['贝壳','Shell'],jade:['云子','Yunzi'],glass:['琉璃','Glass'],print:['平面','Flat']};
const signals={
  blue:{name:['钴蓝','Cobalt'],base:'#1647AD',light:'#92C3FF',stroke:'#244F91',text:'#102E60'},
  pine:{name:['松青','Jade'],base:'#005C59',light:'#7BDFCF',stroke:'#137066',text:'#06463E'},
  iris:{name:['藤紫','Iris'],base:'#5836A6',light:'#CBB4FF',stroke:'#6144A7',text:'#412478'},
  ink: {name:['墨字','Ink'],base:'#21252B',light:'#FFFCF3',stroke:'#252833',text:'#141A21'},
  old: {name:['原绿','Original'],base:'#14553F',light:'#14553F',stroke:'#B9D7C5',text:'#F3FFF7'},
};
const params=new URLSearchParams(location.search);
const keys=(params.get('look')||'').split('.');
let look={
  surface:Object.hasOwn(surfaces,keys[0])?keys[0]:'kaya',
  piece:Object.hasOwn(pieces,keys[1])?keys[1]:'shell',
  signal:Object.hasOwn(signals,keys[2])?keys[2]:'blue'
};
const lookKey=x=>[x.surface,x.piece,x.signal].join('.');
const pieceId=(piece,color)=>'piece-'+piece+'-'+color;
const coord=(point,size)=>xyz[point%size]+(size-Math.floor(point/size));
const symbol=(p,shape,size=19)=>{
  const x=(p%size+1)*32,y=(Math.floor(p/size)+1)*32;
  return '<g transform="translate('+x+' '+y+')">'+shape+'</g>';
};
function paint(id,type,attrs,stops) {
  return '<'+type+'Gradient id="'+id+'" '+attrs+'>'+stops.map(([o,c,a=1])=>
    '<stop offset="'+o+'" stop-color="'+c+'" stop-opacity="'+a+'"/>').join('')+'</'+type+'Gradient>';
}
const linear=(id,stops,axis='x2="1" y2=".25"')=>paint(id,'linear',axis,stops);
const radial=(id,stops,axis='cx=".29" cy=".23" r=".8"')=>paint(id,'radial',axis,stops);
function materialDefs(){
  let rim='',grain='',maple='',fibres='',slate='';
  const random=randomFrom(722);
  const f=x=>x.toFixed(2);
  for(let i=0;i<58;i++){
    rim+='<ellipse rx="'+f(100+random()*16)+'" ry="'+f(100+random()*16)+'" fill="none" stroke="'+(i%2?'#ffbe81':'#371508')+'" opacity=".12" transform="rotate('+Math.floor(random()*100)+')"/>';
  }
  // 榧木以细密直纹为主，枫木的纹理沿同一曲面微微转向，避免大面积重复直条。
  for(let i=0;i<360;i++){
    const x=f(random()*690-25), d=f(1.5+Math.sin(x/44)*3.2), wave=f(10*Math.sin(x/37));
    const tone=i%3?'#6B3813':'#FFFFED';
    const style=' stroke-width="'+f(.35+random()*1.15)+'" stroke="'+tone+'" opacity="'+f(.015+random()*.056)+'"';
    grain+='<path d="M'+x+' -3 q'+d+' 158 1 324 t2 326"'+style+'/>';
    maple+='<path d="M'+x+' -5 q'+wave+' 162 -2 287 t'+wave+' 420"'+style+'/>';
  }
  for(let i=0;i<140;i++){
    const x=f(random()*96),y=f(random()*96);
    fibres+='<path d="M'+x+' '+y+'l'+f(random()*4-2)+' '+f(random()*5-2.5)+'" opacity=".08" stroke="#706145" stroke-width=".45"/>';
    slate+=dot(x,y,f(.2+random()*.6),i%2?'#accada':'#162b38');
  }
  return `
    ${linear('kaya-grain',[[0,'#EEBF7F'],[.14,'#F1C88D'],[.37,'#E8B975'],[.56,'#EEC083'],[.81,'#E7B778'],[1,'#DFA966']])}
    ${linear('maple-grain',[[0,'#EAD0AD'],[.26,'#F6E3C8'],[.66,'#EDD7B9'],[.94,'#F0DCC2'],[1,'#EAD4B5']])}
    ${radial('slate-grain',[[0,'#445B69'],[.63,'#354957'],[1,'#283B49']],'cx=".24" cy=".12" r="1.13"')}
    <pattern id="fibre" width="96" height="96" patternUnits="userSpaceOnUse">${fibres}</pattern>
    <pattern id="rock" width="96" height="96" patternUnits="userSpaceOnUse" opacity=".15"><g opacity=".115">${slate}</g></pattern>
    <g id="face-kaya"><rect width="640" height="640" fill="url(#kaya-grain)"/><g fill="none">${grain}</g></g>
    <g id="face-maple"><rect width="640" height="640" fill="url(#maple-grain)"/><g fill="none" opacity=".66">${maple}</g></g>
    <g id="face-slate"><rect width="640" height="640" fill="url(#slate-grain)"/><rect width="640" height="640" fill="url(#rock)"/></g>
    <g id="face-paper"><rect width="640" height="640" fill="#F5F2E9"/><rect width="640" height="640" fill="url(#fibre)"/></g>
    ${linear('bowl',[[0,'#D2884C'],[.2,'#67331A'],[.45,'#AA5F2F'],[.77,'#572711'],[1,'#28130F']],'x2=".4" y2=".95"')}
    <g id="pot">${dot(0,2,117,'#3a1f15')}${dot(0,0,116,'url(#bowl)')}${rim}${dot(0,-1,105,'#f2af76')}${dot(0,0,105,'#60301d')}${dot(0,0,101,'#33180e')}${dot(0,0,96,'#200f09')}</g>
    <clipPath id="inside"><circle r="100"/></clipPath>
    ${radial('lip',[[.72,'#2c180c',0],[1,'#2c180c',.62]],'')}`;
}
function pieceDefs(){
  const cast=dot(.9,2.3,18.2,'url(#go-shadow)')+dot(1,1.5,15.55,'#1C172234');
  const disc=(fill,edge)=>'<circle r="15.15" stroke="'+edge+'" stroke-width=".56" fill="'+fill+'"/>';
  const lines=Array.from({length:10},(_,i)=>'<path d="M'+(-18+i*3.5)+' 17q6-13 3-34" stroke="#93866F" stroke-width="'+(i%2?.6:.9)+'" opacity="'+(.07+i%3*.02)+'"/>').join('');
  const glass='<path d="M-12.6 -3.3C-10.5-15 5-17.2 11-7Q5-10.7-1.5-7.4Q-10-1-12.6-3.3" fill="url(#gloss)"/><path d="M-6 12.1q11 3 18-9" stroke="#EDFAFF" stroke-opacity=".52" stroke-width=".8" fill="none"/>';
  return `
    ${radial('go-shadow',[[.57,'#120A06',.6],[.84,'#190B08',.3],[1,'#210F08',0]],'')}
    ${radial('stone-slate',[[0,'#54585D'],[.23,'#3C4045'],[.52,'#202125'],[.88,'#090A0D'],[1,'#181A20']])}
    ${radial('stone-shell',[[0,'#FFFFFF'],[.48,'#FEFCF7'],[.77,'#F0ECE3'],[.94,'#D9D3C8'],[1,'#B8B0A3']])}
    ${radial('jade-black',[[0,'#394645'],[.32,'#1A2826'],[.77,'#0C1313'],[.94,'#1C2926'],[1,'#2E413D']],'cx=".36" cy=".29" r=".72"')}
    ${radial('jade-white',[[0,'#FFFFFF'],[.6,'#F4F8F2'],[.87,'#DAE4DC'],[1,'#B4C4BB']])}
    ${radial('glass-black',[[0,'#465366'],[.48,'#172032'],[.84,'#050916'],[1,'#465469']],'cx=".4" cy=".37" r=".67"')}
    ${radial('glass-white',[[0,'#FFFFFF'],[.43,'#F1F7FF'],[.8,'#CAD5E0'],[.9,'#B5C2D1'],[1,'#FBFDFF']],'cx=".4" cy=".37" r=".67"')}
    ${linear('gloss',[[0,'white',.68],[1,'white',.05]],'x2=".26" y2="1"')}
    <clipPath id="shell-edge"><circle r="14"/></clipPath>
    <g id="piece-shell-1">${cast}${disc('url(#stone-slate)','#070912')}<ellipse rx="6.1" ry="2.5" transform="rotate(-32) translate(0 -9)" fill="white" opacity=".09"/></g>
    <g id="piece-shell-2">${cast}${disc('url(#stone-shell)','#C0BAAF')}</g>
    <g id="shell-grain" fill="none" clip-path="url(#shell-edge)">${lines}</g>
    <g id="piece-jade-1">${cast}${disc('url(#jade-black)','#12251E')}</g>
    <g id="piece-jade-2">${cast}${disc('url(#jade-white)','#A2AFA8')}</g>
    <g id="piece-glass-1">${cast}${disc('url(#glass-black)','#070B16')}${glass}</g>
    <g id="piece-glass-2">${cast}${disc('url(#glass-white)','#ADBDCE')}${glass}</g>
    <g id="piece-print-1">${disc('#181B1C','#141615')}</g>
    <g id="piece-print-2"><circle r="14.6" fill="#fff" stroke="#141615" stroke-width="1.65"/></g>`;
}

function gridDef(surface,size){
  const face=surfaces[surface],extent=32*(size+1),last=32*size;
  let grid='',xy='',stars='';
  const far=size===9?3:4;
  const center=(size+1)/2;
  const sites=size===19?[far,center,size+1-far]:[far,size+1-far];
  for(let i=1;i<=size;i++){
    const u=i*32;
    grid+='M32 '+u+'H'+last+'M'+u+' 32V'+last;
    for(const m of [12.5,extent-12.5])xy+='<text x="'+u+'" y="'+m+'">'+xyz[i-1]+'</text><text x="'+m+'" y="'+u+'">'+(size-i+1)+'</text>';
  }
  for(const x of sites)for(const y of sites)stars+=dot(x*32,y*32,3.45,face.line);
  if(size!==19)stars+=dot(center*32,center*32,3.45,face.line);
  return `<g id="grid-${surface}-${size}">
    <use href="#face-${surface}" transform="scale(${extent/640})"/>
    <rect width="${extent-2}" height="${extent-2}" x="1" y="1" rx="4" fill="none" stroke="${surface==='slate'?'#C6DCE9':'#FFF6DF'}" stroke-opacity=".34" stroke-width="1.5"/>
    <path stroke="${face.line}" stroke-width="${size===9?.74:size===13?.9:1.05}" stroke-opacity="${surface==='slate'?.68:.88}" d="${grid}"/>
    <rect x="32" y="32" width="${last-32}" height="${last-32}" stroke="${face.line}" stroke-width="${size===19?1.65:1.16}" fill="none"/>
    ${stars}
    <g font-family="Segoe UI,sans-serif" font-size="${size===9?9.5:size===13?11.5:13}" font-weight="500" text-anchor="middle" fill="${face.label}" dominant-baseline="central">${xy}</g></g>`;
}
document.querySelector('#materials').innerHTML=materialDefs()+pieceDefs()+
  Object.keys(surfaces).map(k=>[9,13,19].map(s=>gridDef(k,s)).join('')).join('');
function pieceArt(kit,color,point=0){
  const white=color===2;
  const sheen=white&&kit.piece==='shell'?'<use href="#shell-grain" transform="rotate('+((point*73)%90-45)+')"/>':'';
  const rim=kit.surface==='slate'&&!white?'<circle r="15.1" stroke="#BACEDC" stroke-opacity=".8" stroke-width=".85" fill="none"/>':'';
  return '<use href="#'+pieceId(kit.piece,color)+'"/>'+sheen+rim;
}
function bowl(c){
  const rnd=randomFrom(380+c);
  let pieces='';
  for(let layer=0;layer<2;layer++){
    const pts=[];
    for(let j=0; j<650; j++){
      const a=rnd()*6.283, r=Math.sqrt(rnd())*(layer?87:103),x=Math.round(r*Math.cos(a)),y=Math.round(r*Math.sin(a));
      if(pts.some(p=>(p[0]-x)**2+(p[1]-y)**2<(layer?600:435)))continue;
      pts.push([x,y]);
      pieces+='<use href="#'+pieceId(look.piece,c)+'" transform="translate('+x+' '+y+') rotate('+Math.round(rnd()*32-16)+') scale(.92 '+(.62+rnd()*.32).toFixed(2)+')"/>';
    }
  }
  return '<svg class="bowl" viewBox="-129 -129 258 258" aria-hidden="true"><use href="#pot"/><g clip-path="url(#inside)">'+pieces+'</g><circle r="101" fill="url(#lip)"/></svg>';
}

// 保留现有胜率损失和损目中较重的一项。新方案只改变底色与边缘，字母不跟着褪色。
function strength(hints,index,c){
  const sign=c===1?1:-1;
  const winLoss=Math.max(0,(hints[0][0]-hints[index][0])*sign*100);
  const pointLoss=Math.max(0,(hints[0][1]-hints[index][1])*sign);
  return Math.min(1,Math.max(0,(winLoss-3)/22,(pointLoss-1)/6));
}
function hintMarks(hints,actual,c){
  const marks=hints.map((v,i)=>{
    const p=v[2][0][0];
    return [p,'ABCDE'[i],i?'hint':'first',strength(hints,i,c),p===actual];
  });
  if(actual!=null&&!marks.some(m=>m[4]))marks.push([actual,t('实','P'),'played']);
  return marks;
}
function tint(base,light,k) {
  return 'rgb('+[1,3,5].map(j=>Math.round(
    parseInt(base.slice(j,j+2),16)*(1-k)+parseInt(light.slice(j,j+2),16)*k)).join(',')+')';
}
function textAt(value,fill,size=15,y=.25,extra=''){
  return '<text y="'+y+'" font-family="Arial,Microsoft YaHei,sans-serif" font-weight="700" font-size="'+size+'" text-anchor="middle" dominant-baseline="central" fill="'+fill+'" '+extra+'>'+value+'</text>';
}
function mark(label,kind,weight=0,shared=false,signal=look.signal){
  const style=signals[signal],first=kind==='first'||kind==='top';
  const played=kind==='played';
  const ring=(r,color,width)=>'<circle r="'+r+'" stroke="'+color+'" fill="none" stroke-width="'+width+'"/>';
  let plate='',ink='white',extra='',fs=16.4;
  if(kind==='mine'){
    plate=dot(0,0,13.5,'#FFF4D7')+ring(13.3,'#48260E',2);
    ink='#3D271C';
  }else if(signal==='old'&&kind!=='top'){
    const opacity=played?.55:1-.75*weight;
    plate='<circle r="14.65" fill="#14553F" fill-opacity="'+opacity+'"/>'+ring(14.65,first?'#EFD48B':'#B9D7C5',first?2:1.2);
    if(first)plate+=ring(12,'#EFD48B',.9);
    ink=style.text;fs=played?14.5:16;
    extra='stroke="#14553F" stroke-width="1.8" paint-order="stroke"';
  }else if(played){
    plate='<rect x="-13.2" y="-13.2" width="26.4" height="26.4" rx="4" stroke="#FFF3DC" stroke-width="1.5" fill="#A63526"/>';
    fs=15.3;
  }else if(first){
    plate=dot(0,0,15.3,style.base)+ring(14.3,'#FFE082',1.72)+ring(11.75,'#FFEBB0',1);
    fs=kind==='top'?14:16;
  }else{
    const fill=tint(style.light,'#F0F1F2',weight);
    const stroke=tint(style.stroke,'#647184',weight);
    ink=style.text;
    if(signal==='ink'){
      plate=dot(0,0,11.7,'#FFFDF4');
      ink=tint(ink,'#414E5A',weight);
      fs=18;
    }else if(signal==='iris'){
      plate='<rect x="-11.45" y="-11.45" width="22.9" height="22.9" rx="5" transform="rotate(45)" stroke="'+stroke+'" stroke-width="1.5" fill="'+fill+'"/>';
      fs=15.4;
    }else{
      plate=dot(0,0,13,fill)+ring(12.55,stroke,1.45);
    }
  }
  return plate+textAt(label,ink,shared?fs*.91:fs,shared?-1.4:.32,extra)+(shared?dot(0,7.1,1.75,ink):'');
}
function badge(label,kind,k=0,shared=false,signal=look.signal){
  return '<svg class="badge-art" viewBox="-16 -16 32 32" aria-hidden="true">'+mark(label,kind,k,shared,signal)+'</svg>';
}
// 盘面和列表采用同一组标志。悬停用四角定位，不遮住候选字母和一选环。
function targetArt(){
  const path='M-14-8v-6h6M8-14h6v6M14 8v6H8M-8 14h-6V8';
  return '<g fill="none" stroke-linecap="round"><path d="'+path+'" stroke="#132636" stroke-width="3.9"/><path d="'+path+'" stroke="#FFFAE0" stroke-width="1.9"/></g>';
}
function rawBoard(ply,{replay=sample.moves,size=19,line=[],marks=[],label='',tiny=false,kit=look,ownership=null,recent=1}={}){
  const stones=new Map(),marked=new Set(marks.map(v=>v[0]));
  let art='<use href="#grid-'+kit.surface+'-'+size+'"/>';
  [...replay.slice(0,ply),...line].forEach(([pt,...caps],i)=>{
    for(const q of caps)stones.delete(q);
    if(pt!=null)stones.set(pt,i);
  });
  const latest=[...stones.keys()].slice(-recent);
  for(const [pt,i] of stones){
    const color=i%2+1,ink=color===2?'#111E2A':'#fff';
    let detail='';
    if(i>=ply&&i===ply&&label)detail=textAt(label,ink);
    else if(i>=ply)detail=textAt(i-ply+(label?0:ply+1),ink);
    else if(!line.length&&latest.includes(pt)&&!tiny){
      if(i===ply-1)detail='<circle r="12.45" fill="none" stroke="'+(color===1?'#FBAC89':'#992D1B')+'" stroke-width="1.45"/>';
      detail+=textAt(i+1,ink,i>=99?10.4:13.8);
    }
    art+=symbol(pt,pieceArt(kit,color,pt)+detail,size);
  }
  if(ownership)ownership.forEach((v,p)=>{
    const i=stones.get(p);
    if(i===undefined?Math.abs(v)<.12||marked.has(p):i%2===0?v>=-.25:v<=.25)return;
    const offset=i!==undefined&&latest.includes(p);
    const edge=offset?7.6:i===undefined?14:10.8;
    const a=i===undefined?Math.min(.85,Math.abs(v)*.9):Math.min(1,.55+Math.abs(v)*.45);
    const start=(offset?9.6:0)-edge*.5;
    art+=symbol(p,'<rect class="territory" data-at="'+p+'" x="'+start+'" y="'+start+'" width="'+edge+'" height="'+edge+'" fill="'+(v>0?'black':'white')+'" opacity="'+a+'"/>',size);
  });
  for(const [point,tag,what,k,shared] of marks)if(point!=null){
    const artMark='<g class="board-mark" data-at="'+point+'">'+mark(tag,what,k,shared,kit.signal)+
      '<g class="locate">'+targetArt()+'</g></g>';
    art+=symbol(point,artMark,size);
  }
  return art;
}
function board(ply,options={}){
  const {size=19,action='',alt='',kit=look,box}=options;
  const hot=action?'tabindex="0" role="button" data-board="'+action+'"':'role="img"';
  const view=box||('0 0 '+32*(size+1)+' '+32*(size+1));
  return '<div class="wood" data-face="'+kit.surface+'" style="--wood-edge:'+surfaces[kit.surface].edge+'"><svg class="goban" viewBox="'+view+'" '+hot+' aria-label="'+alt+'">'+rawBoard(ply,options)+
    (action?'<g class="aim" visibility="hidden">'+targetArt()+'</g>':'')+'</svg></div>';
}
