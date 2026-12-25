import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import openapiTS, { astToString } from "openapi-typescript";

const read = name => JSON.parse(readFileSync("../contracts/" + name + ".json", "utf8"));
const api = read("openapi");
const schemas = api.components.schemas;
for (const [name, doc] of Object.entries(read("frames"))) {
  // OpenAPI 及每个帧的局部引用合并到同一个组件集合。
  const { $defs, ...root } = JSON.parse(JSON.stringify(doc, (k,v) => k === "default" && v === null ? undefined : v).replaceAll("#/$defs/", "#/components/schemas/"));
  for (const [key, schema] of Object.entries({ ...$defs, [name]: root })) {
    if (schemas[key] && JSON.stringify(schemas[key]) !== JSON.stringify(schema))
      throw new Error("契约重名 " + key);
    schemas[key] = schema;
  }
}
const target = "src/generated/api.ts";
const output = "// 自动生成。请运行 npm run contracts，勿手改。\n" +
  astToString(await openapiTS(api, { defaultNonNullable: false, alphabetize: true, commentHeader: "" }));
if (process.argv.includes("--check")) {
  if (readFileSync(target, "utf8").replaceAll("\r\n","\n") !== output)
    throw new Error(target + " 已过期，请运行 npm run contracts");
} else {
  mkdirSync("src/generated", {recursive:true});
  writeFileSync(target, output);
}

// 为接纳对局和分析数据的入口生成轻量检查。额外字段不作为可信输入使用。
const checks = new Map();
function check(s) {
  if (s.$ref) {
    const key = s.$ref.split("/").at(-1);
    if (!checks.has(key)) {

      checks.set(key, check(schemas[key]));
    }
    return key;
  }
  if (s.anyOf || s.oneOf) return "one(" + (s.anyOf || s.oneOf).map(check).join(",") + ")";
  if ("const" in s) return "values(" + JSON.stringify(s.const) + ")";
  if (s.enum) return "values(" + s.enum.map(v=>JSON.stringify(v)).join(",") + ")";
  switch(s.type) {
    case "array": return "list("+check(s.items)+")";
    case "object": {
      const fields = Object.entries(s.properties ?? {}).map(([k,field])=>
        JSON.stringify(k)+":"+(s.required?.includes(k)?check(field):"opt("+check(field)+")"));
      return "object({"+fields.join(",")+"}"+(typeof s.additionalProperties === "object" ? "," + check(s.additionalProperties) : "") + ")";
    }
    case "string": return "str("+(s.minLength || 0)+")";
    case "number": case "integer":
      return "num("+[s.type==="integer",s.minimum??"-Infinity",s.maximum??"Infinity"].join(",")+")";
    case "boolean": return "values(true,false)";
    case "null": return "values(null)";
    default: throw new Error("未处理的帧类型 "+JSON.stringify(s));
  }
}
const guards = ["WsEvent","SessionView","GameReply","ReviewControlReply","HintFrame","HintPosition","VariationFrame","TerritoryData","PracticeReply","ErrPayload","ReviewAnalysis","GameState"];
for (const key of guards) check({$ref:key});
const guardsTarget = "src/generated/guards.ts";
const code = "// 自动生成。请运行 npm run contracts，勿手改。\n" +
  'import { list, num, object, one, opt, str, values } from "../wire-check";\n' +
  [...checks].map(([k,expr])=> (guards.includes(k)?"export ":"")+"const "+k+" = "+expr+";\n").join("");
if (process.argv.includes("--check")) {
  if (readFileSync(guardsTarget,"utf8").replaceAll("\r\n","\n")!==code) throw new Error("帧校验已过期");
} else writeFileSync(guardsTarget,code);

const versionFile = "src/generated/protocol.ts";
if (!/^\d+$/.test(api.info.version)) throw new Error("协议版本须为整数");
const version = "// 自动生成。请运行 npm run contracts，勿手改。\nexport const protocol = " + api.info.version + ";\n";
if (process.argv.includes("--check")) {
  if (readFileSync(versionFile,"utf8").replaceAll("\r\n","\n")!==version) throw new Error("协议版本已过期");
} else writeFileSync(versionFile,version);
