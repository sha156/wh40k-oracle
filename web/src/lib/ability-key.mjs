import { sha256 } from "@noble/hashes/sha2.js";
import { bytesToHex, utf8ToBytes } from "@noble/hashes/utils.js";

export function abilityKey(name, text) {
  const normalized = [name, text].map(value => value.trim().replace(/\s+/g, " ")).join("\n");
  return bytesToHex(sha256(utf8ToBytes(normalized)));
}
