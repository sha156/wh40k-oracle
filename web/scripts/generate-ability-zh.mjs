// node web/scripts/generate-ability-zh.mjs <folder containing keys.json, NN.tsv and NN.zh.tsv>
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { abilityKey } from "../src/lib/ability-key.mjs";
import { seeds } from "./ability-seeds.mjs";
import { normalizeKeywords, validate } from "./ability-validation.mjs";

const folder = process.argv[2];
if (!folder) throw new Error("Supply the translation directory");
const read = file => readFileSync(join(folder, file), "utf8").replace(/^\uFEFF/, "");
const rows = file => read(file).split(/\r?\n/).filter(Boolean).map(line => line.split("\t"));
const keys = JSON.parse(read("keys.json"));
const index = JSON.parse(readFileSync(new URL("../../wiki/indexes/keywords.json", import.meta.url), "utf8"));
const terms = new Map(index.items.map(item => [item.base, item.nameZh]));
const unmatched = new Set();
const output = new Map();
let rejected = 0;

function add(id, title, english, name, description) {
  const hash = abilityKey(title, english);
  const error = validate(title, english, name, description);
  if (error) {
    console.warn(`${id} ${title}: ${error}`);
    rejected++;
    return;
  }
  if (output.has(hash)) throw new Error(`Duplicate source: ${id} ${title}`);
  output.set(hash, { name, description: normalizeKeywords(english, description, terms, unmatched) });
}

for (const { title, english, name, description } of seeds) add("seed", title, english, name, description);
const seen = new Set();
for (const batch of readdirSync(folder).filter(file => /^\d+\.zh\.tsv$/.test(file)).sort()) {
  const source = new Map();
  for (const [id, , title, text = ""] of rows(batch.replace(".zh.tsv", ".tsv"))) {
    const key = keys[id];
    if (!key || source.has(id) || key.id !== abilityKey(title, text) || key.id !== abilityKey(key.name, key.text)) {
      throw new Error(`Invalid source identity for ${batch} row ${id}`);
    }
    source.set(id, key);
  }
  const translations = rows(batch);
  for (const [id, name, description = "", extra] of translations) {
    if (!source.has(id) || seen.has(id) || !name || extra !== undefined) throw new Error(`Invalid ${batch} row ${id}`);
    seen.add(id);
    const key = source.get(id);
    add(id, key.name, key.text, name, description);
  }
  console.log(`${batch} ${translations.length}/${source.size}`);
}
const sorted = Object.fromEntries([...output].sort(([a], [b]) => a.localeCompare(b, "en")));
writeFileSync(new URL("../src/data/ability-zh.json", import.meta.url), JSON.stringify(sorted, null, 2) + "\n");
console.log(`${output.size} accepted, ${rejected} rejected, ${keys.length - seen.size} pending`);
for (const keyword of unmatched) console.warn(`No site term: ${keyword}`);
