import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createServer } from "vite";

const example = JSON.parse(readFileSync("../contracts/examples.json","utf8"));
const vite = await createServer({configFile:false,server:{middlewareMode:true,ws:false,hmr:false,watch:null},
  optimizeDeps:{noDiscovery:true}});
const { replay, ReplayProjection } = await vite.ssrLoadModule("/src/domain/replay.ts");
const { mergeReview } = await vite.ssrLoadModule("/src/features/review/state.ts");
const { GoBoard } = await vite.ssrLoadModule("/src/board.ts");
const { StateOrder } = await vite.ssrLoadModule("/src/app/order.ts");
await vite.close();

test("实录复放，旧终态、重复、错谱、跳号均不追加曲线", () => {
  const { events, failure, quick, idle, variation } = example;
  assert.equal(idle.kind,"idle");
  assert.deepEqual(variation.moves.map(m=>m.point),[0,null]);
  const a = events[0].job;
  const detail = { file: a.file, record_version: quick.record_version, moves: variation.moves };
  let state = { job: {...a, seq:0, progress:0}, analysis:null };
  const next = e => mergeReview(detail, state, e.job, e);
  assert.equal(next(events[1]),"snapshot");
  assert.equal(next({...events[0],job:{...a,record_version:"other"}}),"ignore");
  for (const e of events) {
    state = next(e).accepted;
    assert.ok(state);
    assert.equal(next(e),"ignore");
  }
  assert.deepEqual(state.analysis.positions.map(p=>p.n),[0,1,2]);
  assert.equal(next(failure),"snapshot");
  state = mergeReview(detail, state, failure.job).accepted;
  assert.equal(next(events.at(-1)),"snapshot");
  assert.equal(state.job.status,"error");
});

test("按手数缓存，提子、停着、摆子和原点与全谱重放相同", () => {
  const d = {size:3,initial_stones:[{point:0,color:2}],
    moves:[{point:1,color:1},{point:null,color:2},{point:3,color:1}]};
  const p=new ReplayProjection();
  for(const n of [0,1,2,3,1,3]){
    const grid = new Int8Array(9);
    replay(grid,d,n);
    assert.deepEqual(p.at(d,n),grid);
    assert.equal(p.at(d,n)[0], n===3?0:2);
    assert.equal(p.at(d,n),p.at(d,n));
  }
  assert.notEqual(p.at(d,2),p.at({...d},2));
});

test("重复挂载同一画布只提交一个意图，叠加和棋盘只排一帧", () => {
  globalThis.window = new EventTarget();
  globalThis.ResizeObserver = class { observe(){} disconnect(){} };
  const scheduled = new Map();
  let id = 0;
  globalThis.requestAnimationFrame = fn => { scheduled.set(++id,fn);return id; };
  globalThis.cancelAnimationFrame = i => scheduled.delete(i);
  const canvas = Object.assign(new EventTarget(), {style:{},getContext:()=>({}),
    getBoundingClientRect:()=>({left:0,top:0,width:640,height:640})});
  const hits = [];
  const mount = () => new GoBoard(canvas,{onPlay:p=>hits.push(p)});
  for (let i=0;i<50;i++) mount().dispose();
  const board=mount();
  board.setPosition(new Int8Array(361),null,1);
  board.setHints(null);
  assert.equal(scheduled.size,1);
  for (const x of [1,19]) for(const y of [1,19]){
    canvas.dispatchEvent(Object.assign(new Event("click"),{clientX:board.gx(x),clientY:board.gx(y)}));
  }
  assert.deepEqual(hits,[0,342,18,360]);
  board.dispose();
  assert.equal(scheduled.size,0);
});


test("新作业及失败只回退到详情中已发布的整谱，空前缀与同序号核对不能复活旧题", () => {
  const { events, failure, variation } = example;
  const positions = events.filter(e => e.position).map(e => e.position);
  const job = {...events[2].job, status:"paused", progress:2};
  const full = {file:job.file,record_version:job.record_version,model:"cpu-model",
    backend:"eigen",visits:160,pick_version:2,perspective:"black",positions};
  const old = {job,analysis:{...full,positions:positions.slice(0,2)}};
  const next = {...job,job_id:"new",seq:0,status:"running",progress:0};
  for(const saved of [null,full]) {
    const detail = {file:job.file,record_version:job.record_version,moves:variation.moves,analysis:saved};
    let state = mergeReview(detail,old,next).accepted;
    assert.equal(state.analysis,saved);
    state = mergeReview(detail,state,{...next,analysis:{...full,positions:[]}}).accepted;
    assert.equal(state.analysis,saved);
    assert.equal(mergeReview(detail,state,events.at(-1).job,events.at(-1)), "snapshot");
    const error = {...failure.job,job_id:"new",seq:1};
    state=mergeReview(detail,state,error).accepted;
    assert.equal(state.analysis,saved);
    state=mergeReview(detail,old,{...job,seq:job.seq+1,status:"error"}).accepted;
    assert.equal(state.analysis,saved);
  }
});

test("跨号补读、同序不回退、连接首帧切换实例、拒收旧 HTTP", () => {
  const order = new StateOrder();
  const initial = {type:"state",instance_id:"a",state_seq:1,session:{revision:"r"},game:null};
  const clock = {type:"clocks",instance_id:"a",state_seq:3,revision:"r"};
  assert.equal(order.accept(initial,true),"apply");
  assert.equal(order.accept(clock),"recover");
  assert.equal(order.needsSnapshot(),true);
  assert.equal(order.accept({...initial,state_seq:3}),"apply");
  assert.equal(order.needsSnapshot(),false);
  assert.equal(order.accept(clock),"ignore");
  assert.equal(order.accept({...clock,state_seq:4}),"apply");
  assert.equal(order.http(initial),false);
  assert.equal(order.accept({...initial,instance_id:"b",state_seq:0},true),"restart");
  assert.equal(order.accept({...initial,state_seq:8}),"ignore");
  assert.equal(order.http({...initial,state_seq:9}),false);
});
