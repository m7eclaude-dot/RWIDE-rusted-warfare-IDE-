"use strict";
const $ = id => document.getElementById(id);
const token = location.hash.slice(1) || sessionStorage.getItem("rwide") || "";
sessionStorage.setItem("rwide", token);
history.replaceState(null, "", "/");

let mod = "", file = "", dirty = false, files = [], schema = null, options = null, history_ = [], seeds = { sprite: 1, sfx: 1 };

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}
function toast(text) {
  $("toast").textContent = text;
  $("toast").style.display = "block";
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => ($("toast").style.display = "none"), 6000);
}
async function api(path, body) {
  const res = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    headers: { "X-Token": token, "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error);
  return data;
}
const q = params => "?" + new URLSearchParams(params);
function on(id, handler, event = "click") {
  $(id).addEventListener(event, async e => {
    const button = e.target.closest("button");
    if (button) button.disabled = true;
    try { await handler(e); } catch (err) { toast(err.message); }
    if (button) button.disabled = false;
  });
}
const needMod = () => { if (!mod) throw new Error("Create or pick a mod first."); };
const bytes = b64 => Uint8Array.from(atob(b64), c => c.charCodeAt(0));
function toB64(data) {
  let out = "";
  for (let i = 0; i < data.length; i += 32768) out += String.fromCharCode(...data.subarray(i, i + 32768));
  return btoa(out);
}
const textB64 = text => toB64(new TextEncoder().encode(text));
const write = (path, data, isNew = false) => api("file", { mod, path, data, new: isNew });

// ---------- mods and files ----------
async function loadMods(select) {
  const data = await api("mods");
  $("mods").replaceChildren(...data.mods.map(m => el("option", { textContent: m })));
  $("mods").title = data.workspace;
  mod = select || mod || data.mods[0] || "";
  $("mods").value = mod;
  await loadTree();
}
async function loadTree() {
  files = mod ? (await api("tree" + q({ mod }))).files : [];
  $("tree").replaceChildren(...files.map(path => {
    const li = el("li", { textContent: path, className: path === file ? "on" : "", tabIndex: 0 });
    li.dataset.path = path;
    li.onclick = () => openFile(path).catch(e => toast(e.message));
    li.onkeydown = e => e.key === "Enter" && li.onclick();
    return li;
  }));
  await check();
}
const keepChanges = () => !dirty || confirm("Discard unsaved changes?");
async function openFile(path) {
  if (!keepChanges()) return;
  const { data } = await api("file" + q({ mod, path }));
  file = path; dirty = false;
  for (const li of $("tree").children) li.classList.toggle("on", li.dataset.path === path);
  $("fileName").textContent = path;
  const ext = path.split(".").pop().toLowerCase();
  const isText = ["ini", "template", "txt", "md"].includes(ext);
  $("codeBox").hidden = $("gutter").hidden = !isText;
  $("preview").hidden = isText;
  show("editor");
  if (isText) {
    $("code").value = new TextDecoder().decode(bytes(data));
    paint();
  } else if (ext === "png") {
    const img = el("img", { src: "data:image/png;base64," + data, alt: path });
    const edit = el("button", { textContent: "Edit pixels" });
    edit.onclick = () => loadPixels(img.src, path);
    $("preview").replaceChildren(el("div", {}, img, el("p", {}, edit)));
  } else {
    const mime = ext === "ogg" ? "audio/ogg" : "audio/wav";
    $("preview").replaceChildren(el("audio", { controls: true, src: `data:${mime};base64,${data}` }));
  }
  await check();
}
async function save() {
  if (!file || $("codeBox").hidden) return;
  await write(file, textB64($("code").value));
  dirty = false;
  $("fileName").textContent = file;
  await check();
}
async function check() {
  if (!mod) return $("problems").replaceChildren();
  const editing = file && !$("codeBox").hidden;
  const { report } = await api("check", { mod, path: editing ? file : "", text: editing ? $("code").value : null });
  for (const li of $("tree").children)
    li.classList.toggle("bad", (report[li.dataset.path] || []).some(p => p.level === "error"));
  const list = Object.entries(report).flatMap(([path, found]) => found.map(p => ({ ...p, path })))
    .sort((a, b) => (b.path === file) - (a.path === file));
  $("problems").replaceChildren(...list.slice(0, 200).map(p => {
    const li = el("li", { className: p.level, textContent: `${p.path}:${p.line}  ${p.message}` });
    li.onclick = async () => { if (p.path !== file) await openFile(p.path); goLine(p.line); };
    return li;
  }));
  if (!list.length) $("problems").append(el("li", { textContent: "No problems found." }));
}
function goLine(n) {
  const code = $("code"), start = code.value.split("\n").slice(0, n - 1).join("\n").length + (n > 1);
  code.focus();
  code.setSelectionRange(start, start);
  code.scrollTop = Math.max(0, (n - 5) * 19.5);
  sync();
}

// ---------- editor ----------
const escapeHtml = s => s.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
function paint() {
  const lines = $("code").value.split("\n");
  $("highlight").innerHTML = lines.map(line => {
    const t = line.trim(), safe = escapeHtml(line);
    if (t.startsWith("#")) return `<span class="com">${safe}</span>`;
    if (t.startsWith("[")) return `<span class="sec">${safe}</span>`;
    const m = line.match(/^([^:]+:)(.*)$/);
    return m ? `<span class="key" style="color:var(--key)">${escapeHtml(m[1])}</span><span class="val" style="color:var(--val)">${escapeHtml(m[2])}</span>` : `<span class="comment" style="color:var(--comment)">${safe}</span>`;
  }).join("\n") + "\n\n";
  $("gutter").textContent = lines.map((_, i) => i + 1).join("\n") + "\n\n";
  sync();
}
function sync() {
  $("highlight").scrollTop = $("gutter").scrollTop = $("code").scrollTop;
  $("highlight").scrollLeft = $("code").scrollLeft;
}
let matches = [], chosen = 0;
function context() {
  const before = $("code").value.slice(0, $("code").selectionStart);
  const line = before.slice(before.lastIndexOf("\n") + 1);
  const section = [...before.matchAll(/^\s*\[([^\]]+)\]/gm)].pop();
  const name = section ? section[1] : "";
  return { line, before, family: name.startsWith("global_resource") ? "global_resource" : name.split("_")[0] };
}
function hint() {
  const { line, family } = context();
  const key = line.split(":")[0].trim();
  const info = schema.keys[key];
  $("docLine").textContent = info ? `${key}${info.type ? " (" + info.type + ")" : ""}: ${info.doc}` : "";
  matches = /^[A-Za-z_]{2,}$/.test(line)
    ? (schema.sections[family] || []).filter(k => k.toLowerCase().startsWith(line.toLowerCase()) && k !== line).slice(0, 30) : [];
  chosen = 0;
  drawComplete();
}
function drawComplete() {
  const box = $("complete");
  box.hidden = !matches.length;
  if (!matches.length) return;
  const { before, line } = context();
  const row = before.split("\n").length;
  box.style.top = Math.max(0, Math.min(8 + row * 19.5 - $("code").scrollTop, $("codeBox").clientHeight - 195)) + "px";
  box.style.left = 8 + line.length * 7.8 + 16 - $("code").scrollLeft + "px";
  box.replaceChildren(...matches.map((k, i) => {
    const li = el("li", { textContent: k, className: i === chosen ? "on" : "" });
    li.onmousedown = e => { e.preventDefault(); accept(i); };
    return li;
  }));
  box.children[chosen].scrollIntoView({ block: "nearest" });
}
function insert(text) { $("code").focus(); document.execCommand("insertText", false, text); }
function accept(i) {
  const { line } = context(), key = matches[i];
  matches = []; drawComplete();
  $("code").setSelectionRange($("code").selectionStart - line.length, $("code").selectionStart);
  insert(key + ": ");
}
let timer;
$("code").addEventListener("input", () => {
  dirty = true;
  $("fileName").textContent = file + " •";
  paint(); hint();
  clearTimeout(timer);
  timer = setTimeout(() => check().catch(e => toast(e.message)), 500);
});
$("code").addEventListener("scroll", sync);
$("code").addEventListener("click", hint);
$("code").addEventListener("blur", () => { matches = []; drawComplete(); });
$("code").addEventListener("keydown", e => {
  if (!matches.length) { if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); insert("    "); } return; }
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    chosen = (chosen + (e.key === "ArrowDown" ? 1 : matches.length - 1)) % matches.length;
    drawComplete();
  } else if (e.key === "Enter" || e.key === "Tab") { e.preventDefault(); accept(chosen); }
  else if (e.key === "Escape") { matches = []; drawComplete(); }
});
document.addEventListener("keydown", e => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save().catch(x => toast(x.message)); }
});
window.addEventListener("beforeunload", e => { if (dirty) e.preventDefault(); });

// ---------- Java design ----------
function javaSyntaxHelp() {
  return [
    "Key: value      - INI key-value pair",
    "Section: [name] - Section header (core, graphics, attack, etc.)",
    "Comment: # comment - Whole line comment",
    "Boolean: true/false",
    "Number: integer or float",
    "Enum: choice from allowed set",
    "",
    "Example unit:",
    "// A tank unit",
    "[core]",
    "name: my_tank",
    "displayText: My Tank",
    "price: 500",
    "maxHp: 320",
    "[graphics]",
    "image: my_tank.png",
    "teamColoringMode: pureGreen",
    "[attack]",
    "canAttack: true",
    "maxAttackRange: 140",
    "shootDelay: 75"
  ];
}
function compileJava() {
  const code = $("javaCode").value;
  const lines = code.split("\n");
  const sections = {};
  let currentSection = null;
  const errors = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (!line || line.startsWith("//")) continue;
    if (line.startsWith("#")) { errors.push({line: i+1, message: "Comments must be whole lines, not after values"}); continue; }
    const sectionMatch = line.match(/^\\s*\\[([^\\]]+)\\]$/);
    if (sectionMatch) {
      currentSection = sectionMatch[1];
      sections[currentSection] = [];
      continue;
    }
    const kvMatch = line.match(/^([^:]+):(.*)$/);
    if (kvMatch && currentSection) {
      const key = kvMatch[1].trim();
      const val = kvMatch[2].trim();
      sections[currentSection].push({key, val});
    } else if (kvMatch) {
      errors.push({line: i+1, message: `Key outside section: ${line}`});
    }
  }
  // Build INI text
  let ini = "";
  for (const [sec, entries] of Object.entries(sections)) {
    ini += `\n[${sec}]\n`;
    for (const {key, val} of entries) {
      ini += `${key}: ${val}\n`;
    }
  }
  // Validate with checker
  try {
    const { data } = await api("check", { mod, path: "", text: ini });
    const problems = Object.values(data.report).flat();
    if (problems.length > 0) {
      const problemList = problems.slice(0, 50).map(p => `${p.path}:${p.line} ${p.message}`).join("\n");
      $("javaOut").innerHTML = `<pre style="color:red">Errors found:\n${problemList}</pre>`;
    } else {
      $("javaOut").innerHTML = `<pre style="color:green">Valid INI generated!${ini}</pre>`;
    }
  } catch (e) {
    $("javaOut").innerHTML = `<pre style="color:red">${e.message}</pre>`;
  }
}
function connectVSCode() {
  const ws = $("vscodeWorkspace").value;
  if (!ws) return toast("Enter workspace path");
  fetch("/api/vscode_connect", {
    method: "POST",
    headers: { "X-Token": token, "Content-Type": "application/json" },
    body: JSON.stringify({ workspace: ws })
  }).then(r => r.json()).then(d => {
    if (d.ok) toast("VSCode connection initiated: " + d.addr);
    else toast("Error: " + (d.error||"unknown"));
  }).catch(e => toast("VSCode connect failed: " + e.message));
}
function openVSCode() {
  const ws = $("vscodeWorkspace").value;
  if (!ws) return toast("Enter workspace path");
  const url = `vscode://file/${ws}`;
  window.open(url, "_blank").focus();
}

// ---------- tabs and forms ----------
const TABS = { editor: "Editor", unit: "Unit wizard", sprites: "Sprites", pixel: "Pixel editor", projectile: "Projectiles", sfx: "SFX", balance: "Balance", ai: "AI", java: "Java design" };
function show(name) {
  for (const id in TABS) $("view-" + id).hidden = id !== name;
  for (const b of $("tabs").children) b.classList.toggle("on", b.dataset.tab === name);
  if (name === "java") compileJava();
  if (name === "vscode") {}
}
function form(id, fields) {
  $(id).replaceChildren(...fields.map(([name, value, choices]) => {
    const input = choices
      ? el("select", {}, ...choices.map(c => el("option", { textContent: c })))
      : el("input", { type: typeof value === "number" ? "number" : name === "colour" ? "color" : "text", step: "any" });
    input.name = name;
    input.value = value;
    return el("label", { textContent: name }, input);
  }));
}
const read = id => Object.fromEntries([...$(id).querySelectorAll("input,select")].map(i => [i.name, i.type === "number" ? Number(i.value) : i.value]));
const UNIT_FIELDS = () => [["archetype", "tank", Object.keys(options.archetypes)], ["name", "my_unit"], ["title", ""], ["description", ""], ["kind", "tank", options.kinds],
  ["style", "military", options.styles], ["shot", "shell", options.shots], ["hp", 320], ["price", 500], ["damage", 40],
  ["delay", 75], ["range", 140], ["speed", 1], ["size", 40], ["area", 0], ["barrels", 1], ["techLevel", 1],
  ["hitsAir", "false", ["false", "true"]]];
function fillUnit(spec) {
  for (const input of $("unitForm").querySelectorAll("input,select"))
    if (spec[input.name] !== undefined) input.value = spec[input.name];
}

const figure = (b64, label) => el("figure", {}, el("img", { src: "data:image/png;base64," + b64, alt: label }), el("figcaption", { textContent: label }));
let sprite = null, shot = null;
async function genSprite() {
  sprite = await api("sprite", { ...read("spriteForm"), seed: seeds.sprite });
  const names = { "": "body", _turret: "turret", _wreck: "wreck" };
  $("spriteOut").replaceChildren(...Object.entries(sprite.images).map(([k, v]) =>
    figure(v, names[k] + (k === "" && sprite.frames > 1 ? ` (${sprite.frames} frames)` : ""))));
}
async function playSfx() {
  const { data } = await api("sfx", { ...read("sfxForm"), seed: seeds.sfx });
  await new Audio("data:audio/wav;base64," + data).play();
  return data;
}
function askName(label, fallback) {
  const name = prompt(label, fallback);
  return name && name.trim().replace(/[^\w./-]+/g, "_");
}
async function saveNew(path, data) {
  try { await write(path, data, true); }
  catch (e) {
    if (!/already exists/.test(e.message) || !confirm(path + " exists. Replace it?")) throw e;
    await write(path, data);
  }
  await loadTree();
  toast("Saved " + path);
}

// ---------- pixel editor ----------
const canvas = $("pixel"), ctx = canvas.getContext("2d", { willReadFrequently: true });
let undo = [], pixelPath = "new_sprite.png", drawing = false;
function setCanvas(w, h) {
  canvas.width = w; canvas.height = h; undo = [];
  const zoom = Math.max(2, Math.floor(Math.min(640 / w, 480 / h)));
  canvas.style.width = w * zoom + "px";
  canvas.style.height = h * zoom + "px";
}
function loadPixels(src, path) {
  const img = new Image();
  img.onload = () => { setCanvas(img.width, img.height); ctx.drawImage(img, 0, 0); pixelPath = path; show("pixel"); };
  img.src = src;
}
function paintPixel(x, y, tool) {
  // animated sheets are a strip of square frames: mirror inside the frame being drawn
  const frame = canvas.width % canvas.height === 0 ? canvas.height : canvas.width;
  const start = x - (x % frame);
  const xs = $("pxMirror").checked ? [x, start + frame - 1 - (x - start)] : [x];
  for (const px of xs) {
    if (tool === "eraser") ctx.clearRect(px, y, 1, 1);
    else { ctx.fillStyle = $("pxColour").value; ctx.fillRect(px, y, 1, 1); }
  }
}
function flood(x, y) {
  const image = ctx.getImageData(0, 0, canvas.width, canvas.height), d = image.data, w = canvas.width;
  const at = (x, y) => d.slice((y * w + x) * 4, (y * w + x) * 4 + 4).join();
  const target = at(x, y), n = parseInt($("pxColour").value.slice(1), 16);
  const fill = [n >> 16, (n >> 8) & 255, n & 255, 255];
  if (target === fill.join()) return;
  const stack = [[x, y]];
  while (stack.length) {
    const [cx, cy] = stack.pop();
    if (cx < 0 || cy < 0 || cx >= w || cy >= canvas.height || at(cx, cy) !== target) continue;
    d.set(fill, (cy * w + cx) * 4);
    stack.push([cx + 1, cy], [cx - 1, cy], [cx, cy + 1], [cx, cy - 1]);
  }
  ctx.putImageData(image, 0, 0);
}
function pointer(e) {
  const box = canvas.getBoundingClientRect();
  const x = Math.floor((e.clientX - box.left) * canvas.width / box.width);
  const y = Math.floor((e.clientY - box.top) * canvas.height / box.height);
  if (x < 0 || y < 0 || x >= canvas.width || y >= canvas.height) return;
  const tool = $("pxTool").value;
  if (tool === "picker") {
    const [r, g, b] = ctx.getImageData(x, y, 1, 1).data;
    $("pxColour").value = "#" + [r, g, b].map(v => v.toString(16).padStart(2, "0")).join("");
  } else if (tool === "fill") flood(x, y);
  else paintPixel(x, y, tool);
}
canvas.addEventListener("pointerdown", e => {
  undo.push(ctx.getImageData(0, 0, canvas.width, canvas.height));
  if (undo.length > 50) undo.shift();
  drawing = true; canvas.setPointerCapture(e.pointerId); pointer(e);
});
canvas.addEventListener("pointermove", e => drawing && !["fill", "picker"].includes($("pxTool").value) && pointer(e));
canvas.addEventListener("pointerup", () => (drawing = false));

// ---------- AI ----------
function say(role, text) {
  const box = el("div", { className: "msg " + role, textContent: text });
  $("chatLog").append(box);
  $("chatLog").scrollTop = 1e9;
  return box;
}
async function send() {
  const text = $("chatInput").value.trim();
  if (!text) return;
  const content = $("withFile").checked && file && !$("codeBox").hidden
    ? `${text}\n\nFile ${file}:\n\`\`\`ini\n${$("code").value}\n\`\`\`` : text;
  $("chatInput").value = "";
  say("user", text);
  const wait = say("assistant", "Thinking… (slow on CPU, first reply loads the model)");
  history_.push({ role: "user", content });
  try {
    const { reply } = await api("chat", { messages: history_, role: $("role").value, model: $("model").value });
    history_.push({ role: "assistant", content: reply });
    wait.textContent = reply;
  } catch (e) { history_.pop(); wait.remove(); $("chatInput").value = text; throw e; }
}
async function aiStatus() {
  const data = await api("ai");
  $("aiState").textContent = data.running ? `AI ready: ${data.models.length} model(s)` : "AI off: Ollama not running";
  $("role").replaceChildren(...data.roles.map(r => el("option", { textContent: r })));
  $("model").replaceChildren(el("option", { value: "", textContent: "auto" }), ...data.models.map(m => el("option", { textContent: m })));
}

// ---------- wiring ----------
on("mods", async () => { if (!keepChanges()) return ($("mods").value = mod); mod = $("mods").value; file = ""; dirty = false; $("code").value = ""; paint(); await loadTree(); }, "change");
on("newMod", async () => { const title = prompt("Mod name"); if (title && keepChanges()) { dirty = false; file = ""; const r = await api("mods", { title }); await loadMods(r.mod); } });
on("javaTab", async () => { show("java"); });
on("vscodeTab", async () => { show("vscode"); });
on("importMod", () => $("importFile").click());
on("importFile", async () => {
  const picked = $("importFile").files[0];
  if (!picked) return;
  const data = toB64(new Uint8Array(await picked.arrayBuffer()));
  const r = await api("import", { data, name: picked.name.replace(/\.[^.]+$/, "") });
  $("importFile").value = ""; file = "";
  await loadMods(r.mod);
}, "change");
on("exportMod", async () => { needMod(); await save(); const r = await api("pack", { mod }); toast(`Exported to ${r.path}` + (r.errors ? ` — warning: ${r.errors} error(s) still in the mod` : "")); });
on("newFile", async () => { needMod(); const path = askName("File path (for example units/tank/tank.ini)", "units/new/new.ini"); if (!path) return; await write(path, textB64("[core]\n"), true); await loadTree(); await openFile(path); });
on("newFolder", async () => { needMod(); const name = askName("Folder name", "new_folder"); if (!name) return; const path = `units/${name}`; await api("file", { mod, path, new: true }); await loadTree(); await openFile(path); });
on("delFile", async () => { if (!file || !confirm("Delete " + file + "?")) return; await api("delete", { mod, path: file }); file = ""; dirty = false; $("code").value = ""; paint(); $("fileName").textContent = "No file open"; await loadTree(); });
on("save", save);
on("aiFix", async () => {
  if (!file || $("codeBox").hidden) throw new Error("Open a unit file first.");
  toast("The AI is working. This can take a few minutes on CPU.");
  const target = file, r = await api("fix", { mod, path: file, text: $("code").value, model: $("model").value });
  if (!r.before) return toast("Nothing to fix.");
  if (!r.improved) return toast("The AI did not produce a better file, so nothing changed.");
  if (file !== target) return toast("You switched files, so the fix was not applied.");
  if (!confirm(`Apply the AI fix? Problems: ${r.before} → ${r.after}. Ctrl+Z undoes it.`)) return;
  $("code").focus(); $("code").select(); insert(r.text);
});
on("aiDesign", async () => { if (!$("idea").value.trim()) throw new Error("Describe the unit first."); toast("Designing…"); const { spec } = await api("design", { idea: $("idea").value, model: $("model").value }); fillUnit(spec); toast("Stats filled in. Check them, then create the unit."); });
on("makeUnit", async () => { needMod(); const r = await api("unit", { mod, spec: read("unitForm") }); await loadTree(); await openFile(r.path); });
on("genSprite", genSprite);
on("rollSprite", async () => { seeds.sprite++; await genSprite(); });
on("saveSprite", async () => {
  needMod();
  if (!sprite) await genSprite();
  const name = askName("Save as (no extension)", "units/sprites/" + read("spriteForm").kind);
  if (name) for (const [suffix, data] of Object.entries(sprite.images)) await saveNew(name + suffix + ".png", data);
});
on("genShot", async () => { shot = await api("projectile", read("shotForm")); $("shotOut").replaceChildren(figure(shot.image, shot.name)); $("shotIni").textContent = shot.ini; });
on("saveShot", async () => {
  needMod();
  if (!file.endsWith(".ini")) throw new Error("Open the unit .ini that should get this projectile first.");
  shot = await api("projectile", read("shotForm"));
  if ($("code").value.includes(`[projectile_${shot.name}]`)) throw new Error("That projectile name is already in this file.");
  const folder = file.includes("/") ? file.slice(0, file.lastIndexOf("/") + 1) : "";
  await saveNew(folder + shot.name + ".png", shot.image);
  show("editor");
  $("code").focus(); $("code").setSelectionRange($("code").value.length, $("code").value.length);
  insert("\n" + shot.ini);
});
on("genSfx", playSfx);
on("rollSfx", async () => { seeds.sfx++; await playSfx(); });
on("saveSfx", async () => { needMod(); const data = await playSfx(); const name = askName("Save as (no extension)", "sounds/" + read("sfxForm").kind); if (name) await saveNew(name + ".wav", data); });
on("pxNew", () => { setCanvas(Math.min(256, +$("pxW").value || 40), Math.min(256, +$("pxH").value || 40)); pixelPath = "new_sprite.png"; });
on("pxTool", async e => {
  const tool = $("pxTool").value;
  if (tool === "bg-remover") {
    const img = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const data = img.data;
    for (let i = 0; i < data.length; i += 4) {
      const alpha = data[i + 3];
      if (alpha < 128) {
        data[i] = 0;      // R
        data[i + 1] = 0;  // G
        data[i + 2] = 0;  // B
        data[i + 3] = 0;  // A - make transparent black
      }
    }
    ctx.putImageData(img, 0, 0);
  }
});

