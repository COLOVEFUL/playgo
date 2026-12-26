// 棋具设计稿。相同棋形可独立替换盘材、棋子和推荐标记。
const $=id=>document.getElementById(id);
let en=params.get('lang')==='en';
const t=(zh,eng)=>en?eng:zh;
const label=pair=>pair[+en];
const cases=[14,22,44,9,13];
const fromReview=Number(params.get('move'));
let demo=cases.includes(fromReview)?fromReview:14;
let closeup=demo===14 && params.get('zoom')!=='off';
let showAI=true,showTerritory=false,monochrome=false,holding=false;
let layer='set';
const large=()=>demo>13;
const position=()=>large()?{size:19,moves:sample.moves.slice(0,demo-1),actual:sample.moves[demo-1][0],
    ownership:owners[demo],hints:sample.tasks[demo].hints}:smallBoards[demo];
function choices(p){
  return hintMarks(p.hints,p.actual??p.shared,p.moves.length%2+1);
}
function control(id,inner,on=null,title=''){
  return '<button type="button" data-choice="'+id+'"'+(on!==null?' aria-pressed="'+on+'"':'')+
    (title?' aria-label="'+title+'" title="'+title+'"':'')+'>'+inner+'</button>';
}
const group=(key,title,body)=>'<section class="'+key+'"><h3>'+title+'</h3><div class="texture">'+body+'</div></section>';
function setupBar(){
  const toggle=(id,text,state)=>control(id,'<span class="switch"></span>'+text,state);
  const move=large()?demo:(sample.tasks[fromReview]?fromReview:44);
  const url='index.html?look='+lookKey(look)+'&move='+move+'&lang='+(en?'en':'zh')+'#study';
  $('top').innerHTML=`<div class="brand"><img class="seal" src="../../../frontend/src/brand/ifgo.svg" alt="如弈"><span class="word">IfGo</span>
    <h1>${t('棋具设计','Board design')}</h1></div>
    <div class="toggles">${toggle('ai',t('AI 推荐','AI marks'),showAI)}${toggle('territory',t('形势','Territory'),showTerritory)}
    ${toggle('mono',t('灰度检查','Grayscale'),monochrome)}</div>
    <div class="bar-end">${control('lang',t('EN','中'))}
    <a href="${url}" title="${t('在 19 路复盘样谱中查看搭配','Try in the 19 × 19 sample')}">${t('带入复盘','Use in review')+icon('right')}</a></div>`;
}
function presetImage(kit){
  const marks=hintMarks(sample.tasks[14].hints,sample.moves[13][0],2);
  return '<svg class="snippet" viewBox="27 69 265 118" preserveAspectRatio="xMidYMid slice" aria-hidden="true">'+rawBoard(13,{kit,marks})+'</svg>';
}
function presetPanel(){
  $('presets').innerHTML='<h2>'+t('整套搭配','Presets')+'</h2><div class="looks">'+looks.map((kit,i)=>{
    const selected=lookKey(kit)===lookKey(look);
    return control('preset-'+i,presetImage(kit)+'<span class="preset-title"><b>'+label(surfaces[kit.surface].name)+'</b>'+
      '<span>'+label(pieces[kit.piece])+'　'+label(signals[kit.signal].name)+'</span></span>',selected);
  }).join('')+'</div>';
}
function settingPanel(){
  const boards=Object.keys(surfaces).map(key=>control('surface-'+key,
    '<svg class="swatch" viewBox="0 0 52 34" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><g transform="translate(-38 -44) scale(.5)"><use href="#grid-'+key+'-19"/></g></svg>'+
    label(surfaces[key].name),key===look.surface)).join('');
  const stones=Object.keys(pieces).map(key=>{
    const kit={...look,piece:key};
    return control('piece-'+key,'<svg class="swatch" viewBox="-33 -21 66 42" aria-hidden="true"><g transform="translate(-12 -3)">'+
      pieceArt(kit,1)+'</g><g transform="translate(12 2)">'+pieceArt(kit,2,10)+'</g></svg>'+label(pieces[key]),key===look.piece);
  }).join('');
  const marks=Object.keys(signals).map(key=>{
    const row=['A','B','C','D','E',t('实','P')].map((letter,i)=>
      badge(letter,i===0?'first':i===5?'played':'hint',Math.max(0,i-1)/3,false,key)).join('');
    return control('signal-'+key,'<b>'+label(signals[key].name)+'</b><span class="stripe">'+row+'</span>',look.signal===key,label(signals[key].name));
  }).join('');
  $('options').innerHTML='<div class="line"><h2>'+t('自由搭配','Customize')+'</h2>'+control('reset',icon('retry')+t('还原','Reset'))+'</div>'+
    group('surface',t('棋盘','Board'),boards)+group('piece',t('棋子','Stones'),stones)+
    '<section class="styles"><h3>'+t('AI 标记','AI marks')+'</h3><div class="signals">'+marks+'</div></section>'+
    '<div class="caption">'+t('色阶示意。按住 G 键对比原绿。','Sample scale. Hold G for original green.')+'</div>';
  const tabs={set:t('搭配','Set'),surface:t('棋盘','Board'),piece:t('棋子','Stones'),styles:t('AI 标记','AI marks')};
  $('layers').innerHTML=Object.entries(tabs).map(([key,title])=>control('layer-'+key,title,layer===key)).join('')+
    control('reset',icon('retry'),null,t('还原','Reset'));
  document.querySelector('.desk').dataset.layer=layer;
}
function examples(){
  const names=[t('白 14','W14'),t('白 22','W22'),t('白 44','W44'),t('9 路','9 × 9'),t('13 路','13 × 13')];
  const desc=[t('相邻','Close'),t('五选','Five'),t('实战','Played'),t('同一选','On A'),t('同次选','On B')];
  $('examples').innerHTML='<strong>'+t('测试局面','Position')+'</strong><div class="cases">'+
    cases.map((m,i)=>control('sample-'+m,names[i]+'<span>'+desc[i]+'</span>',demo===m)).join('')+'</div>'+
    '<div class="magnify">'+control('full',t('全盘','Full'),!closeup)+control('crop',icon('focus')+t('局部','Detail'),closeup)+'</div>';
}
function preview(){
  const p=position();
  const kit=holding?{...look,signal:'old'}:look;
  const marks=showAI?choices(p):[];
  const crops={14:'0 0 273 273',22:'0 0 273 273',44:'387 0 253 253',9:'0 14 238 238',13:'25 80 272 272'};
  const plies=p.moves.length;
  const place=t(p.size+' 路，第 '+(plies+1)+' 手',p.size+' × '+p.size+', move '+(plies+1));
  const diagram=board(plies,{size:p.size,replay:p.moves,alt:place,marks,kit,box:closeup?crops[demo]:null,
    ownership:showTerritory?p.ownership:null});
  const legend=marks.map(([pt,tag,kind,k,shared])=>'<button type="button" class="point" data-pos="'+pt+
    '" aria-label="'+tag+' '+coord(pt,p.size)+(shared?t('，与实战重合',', also played'):'')+'">'+
    badge(tag,kind,k,shared,kit.signal)+coord(pt,p.size)+'</button>').join('');
  const context=showAI?legend:'<span>'+place+'　'+t('已隐藏推荐','Hints hidden')+'</span>';
  const detail=holding&&showAI?t('原绿对照','Original green'):!large()&&showAI?t('字母下方的点表示与实战重合，重合位置为示意。','Dot = also played. Overlap is illustrative.'):
    showAI?t('19 路　A 为一选，「实」为原谱下一手。','19 × 19　A is best. P is the next recorded move.'):
    showTerritory?t('方块显示地盘归属及预判死子','Squares show territory and estimated dead stones.'):t('当前仅显示棋子','Stones only');
  $('preview').innerHTML=diagram+'<div class="move-key">'+context+'</div><p id="readout">'+detail+'</p>';
  $('preview').dataset.tip=detail;
  $('preview').dataset.active=kit.signal;
}
function draw(){
  const focus=document.activeElement?.dataset.choice;
  document.documentElement.lang=en?'en':'zh-CN';
  document.body.classList.toggle('mono',monochrome);
  setupBar();presetPanel();settingPanel();examples();preview();
  if(focus)[...document.querySelectorAll('[data-choice="'+focus+'"]')].find(el=>el.offsetWidth)?.focus({preventScroll:true});
}
function change(id){
  const [key,value]=id.split('-');
  if(key==='preset')look={...looks[Number(value)]};
  if(key==='surface'||key==='piece'||key==='signal')look[key]=value;
  if(key==='sample'){demo=Number(value);closeup=demo===14}
  if(key==='layer')layer=value;
  if(key==='full'||key==='crop')closeup=key==='crop';
  if(key==='reset'){
    look={...looks[0]};showAI=true;showTerritory=false;monochrome=false;
  }
  if(key==='ai')showAI=!showAI;
  if(key==='signal')showAI=true;
  if(key==='territory')showTerritory=!showTerritory;
  if(key==='mono')monochrome=!monochrome;
  if(key==='lang')en=!en;
  draw();
}
function locate(pt){
  const p=position();
  const i=p.hints.findIndex(x=>x[2][0][0]===pt);
  const note=$('readout');
  let text=$('preview').dataset.tip;
  if(pt!=null){
    const point=coord(pt,p.size);
    if(i===-1)text=t('实战落在 ','Played at ')+point;
    else{
      const sign=p.moves.length%2===0?1:-1;
      const loss=Math.max(0,(p.hints[0][1]-p.hints[i][1])*sign);
      const rate=(sign===1?p.hints[i][0]:1-p.hints[i][0])*100;
      text='ABCDE'[i]+'　'+point+'　'+t(sign===1?'黑胜率 ':'白胜率 ',sign===1?'Black ':'White ')+rate.toFixed(1)+'%　'+
         (i===0?t('一选','Best'):t('损 ','Loss ')+loss.toFixed(1)+t(' 目',' pts'));
    }
  }
  note.textContent=text;
  $('preview').querySelectorAll('.board-mark,.point').forEach(el=>{
    el.classList.toggle('linked',pt===Number(el.dataset.at??el.dataset.pos));
  });
}
document.addEventListener('click',e=>{
  const control=e.target.closest('[data-choice]');
  if(control)return change(control.dataset.choice);
  const point=e.target.closest('[data-pos]');
  if(point){
    const pt=Number(point.dataset.pos);
    const shape=$('preview').querySelector('.board-mark[data-at="'+pt+'"]');
    const box=shape.getBoundingClientRect(),bounds=$('preview').querySelector('.goban').getBoundingClientRect();
    if(closeup&&(box.x<bounds.x||box.right>bounds.right||box.y<bounds.y||box.bottom>bounds.bottom)){
      closeup=false;draw();document.querySelector('[data-pos="'+pt+'"]').focus({preventScroll:true});
    }
    locate(pt);
  }
});
for(const type of ['pointerover','focusin'])$('preview').addEventListener(type,e=>{
  const el=e.target.closest('.point,.board-mark');
  if(el)locate(Number(el.dataset.at??el.dataset.pos));
});
for(const type of ['pointerout','focusout'])$('preview').addEventListener(type,e=>{
  const el=e.target.closest('.point,.board-mark');
  if(el&&!el.contains(e.relatedTarget))locate(null);
});
function compare(flag){
  if(holding===flag)return;
  holding=flag;
  if(showAI)preview();
}
document.addEventListener('keydown',e=>{
  if(e.code==='KeyG'&&!e.ctrlKey&&!e.altKey&&!e.metaKey){
    e.preventDefault();compare(true);
  }
});
document.addEventListener('keyup',e=>{if(e.code==='KeyG')compare(false)});
window.addEventListener('blur',()=>compare(false));
draw();
