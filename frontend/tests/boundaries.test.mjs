import assert from "node:assert/strict";
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { test } from "node:test";
import { posix } from "node:path";
import ts from "typescript";

function imports(file, source) {
  const edges = [];
  function visit(node) {
    if (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) {
      const clause = node.importClause;
      const bindings = clause?.namedBindings ?? node.exportClause;
      if (node.isTypeOnly || clause?.isTypeOnly ||
          (!clause?.name && bindings?.elements?.length && bindings.elements.every(x => x.isTypeOnly))) return;
      if (node.moduleSpecifier) edges.push(node.moduleSpecifier.text);
    } else if (ts.isCallExpression(node) && node.expression.kind === ts.SyntaxKind.ImportKeyword) {
      edges.push(node.arguments[0].text);
    }
    ts.forEachChild(node, visit);
  }
  visit(ts.createSourceFile(file, source, ts.ScriptTarget.Latest));
  return edges.filter(e => e?.startsWith(".") && !e.endsWith(".css"))
    .map(e => posix.join(posix.dirname(file), e.replace(/\.(ts|vue)$/, "")));
}

function cycles(graph) {
  const bad = [];
  for (const [file, deps] of Object.entries(graph)) {
    for (const dep of deps) {
      const seen = new Set();
      function reaches(n) {
        if (seen.has(n)) return false;
        seen.add(n);
        return n === file || !!graph[n]?.some(reaches);
      }
      if (reaches(dep)) bad.push(file + " -> " + dep);
    }
  }
  return bad.sort();
}

test("运行时导入图不允许新的循环和入口反引", () => {
  assert.deepEqual(cycles({a: ["b"], b: ["a"]}), ["a -> b", "b -> a"]);
  assert.deepEqual(imports("a.ts", 'import type {B} from "./b"; export {type C} from "./c"'), []);
  const sources = new Map(readdirSync("src", {recursive:true}).filter(f => /\.(ts|vue)$/.test(f))
    .map(f => {
      const name = f.replaceAll("\\", "/").replace(/\.(ts|vue)$/, "");
      const source = readFileSync("src/"+f,"utf8");
      return [name, f.endsWith(".vue") ? source.match(/<script[^>]*>([\s\S]*?)<\/script>/)[1] : source];
    }));
  const files = [...sources.keys()].sort();
  const graph = Object.fromEntries(files.map(f => [f, imports(f+".ts", sources.get(f))
    .map(dep => files.includes(dep + "/index") && !files.includes(dep) ? dep + "/index" : dep)]));
  if (process.env.PLAYGO_GRAPH) writeFileSync(process.env.PLAYGO_GRAPH, JSON.stringify(graph,null,2));
  const baseline = JSON.parse(readFileSync("tests/fixtures/cycles.json", "utf8"));
  const violations = [...new Set([...cycles(graph), ...Object.keys(graph)
    .filter(k => graph[k].includes("main") || (k !== "main" && graph[k].includes("app/start"))).map(k => k+" -> main")])].sort();
  assert.deepEqual(violations, baseline);
});

test("两份词典的键和参数一致", async () => {
  const { zh } = await import("../src/locales/zh.ts");
  const { en } = await import("../src/locales/en.ts");
  assert.deepEqual(Object.keys(en).sort(), Object.keys(zh).sort());
  const args = s => [...new Set(s.match(/\{\w+\}/g))].sort();
  for (const key of Object.keys(zh)) assert.deepEqual(args(en[key]), args(zh[key]), key);
});

test("界面层不在运行时拼接 HTML 或用未转义内容挂载组件", () => {
  const sources=readdirSync("src",{recursive:true}).filter(f=>/\.(ts|vue)$/.test(f));
  for(const f of sources){
    const code=readFileSync("src/"+f,"utf8");
    assert.doesNotMatch(code,/\.innerHTML\s*=|\.outerHTML\s*=|\.insertAdjacentHTML\(|\bv-html\s*=/,f);
  }
});

test("双语文案不携带 HTML 片段", async()=>{
  const {zh}=await import("../src/locales/zh.ts");
  const {en}=await import("../src/locales/en.ts");
  for(const dictionary of [zh,en]) for(const [key,value] of Object.entries(dictionary)){
    assert.doesNotMatch(value,/<\/?[a-z][^>]*>/i,key);
    assert.equal(value.split("**").length%2,1,key);
  }
});

test("应用只有一个挂载入口，临时视图只通过受管入口同步渲染", () => {
  const roots = [], renderers = [];
  for (const f of readdirSync("src", { recursive: true }).filter(f => /\.(ts|vue)$/.test(f))) {
    const path = f.replaceAll("\\", "/");
    const code = readFileSync("src/"+f, "utf8");
    for (const match of code.matchAll(/import\s*\{([^}]+)\}\s*from\s*["']vue["']/g)) {
      if (/\bcreateApp\b/.test(match[1])) roots.push(path);
      if (/\brender\b/.test(match[1])) renderers.push(path);
    }
    if (path !== "app/start.ts") assert.doesNotMatch(code, /\.mount\s*\(/, path);
  }
  assert.deepEqual(roots, ["app/start.ts"]);
  assert.deepEqual(renderers, ["ui/mount.ts"]);
});

test("页面控件的可见性、按下状态、文案和动作由 Vue 维护", () => {
  for (const file of ["app/start", "screens/menu", "screens/play", "screens/review",
    "board-scale", "record-import", "session", "exit"]) {
    const code = readFileSync("src/"+file+".ts", "utf8");
    assert.doesNotMatch(code, /(?:\.textContent|\.className|\.onclick)\s*=|\.click\(\)|\.classList\.(?:add|toggle|remove|contains)\(/,file);
    assert.doesNotMatch(code, /\.setAttribute\(["'](?:aria-pressed|aria-current|aria-busy)["']/,file);
    assert.doesNotMatch(code, /getElementById\(["'](?:nav-|btn-|rv-(?:open|hint|terr|next|slider|label|turn))/,file);
  }
});

test("全局基础与控件样式按次序引入，焦点和系统强制颜色可用", () => {
  const css = readFileSync("src/style.css", "utf8");
  const variables = readFileSync("src/styles/tokens.css","utf8");
  const rules = readFileSync("src/styles/controls.css","utf8");
  assert.ok(css.indexOf("tokens.css")>=0 && css.indexOf("tokens.css")<css.indexOf("controls.css"));
  for (const name of ["--control-radius","--control-height","--focus","--disabled-opacity","--jade"]) {
    assert.ok(variables.includes(name+":") && rules.includes("var("+name+")"));
  }
  assert.match(rules,/:focus-visible/);
  assert.match(rules,/forced-colors:\s*active/);
  assert.doesNotMatch(rules,/forced-color-adjust:\s*none/);
});

test("通用按钮复用 UiButton，开局选择不分开维护选中标记和语义", () => {
  const files=readdirSync("src",{recursive:true}).filter(f=>f.endsWith(".vue"));
  const used=new Set();
  for (const f of files) {
    const code=readFileSync("src/"+f,"utf8");
    if (code.includes("<UiButton")) used.add(f.replaceAll("\\","/").split("/").slice(0,-1).join("/"));
    assert.doesNotMatch(code,/<button\b(?:[^">]|"[^"]*")*?\sclass="(?:btn|nav-btn|icon-btn)\b/,f);
  }
  for (const group of ["app","ui","features/desk","features/play","features/review","features/practice"]) {
    assert.ok(used.has(group),group);
  }
  const form=readFileSync("src/features/desk/NewGame.vue","utf8");
  assert.match(form,/variant="choice"/);
  assert.doesNotMatch(form,/:aria-pressed|:class="\{ on:/);
});
