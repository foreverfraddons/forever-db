// A small reader for Lua table literals as WoW writes them (SavedVariables) and as ForeverDB ships them.
// Tables with only positional values become arrays; anything keyed becomes an object.
"use strict";

function parseValue(src, pos = 0) {
  let i = pos;
  const n = src.length;
  function ws() {
    for (;;) {
      while (i < n && /\s/.test(src[i])) i++;
      if (src[i] === "-" && src[i + 1] === "-") { while (i < n && src[i] !== "\n") i++; } else return;
    }
  }
  function str() {
    const q = src[i++];
    let out = "";
    while (i < n && src[i] !== q) {
      if (src[i] === "\\") {
        const c = src[++i];
        if (c === "n") out += "\n"; else if (c === "t") out += "\t"; else if (c === "r") out += "\r";
        else if (/\d/.test(c)) { let d = c; while (d.length < 3 && /\d/.test(src[i + 1])) d += src[++i]; out += String.fromCharCode(Number(d)); }
        else out += c;
        i++;
      } else out += src[i++];
    }
    i++;
    return out;
  }
  function value() {
    ws();
    const c = src[i];
    if (c === "{") return table();
    if (c === '"' || c === "'") return str();
    const m = /^(-?0x[0-9a-fA-F]+|-?\d+\.?\d*(?:[eE][-+]?\d+)?|-?\.\d+|true|false|nil|[A-Za-z_][A-Za-z0-9_]*)/.exec(src.slice(i, i + 64));
    if (!m) throw new Error("unexpected '" + c + "' at " + i);
    i += m[0].length;
    if (m[0] === "true") return true;
    if (m[0] === "false") return false;
    if (m[0] === "nil") return null;
    const num = Number(m[0]);
    return Number.isNaN(num) ? m[0] : num;
  }
  function table() {
    i++;
    const arr = [];
    let obj = null;
    for (;;) {
      ws();
      if (src[i] === "}") { i++; break; }
      let key;
      if (src[i] === "[") {
        i++; key = value(); ws(); i++; ws(); i++;                 // ] =
      } else {
        const m = /^([A-Za-z_][A-Za-z0-9_]*)\s*=(?!=)/.exec(src.slice(i, i + 80));
        if (m) { key = m[1]; i += m[0].length; }
      }
      const v = value();
      if (key === undefined) arr.push(v); else { obj = obj || {}; obj[key] = v; }
      ws();
      if (src[i] === "," || src[i] === ";") i++;
    }
    if (!obj) return arr;
    arr.forEach((v, k) => { obj[k + 1] = v; });
    return obj;
  }
  const v = value();
  return { value: v, end: i };
}

const parse = (src) => parseValue(src, 0).value;

// one top-level "Name = { ... }" block of a SavedVariables file, as text
function block(text, name) {
  const m = new RegExp("^" + name + "\\s*=\\s*\\{[\\s\\S]*?^\\}\\s*$", "m").exec(text);
  return m ? m[0].trimEnd() : null;
}
// drop a top-level key (tab-indented, as WoW writes it) from a block
function dropKey(blockText, key) {
  return blockText.replace(new RegExp('^\\t\\["' + key + '"\\] = (\\{\\r?\\n[\\s\\S]*?^\\t\\}|\\{\\}|[^\\r\\n]*),\\r?\\n', "m"), "");
}

module.exports = { parse, parseValue, block, dropKey };
