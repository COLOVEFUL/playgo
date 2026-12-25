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
