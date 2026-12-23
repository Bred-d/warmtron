// The browser microwave. Some faults damage the file's bytes, others its
// raw pixels, then it shows whatever comes up. Nothing is uploaded.
"use strict";

const $ = id => document.getElementById(id);
const FAULTS = [
  ["corrupt", "Bit Rot", "🦠", "random bits flip", "#e146ff", "Random bits flip inside the file."],
  ["mosh", "Datamosh", "🌊", "motion smears the picture", "#ff50a0", "The keyframes are gone, so movement drags the old picture around."],
  ["bend", "Sound Engineer", "🎚️", "audio effects on pixels", "#50c8ff", "Echo, hum and tremolo, applied to a photo."],
  ["swap", "Identity Crisis", "🎭", "hear your picture", "#ffa03c", "Opened as the wrong type. This is what the fruit sounds like."],
  ["cutoff", "Bad Download", "📶", "stops at 63%", "#78a0ff", "The rest never arrived."],
  ["sectors", "Bad Sectors", "💽", "a hard drive's last day", "#ff463c", "Blocks get swapped, repeated and blanked."],
  ["copy", "1000th Copy", "📠", "saved again and again", "#dce6d2", "Saved and reopened until it falls apart."],
  ["leak", "Cross-Contamination", "🧫", "another file gets in", "#78ff5a", "Another file's data leaks into it."],
  ["stride", "Off By One", "📐", "read out of line", "#ffeb50", "Every row is read slightly too long."],
  ["halflife", "Half-Life", "☢️", "keeps rotting after", "#96ff28", "The copy keeps rotting by itself. This is a few minutes in."],
];
const NAME = Object.fromEntries(FAULTS.map(f => [f[0], f]));

// ---------------------------------------------------------------- damage
const rnd = (a, b) => a + Math.random() * (b - a);
const int = (a, b) => Math.floor(rnd(a, b));
const doneness = s => 1.5 * (1 - Math.exp(-s / 23));

const blobOf = (cv, type, q) => new Promise(r => cv.toBlob(r, type, q));
const bytesOf = async b => new Uint8Array(await b.arrayBuffer());

function board(w, h) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  return c;
}

async function open(blob) {
  const url = URL.createObjectURL(blob);
  try {
    const im = new Image();
    im.src = url;
    await im.decode();
    const c = board(im.naturalWidth, im.naturalHeight);
    c.getContext("2d").drawImage(im, 0, 0);
    return c;
  } finally { URL.revokeObjectURL(url); }
}

function scanStart(b) {                 // walk the JPEG's segments to where the picture data begins
  let i = 2;
  while (i + 4 < b.length && b[i] === 0xff && b[i + 1] !== 0xda) i += 2 + (b[i + 2] << 8 | b[i + 3]);
  return i + 2 + (b[i + 2] << 8 | b[i + 3]);
}

function flipBits(b, n) {
  const from = scanStart(b);
  let first = -1, hit = 0;
  for (let k = 0; k < n; k++) {
    const i = int(from + (b.length - from) / 25, b.length - 2);
    if (b[i] === 0xff || b[i - 1] === 0xff) continue;     // leave markers alone or it won't open
    const v = b[i] ^ 1 << int(0, 8);
    b[i] = v === 0xff ? 0xfe : v;
    if (first < 0 || i < first) first = i;
    hit++;
  }
  return { hit, first };
}

// Raw pixel buffers, three bytes a pixel, the same as the desktop version.
function rgb(cv) {
  const d = cv.getContext("2d").getImageData(0, 0, cv.width, cv.height).data, out = new Uint8Array(cv.width * cv.height * 3);
  for (let i = 0, j = 0; i < d.length; i += 4) { out[j++] = d[i]; out[j++] = d[i + 1]; out[j++] = d[i + 2]; }
  return out;
}
function unrgb(b, w, h) {
  const c = board(w, h), g = c.getContext("2d"), im = g.createImageData(w, h);
  for (let i = 0, j = 0; j < im.data.length; j += 4) { im.data[j] = b[i++]; im.data[j + 1] = b[i++]; im.data[j + 2] = b[i++]; im.data[j + 3] = 255; }
  g.putImageData(im, 0, 0);
  return c;
}

const RAW = {
  bend(b, w, h, d) {
    const row = w * 3, n = b.length, m = Math.min(d * 1.3, 1.4), out = new Uint8Array(n);
    const lag = [0, 0, 0].map(() => int(.04 * h, .16 * h) * row + int(1, row)), gain = lag.map(() => (.28 + .3 * m) * rnd(.6, 1));
    const trem = Math.PI * 2 / (n * rnd(.05, .2)), gate = Math.PI * 2 / (n * rnd(.3, .8)), hum = Math.PI * 2 / (row / rnd(3, 9) + .37);
    for (let i = 0; i < n; i++) {
      let x = (b[i] - 128) * (1 - .18 * m);
      for (let k = 0; k < 3; k++) if (i >= lag[k]) x += gain[k] * (b[i - lag[k]] - 128);
      x *= 1 + .55 * m * Math.sin(i * trem);
      x += 62 * m * Math.max(Math.sin(i * gate), 0) * Math.sin(i * hum) + 128;
      out[i] = m > .75 ? x & 255 : Math.max(0, Math.min(255, x));
    }
    return out;
  },
  sectors(b, w, h, d) {
    const size = Math.floor(b.length / 260) + 1, n = Math.floor(b.length / size), src = b.slice();
    for (let k = 0; k < Math.max(n * .42 * Math.min(d, 1.3), 2); k++) {
      const i = int(0, n), j = int(0, n), L = Math.min(int(1, n / 18), n - Math.max(i, j)) * size, kind = Math.random();
      if (kind < .5) b.set(src.subarray(j * size, j * size + L), i * size);
      else if (kind < .68) b.fill(0, i * size, i * size + L);
      else if (kind < .85) for (let q = 0; q < L; q += size) b.set(src.subarray(j * size, j * size + size), i * size + q);
      else { const x = int(1, 255); for (let q = i * size; q < i * size + L; q++) b[q] = src[q] ^ x; }
    }
    return b;
  },
  stride(b, w, h, d) {
    const row = w * 3, n = b.length, m = Math.min(d * 1.3, 1.4), out = new Uint8Array(n);
    const off = (Math.random() < .5 ? -1 : 1) * (1 + Math.floor(m * w * .018)) * 3 + int(1, 3), start = h * Math.max(.42 - .5 * m, 0);
    for (let y = 0; y < h; y++) {
      const lean = y > start ? Math.round((y - start) * off) : 0;
      for (let x = 0; x < row; x++) out[y * row + x] = b[(((y * row + x + lean) % n) + n) % n];
    }
    return out;
  },
  leak(b, w, h, d, file) {
    for (let k = 0; k < 3 + 11 * d; k++) {
      const L = int(b.length * .008, b.length * .085), at = int(0, b.length - L), from = int(0, file.length);
      for (let i = 0; i < L; i++) b[at + i] = file[(from + i) % file.length];
    }
    return b;
  },
  mosh(b, w, h, d) {                    // blocks keep following movement that belongs to another picture
    let src = b;
    const s = Math.max(Math.round(w / 50), 8), p = [0, 0, 0, 0].map(() => rnd(0, 6));
    for (let pass = 0; pass < 3 + 9 * d; pass++) {
      const out = new Uint8Array(src.length), a = pass * .35;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const gx = Math.floor(x / s), gy = Math.floor(y / s);
        const X = Math.max(0, Math.min(w - 1, x + Math.round((Math.sin(gx * .33 + p[0] + a) + Math.sin(gy * .4 + p[1])) * s * .42)));
        const Y = Math.max(0, Math.min(h - 1, y + Math.round((Math.cos(gx * .31 + p[2]) + Math.sin(gy * .29 + p[3] - a)) * s * .42)));
        const i = (y * w + x) * 3, j = (Y * w + X) * 3;
        out[i] = src[j]; out[i + 1] = src[j + 1]; out[i + 2] = src[j + 2];
      }
      src = out;
    }
    return src;
  },
};

async function photocopy(cv, times) {
  let c = cv;
  for (let i = 0; i < times; i++) {
    const n = board(c.width, c.height), g = n.getContext("2d");
    g.filter = "contrast(1.06) saturate(1.05)";
    g.drawImage(c, rnd(-1, 1), rnd(-1, 1), c.width + rnd(0, 2), c.height + rnd(0, 2));
    c = await open(await blobOf(n, "image/jpeg", rnd(.02, .2)));
  }
  return c;
}

function wav(b, w) {                    // pixels played as samples
  const rate = 44100, n = Math.min(b.length, rate * 8), v = new DataView(new ArrayBuffer(44 + n * 2));
  [0x52494646, 0, 0x57415645, 0x666d7420].forEach((x, i) => v.setUint32(i * 4, x));
  v.setUint32(4, 36 + n * 2, true); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  v.setUint32(36, 0x64617461); v.setUint32(40, n * 2, true);
  let mean = 128;
  for (let i = 0; i < n; i++) { mean += (b[i] - mean) * .002; v.setInt16(44 + i * 2, (b[i] - mean) * 80, true); }
  return new Blob([v], { type: "audio/wav" });
}

async function ruin(src, mode, d) {     // src: a clean canvas. Gives back the picture, the file and the numbers.
  const w = src.width, h = src.height, jpg = await bytesOf(await blobOf(src, "image/jpeg", .9));
  const jpeg = async (b, info) => {
    const blob = new Blob([b], { type: "image/jpeg" });
    try { return { view: await open(blob), blob, ext: "jpg", info: { ...info, opens: "yes, sadly" } }; }
    catch { return { view: null, blob, ext: "jpg", info: { ...info, opens: "no. nice" } }; }
  };
  if (mode === "corrupt" || mode === "halflife") {
    const b = jpg.slice(), r = flipBits(b, mode === "halflife" ? 2 : 2 + d * 14);
    if (d > 1.25 && mode === "corrupt") for (let i = 0; i < 48; i++) b[i] = int(0, 256);    // cooked to death
    return jpeg(b, { "bytes wrecked": r.hit, "first hit": "0x" + Math.max(r.first, 0).toString(16).toUpperCase() });
  }
  if (mode === "cutoff") {
    const keep = Math.floor(jpg.length * Math.max(.85 - .5 * d, .2)), b = new Uint8Array(keep + 2);
    b.set(jpg.subarray(0, keep)); b.set([0xff, 0xd9], keep);
    return jpeg(b, { "bytes missing": (jpg.length - keep).toLocaleString("en") });
  }
  if (mode === "swap") {
    const blob = wav(rgb(src), w), px = new Uint8Array(w * h * 3);
    for (let i = 0; i < px.length; i++) px[i] = jpg[i % jpg.length];
    return { view: unrgb(px, w, h), blob, ext: "wav", info: { "is now": "a sound", opens: "press play" } };
  }
  const view = mode === "copy" ? await photocopy(src, Math.round(5 + 26 * d)) : unrgb(RAW[mode](rgb(src), w, h, d, jpg), w, h);
  return { view, blob: await blobOf(view, "image/png"), ext: "png", info: { opens: "yes, sadly" } };
}

function wrecked(a, b) {                // share of pixels that visibly changed
  if (!b || a.width !== b.width || a.height !== b.height) return null;
  const x = rgb(a), y = rgb(b);
  let n = 0;
  for (let i = 0; i < x.length; i += 3) if (Math.max(Math.abs(x[i] - y[i]), Math.abs(x[i + 1] - y[i + 1]), Math.abs(x[i + 2] - y[i + 2])) > 12) n++;
  return Math.round(n / (x.length / 3) * 100) + "%";
}

// ---------------------------------------------------------------- the oven
const oven = $("oven"), food = $("food"), doors = [];
let clean = null, name = "fruit", mode = "corrupt", secret = false, result = null, resultUrl = null;
let doorAt = 0, doorTo = 0, cooking = false, busy = false, left = 0, cooked = 0, entry = "", angle = 0, high = false;
let word = "", wordUntil = 0, rotAt = 0, glitchAt = 0, previewAt = 0, bits = [];
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

const place = (el, [x, y, w, h]) => Object.assign(el.style, { left: x + "%", top: y + "%", width: w + "%", height: h + "%" });
place($("cavity"), LAYOUT.cavity);
place($("screen"), LAYOUT.screen);
for (let i = 0; i < 8; i++) {
  const im = new Image();
  im.src = `img/door${i}.webp`; im.alt = ""; im.draggable = false;
  $("doors").append(im); doors.push(im);
}
const KEYS = { recipe: "Next disaster", surprise: "Surprise me", 30: "Add 30 seconds", metal: "Maximum power", stop: "Stop", start: "Start", open: "Open" };
for (const [k, box] of Object.entries(LAYOUT.keys)) {
  const b = document.createElement("button");
  b.type = "button"; b.ariaLabel = KEYS[k] || k; b.onclick = () => press(k);
  place(b, box); $("keys").append(b);
}

const snd = {};
for (const n of ["hum", "door_open", "door_close", "key", "glitch", "plop", "done"]) { snd[n] = new Audio(`snd/${n}.mp3`); snd[n].preload = "none"; }
snd.hum.loop = true;
function play(n, vol = .5) { const s = snd[n]; s.volume = vol; s.currentTime = 0; s.play().catch(() => {}); }

const say = t => { $("status").textContent = t; };
const flash = (t, s = 1.2) => { word = t; wordUntil = performance.now() + s * 1000; };

function show(cv) {
  if (!cv) {                            // the file won't open any more
    cv = board(420, 320);
    const g = cv.getContext("2d");
    g.fillStyle = "#e9e6de"; g.fillRect(0, 0, 420, 320);
    g.fillStyle = "#35323c"; g.textAlign = "center"; g.font = "700 90px Consolas, monospace"; g.fillText("x_x", 210, 165);
    g.font = "600 30px Figtree, sans-serif"; g.fillText("WON'T OPEN", 210, 235);
  }
  food.width = cv.width; food.height = cv.height;
  food.getContext("2d").drawImage(cv, 0, 0);
  food.classList.remove("empty");
}
food.classList.add("empty");

async function put(blob, label) {
  if (cooking || busy) return flash("Hot");
  let im;
  try { im = await open(blob); } catch { flash("no"); play("glitch"); return say("That isn't a picture this one can open. The desktop version takes anything."); }
  const k = Math.min(900 / Math.max(im.width, im.height), 1);
  clean = board(Math.max(Math.round(im.width * k), 8), Math.max(Math.round(im.height * k), 8));
  const g = clean.getContext("2d");
  g.fillStyle = "#fff"; g.fillRect(0, 0, clean.width, clean.height);
  g.drawImage(im, 0, 0, clean.width, clean.height);
  name = label.replace(/\.[^.]*$/, "") || "picture";
  forget(); left = 0; entry = "";
  setDoor(1);
  setTimeout(() => { show(clean); angle = 0; play("plop"); setTimeout(() => { setDoor(0); say("Pick a disaster and press START."); }, 450); }, 330);
}

function forget() {
  result = null; cooked = 0; rotAt = 0;
  $("slip").hidden = true;
  $("audio").pause();
}

function setDoor(to) {
  if (doorTo === to) return;
  doorTo = to;
  if (to) play("door_open");
}

function choose(m, quiet) {
  if (cooking || busy) return;
  if (m !== mode && clean) { forget(); show(clean); }
  mode = m; secret = !!quiet;
  oven.style.setProperty("--tint", NAME[m][4]);
  if (!quiet) document.querySelector(`#card input[value=${m}]`).checked = true;
}

async function start() {
  if (busy) return;
  if (cooking) { left += 30; return; }
  if (!clean) { say("It's empty. Using the fruit."); await fruit(); await new Promise(r => setTimeout(r, 900)); if (!clean) return; }
  if (left <= 0) { const e = entry.padStart(3, "0"); left = entry ? +e.slice(0, -2) * 60 + +e.slice(-2) : 8; }
  if (left <= 0) return flash("no");
  entry = ""; setDoor(0); cooking = true; rotAt = 0;
  $("slip").hidden = true;
  $("audio").pause();
  oven.classList.add("cooking"); if (!calm) oven.classList.add("shake");
  snd.hum.volume = .35; snd.hum.play().catch(() => {});
  say(secret ? "Cooking something." : `${NAME[mode][1]}: ${NAME[mode][3]}.`);
}

function hush() { cooking = false; oven.classList.remove("cooking", "shake"); snd.hum.pause(); }

async function serve() {
  hush(); left = 0; busy = true; flash("HoLd", 60);
  try {
    result = await ruin(clean, mode, doneness(cooked));
    show(result.view);
    receipt();
    play("done", .35);
    say(secret ? `That was ${NAME[mode][1]}.` : "Done. Open it and save what's left.");
    if (mode === "halflife") rotAt = performance.now() + 2500;
  } catch (e) { console.error(e); say("It got stuck. Try another picture."); }
  busy = false; word = "";
  setTimeout(() => { if (!cooking) setDoor(1); }, 700);
}

function receipt() {
  const pc = mode === "swap" ? null : wrecked(clean, result.view);
  const rows = { item: name, fault: NAME[mode][1], "cooked for": Math.round(cooked) + " s", ...(pc && { "picture wrecked": pc }), ...result.info };
  $("lines").replaceChildren(...Object.entries(rows).flatMap(([k, v]) => {
    const a = document.createElement("dt"), b = document.createElement("dd");
    a.textContent = k === "opens" ? "still opens" : k; b.textContent = v;
    return [a, b];
  }));
  if (resultUrl) URL.revokeObjectURL(resultUrl);
  resultUrl = URL.createObjectURL(result.blob);
  $("save").href = resultUrl;
  $("save").download = `${name} (${NAME[mode][1].toLowerCase()}).${result.ext}`;
  const a = $("audio");
  a.hidden = result.ext !== "wav";
  if (!a.hidden) { a.src = resultUrl; a.volume = .3; }
  $("slip").hidden = false;
}

async function decay() {                // Half-Life: take a little more off the same file
  const was = result;
  const b = await bytesOf(was.blob), r = flipBits(b, 2), blob = new Blob([b], { type: "image/jpeg" });
  let view = null;
  try { view = await open(blob); } catch { /* it finally died */ }
  if (result !== was || cooking) return;
  const total = was.info["bytes wrecked"] + r.hit;
  result = { ...was, blob, view, info: { ...was.info, "bytes wrecked": total, opens: view ? "for now" : "no. nice" } };
  show(view); receipt();
  if (view && total < 90) rotAt = performance.now() + 2500;
}

function press(k) {
  if (k !== "open") play("key", .3);
  if (k === "start") start();
  else if (k === "30") { if (cooking) left += 30; else { left = Math.max(left, 0) + 30; start(); } }
  else if (/^\d$/.test(k)) { if (!cooking) { left = 0; entry = (entry + k).replace(/^0+/, "").slice(-3); } }
  else if (k === "metal") { high = !high; flash(high ? "HI" : "Lo"); }
  else if (k === "open") toggleDoor();
  else if (k === "recipe") { choose(FAULTS[(FAULTS.findIndex(f => f[0] === mode) + 1) % FAULTS.length][0]); say(NAME[mode][1] + "."); }
  else if (k === "surprise") { choose(FAULTS[int(0, FAULTS.length)][0], true); flash("Huh?"); start(); }
  else if (k === "stop") { if (cooking) hush(); else { left = 0; entry = ""; } }
}

function toggleDoor() {
  if (cooking) { if (cooked > .5) serve(); else { hush(); setDoor(1); } }
  else if (!busy) setDoor(doorTo ? 0 : 1);
}

// ---------------------------------------------------------------- drawing
const SEG = { 0: "abcdef", 1: "bc", 2: "abged", 3: "abgcd", 4: "fgbc", 5: "afgcd", 6: "afgedc", 7: "abc", 8: "abcdefg", 9: "abcdfg",
  H: "bcefg", o: "cdeg", t: "defg", L: "def", d: "bcdeg", I: "bc", n: "ceg", u: "cde", h: "cefg", "?": "abge", S: "afgcd", A: "abcefg", r: "eg", E: "adefg", F: "aefg", P: "abefg", U: "bcdef", b: "cdefg", "-": "g" };
function segments(text) {
  const c = $("screen"), g = c.getContext("2d"), W = c.width, H = c.height;
  g.clearRect(0, 0, W, H);
  const n = [...text].reduce((a, q) => a + (q === ":" ? .42 : 1), 0), dh = H * .62, dw = Math.min(dh * .56, W * .9 / Math.max(n, 1) * .76), st = dw * 1.32;
  let x = (W - n * st + st - dw) / 2;
  const y = (H - dh) / 2;
  g.strokeStyle = g.fillStyle = g.shadowColor = high ? "#ff603c" : "#5affcd"; g.lineWidth = 7; g.lineCap = "round"; g.shadowBlur = 12;
  for (const ch of text) {
    if (ch === ":") { for (const k of [.3, .7]) { g.beginPath(); g.arc(x + st * .1, y + dh * k, 4, 0, 7); g.fill(); } x += st * .42; continue; }
    const m = dh / 2, q = 4, seg = { a: [q, 0, dw - q, 0], b: [dw, q, dw, m - q], c: [dw, m + q, dw, dh - q], d: [q, dh, dw - q, dh], e: [0, m + q, 0, dh - q], f: [0, q, 0, m - q], g: [q, m, dw - q, m] };
    g.beginPath();
    for (const s of SEG[ch] || "") { g.moveTo(x + seg[s][0], y + seg[s][1]); g.lineTo(x + seg[s][2], y + seg[s][3]); }
    g.stroke(); x += st;
  }
}

const clock = s => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
function reading(now) {
  if (now < wordUntil && word) return word;
  if (cooking) return clock(Math.ceil(left));
  if (left > 0) return now % 1000 < 600 ? clock(Math.ceil(left)) : "";
  if (entry) { const e = entry.padStart(3, "0"); return `${+e.slice(0, -2)}:${e.slice(-2)}`; }
  if (result) return doorTo ? "Hot" : "End";
  if (clean) return now % 1200 < 850 ? "StArt" : "";
  const t = new Date();
  return `${t.getHours() % 12 || 12}:${String(t.getMinutes()).padStart(2, "0")}`;
}

let last = performance.now(), shown = "";
function frame(now) {
  const gone = Math.min((now - last) / 1000, 1.5), dt = Math.min(gone, .1);     // slow browsers still count real seconds
  last = now;
  if (doorAt !== doorTo) {
    const was = doorAt;
    doorAt = doorTo > doorAt ? Math.min(doorAt + dt / .34, 1) : Math.max(doorAt - dt / .22, 0);
    if (doorAt === 0 && was > 0) play("door_close", .6);
  }
  const e = doorAt * doorAt * (3 - 2 * doorAt), k = Math.round(e * 7);
  doors.forEach((im, i) => im.classList.toggle("now", i === k));
  oven.classList.toggle("lit", cooking || doorAt > .03);
  place($("handle"), doorAt > .5 ? [1, 12, 28, 80] : LAYOUT.door);
  if (cooking) {
    left -= gone; cooked += gone * (high ? 3 : 1); angle += dt * 55;
    if (now > glitchAt) { glitchAt = now + rnd(400, 1800); play("glitch", rnd(.05, .25)); flash([..."0123"].map(() => "0123456789EFHLPU"[int(0, 16)]).join(""), .14); }
    if (now > previewAt && !calm) { previewAt = now + 420; const m = mode === "swap" || mode === "copy" || mode === "mosh" ? "corrupt" : mode; ruin(clean, m, Math.min(doneness(cooked), 1.2)).then(r => { if (cooking && r.view) show(r.view); }).catch(() => {}); }
    if (left <= 0) serve();
  } else if (angle % 360) angle = Math.abs(angle % 360 - 360) < 2 ? 0 : angle + Math.max((360 - angle % 360) * 3.5, 25) * dt;
  $("spin").style.transform = `rotateY(${calm ? 0 : angle}deg)`;
  if (rotAt && now > rotAt && !cooking && !busy) { rotAt = 0; decay(); }
  const text = reading(now);
  if (text + high !== shown) { shown = text + high; segments(text); }
  steam(dt);
  requestAnimationFrame(frame);
}

function steam(dt) {
  const c = $("steam"), g = c.getContext("2d");
  if (result && doorAt > .7 && !calm && Math.random() < dt * 9) bits.push({ x: rnd(270, 400), y: rnd(130, 210), a: 0, l: rnd(1.6, 3), v: rnd(20, 42), s: rnd(0, 6) });
  if (!bits.length) return;
  g.clearRect(0, 0, c.width, c.height);
  bits = bits.filter(b => (b.a += dt) < b.l);
  for (const b of bits) {
    const q = b.a / b.l, r = 14 + 34 * q;
    b.y -= b.v * dt; b.x += Math.sin(b.a * 3 + b.s) * 9 * dt;
    const f = g.createRadialGradient(b.x, b.y, 0, b.x, b.y, r);
    f.addColorStop(0, `rgba(255,255,255,${.34 * Math.min(q * 5, 1) * (1 - q)})`); f.addColorStop(1, "rgba(255,255,255,0)");
    g.fillStyle = f; g.fillRect(b.x - r, b.y - r, 2 * r, 2 * r);
  }
}

// ---------------------------------------------------------------- page
$("card").innerHTML = FAULTS.map(f => `<label><input type="radio" name="fault" value="${f[0]}"><i aria-hidden="true">${f[2]}</i><span><b>${f[1]}</b><small>${f[3]}</small></span></label>`).join("");
$("card").onchange = e => { if (cooking || busy) document.querySelector(`#card input[value=${mode}]`).checked = true; else { choose(e.target.value); if (clean) say(`${NAME[mode][1]}. Press START.`); } };
$("grid").innerHTML = FAULTS.map(f => `<figure><img src="img/${f[0]}.jpg" alt="The bowl of fruit after ${f[1]}" width="800" height="600" loading="lazy"><figcaption><b>${f[1]}</b>${f[5]}</figcaption></figure>`).join("");
choose("corrupt");

const fruit = async () => put(await (await fetch("img/still.jpg")).blob(), "fruit.jpg");
$("fruit").onclick = fruit;
$("pick").onclick = () => $("file").click();
$("file").onchange = e => { if (e.target.files[0]) put(e.target.files[0], e.target.files[0].name); e.target.value = ""; };
$("handle").onclick = toggleDoor;
$("again").onclick = () => { left = 8; start(); };
let over = 0;
addEventListener("dragenter", e => { e.preventDefault(); over++; if (!cooking && !busy) { oven.classList.add("over"); setDoor(1); } });
addEventListener("dragover", e => e.preventDefault());
addEventListener("dragleave", () => { if (--over <= 0) { over = 0; oven.classList.remove("over"); } });
addEventListener("drop", e => {
  e.preventDefault(); over = 0; oven.classList.remove("over");
  const f = e.dataTransfer.files[0];
  if (f) put(f, f.name); else say("Drop a picture file, or press Choose a picture.");
});
addEventListener("paste", e => { const f = [...e.clipboardData.files][0]; if (f) put(f, f.name || "pasted.png"); });

// On GitHub Pages the address says whose copy this is, so the links always point at the right project.
if (location.hostname.endsWith(".github.io")) {
  const repo = `https://github.com/${location.hostname.split(".")[0]}/${location.pathname.split("/")[1] || location.hostname}`;
  document.querySelectorAll("footer .repo").forEach(a => { a.href = repo; });
  document.querySelector(".zip").href = repo + "/archive/HEAD.zip";
}
requestAnimationFrame(frame);
