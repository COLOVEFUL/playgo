import "./src/style.css";
import "./src/practice.css";
import "./src/layout.css";
import "./src/review.css";
import { mountSidebar } from "./src/features/review/sidebar";
import { taskView, keysView } from "./src/features/review/sidebar-view";
import { keyMoves } from "./src/key-moves";
import { setLang } from "./src/i18n";
import sample from "./tests/fixtures/keys.json";

const record = { file: "sample.sgf", size: 19, record_version: "v",
  moves: sample.moves.map((point, i) => ({ color: 1 + i % 2, point })) };
const analysis = { file:record.file, record_version:"v", perspective:"black", pick_version:2,
  model:"test", backend:"eigen", visits:160, positions:[] };
for (const c of sample.cases) {
  const wr = percent => c.side === 1 ? percent/100 : 1-percent/100;
  analysis.positions[c.n-1] = { n:c.n-1, winrate_black:.5, score_lead_black:0,
    best: { point:c.top[0][0], winrate_black:wr(c.best), score_lead_black:(c.side===1 ? 1 : -1)*c.loss } };
  analysis.positions[c.n] = { n:c.n, winrate_black:wr(c.actual), score_lead_black:0 };
}
const picks = keyMoves(record,analysis,0,true);
const root = document.getElementById("rv-task"), keys = document.getElementById("rv-keys");
let panel;
window.actions = [];
window.mount = lang => {
  setLang(lang);
  panel?.dispose();
  panel = mountSidebar(root,keys,action=>window.actions.push(action));
  window.report("running",0);
};
window.report = (status,i) => {
  panel.task(taskView({ disabled:false, status, running:!["done","error"].includes(status),
    failed:status==="error", eta:61-i, analysis,progress:{done:i+1,total:61,visits:160} }));
  panel.keys(keysView(picks,picks[i%6].n,0,true,i%2===0,false));
};
window.sampleFrames = async () => {
  const times = [];
  let lost = 0;
  for (let i=0;i<50;i++) {
    const start = performance.now();
    window.report("running",i);
    await new Promise(requestAnimationFrame);
    times.push(performance.now()-start);
    if(document.activeElement?.dataset.n !== "14") lost++;
    document.getElementById("rv-only").click();
    await new Promise(done=>setTimeout(done,Math.max(0,250-(performance.now()-start))));
  }
  return {lost,times};
};
