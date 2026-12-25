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
