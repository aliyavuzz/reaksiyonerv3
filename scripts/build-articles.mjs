#!/usr/bin/env node
import { promises as fs } from "node:fs";
import { existsSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, "..");
const IN_DIR = path.join(ROOT, "yazılar");
const COVERS_DIR = path.join(ROOT, "covers");
const OUT_FILE = path.join(ROOT, "data.generated.jsx");

const TR_MAP = { "ç":"c","ğ":"g","ı":"i","ö":"o","ş":"s","ü":"u","Ç":"C","Ğ":"G","İ":"I","Ö":"O","Ş":"S","Ü":"U" };

function slugify(s, maxLen = 50) {
  let out = "";
  for (const ch of s) out += TR_MAP[ch] ?? ch;
  out = out.normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");
  return out.slice(0, maxLen) || "yazi";
}

function escapeJsString(s) {
  return s.replace(/\\/g, "\\\\").replace(/"/g, '\\"')
    .replace(/\n/g, "\\n").replace(/\r/g, "\\r").replace(/\t/g, "\\t");
}

function jsValue(v, indent = 4) {
  if (v === null || v === undefined) return "null";
  if (typeof v === "number" || typeof v === "boolean") return String(v);
  if (typeof v === "string") return '"' + escapeJsString(v) + '"';
  if (Array.isArray(v)) {
    if (v.length === 0) return "[]";
    const pad = " ".repeat(indent), close = " ".repeat(indent - 2);
    return "[\n" + v.map((x) => pad + jsValue(x, indent + 2)).join(",\n") + "\n" + close + "]";
  }
  if (typeof v === "object") {
    const keys = Object.keys(v);
    if (!keys.length) return "{}";
    const pad = " ".repeat(indent), close = " ".repeat(indent - 2);
    return "{\n" + keys.map((k) => pad + (/^[a-zA-Z_$][\w$]*$/.test(k) ? k : '"' + k + '"') + ": " + jsValue(v[k], indent + 2)).join(",\n") + "\n" + close + "}";
  }
  return "null";
}

function parseFrontmatter(raw) {
  if (!raw.startsWith("---\n")) return { meta: {}, body: raw };
  const end = raw.indexOf("\n---", 4);
  if (end < 0) return { meta: {}, body: raw };
  const fmText = raw.slice(4, end);
  const body = raw.slice(end + 4).replace(/^\n+/, "");
  const meta = {};
  let curKey = null;
  for (const line of fmText.split("\n")) {
    if (!line.trim() || line.trim().startsWith("#")) continue;
    const m = line.match(/^([a-zA-Z_][\w_]*):\s*(.*)$/);
    if (m) {
      const key = m[1];
      let val = m[2].trim();
      if (val === "") { meta[key] = {}; curKey = key; continue; }
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) val = val.slice(1, -1);
      if (/^-?\d+$/.test(val)) val = parseInt(val, 10);
      else if (val === "true") val = true;
      else if (val === "false") val = false;
      meta[key] = val; curKey = key;
    } else if (line.startsWith("  ") && curKey && typeof meta[curKey] === "object") {
      const sub = line.trim().match(/^([a-zA-Z_][\w_]*):\s*(.*)$/);
      if (sub) meta[curKey][sub[1]] = sub[2].trim().replace(/^["']|["']$/g, "");
    }
  }
  return { meta, body };
}

function extractTitle(body, filename) {
  const fromFile = filename.replace(/\.md$/i, "").replace(/_+/g, " ")
    .replace(/\s*[—–-]\s*(LessWrong|The Guardian|Коммерсантъ.*|RIA Novosti|Le Monde|Financial Times|FT|Reuters|Economist).*$/i, "")
    .replace(/\(and_$/, "").replace(/\s{2,}/g, " ").trim();
  const h1Match = body.match(/^#\s+(.+)$/m);
  if (h1Match) {
    const h1 = h1Match[1].trim().replace(/^["«»']|["«»']$/g, "");
    const navLabel = /^[\w«»"'.\s\-]{1,30}(FM|Daily|Weekly|TV|Radio)\s*$/i.test(h1) || /^(Reuters|Bloomberg|FT|CNN|BBC)$/i.test(h1);
    if (h1.length >= 25 && !navLabel) return h1;
  }
  for (const raw of body.split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    if (line.length >= 25 && !/^[!\[]/.test(line) && !/^https?:/.test(line) && !/^#/.test(line)) return line.replace(/^["«»']|["«»']$/g, "");
    break;
  }
  return fromFile || null;
}

function stripBody(body) {
  return body.replace(/^#\s+.+\n/, "").replace(/^\s*•\s*\n/gm, "")
    .replace(/^\s*\[.+?\]\(#.+?\)\s*$/gm, "").trim();
}

function extractImages(body) {
  const re = /!\[([^\]]*)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;
  const out = []; let m;
  while ((m = re.exec(body))) out.push({ alt: m[1].trim(), url: m[2].trim() });
  return out;
}

function paragraphsFromMD(body) {
  const cleaned = body.replace(/!\[[^\]]*\]\([^)]+\)/g, "")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1").replace(/^#{1,6}\s+/gm, "")
    .replace(/^\s*[-*]\s+/gm, "— ").replace(/`{1,3}([^`]+)`{1,3}/g, "$1")
    .replace(/\*\*([^*]+)\*\*/g, "$1").replace(/\*([^*]+)\*/g, "$1")
    .replace(/_+([^_]+)_+/g, "$1");
  return cleaned.split(/\n\s*\n/).map((p) => p.replace(/\s+/g, " ").trim()).filter((p) => p.length > 20);
}

function leadFromParagraphs(paragraphs) {
  if (!paragraphs.length) return "";
  const first = paragraphs[0];
  if (first.length <= 240) return first;
  const truncated = first.slice(0, 240);
  const lastDot = truncated.lastIndexOf(".");
  return lastDot > 100 ? truncated.slice(0, lastDot + 1) : truncated + "…";
}

function readMinFrom(paragraphs) {
  const words = paragraphs.join(" ").split(/\s+/).filter(Boolean).length;
  return Math.max(1, Math.round(words / 200));
}

const IMG_EXT_RE = /\.(jpg|jpeg|png|webp|avif|gif)(?:\?.*)?$/i;
const ICON_DOMAINS = ["nounproject.com", "icons8.com"];
const ICON_PATH_HINTS = ["/icon", "/icons/", "/emoji/", "/reactionImages/", ".svg"];

function isLikelyHeroUrl(url) {
  const lower = url.toLowerCase();
  if (!IMG_EXT_RE.test(lower) && !lower.includes("guim.co.uk") && !lower.includes("archive.")) return false;
  if (ICON_DOMAINS.some((d) => lower.includes(d))) return false;
  if (ICON_PATH_HINTS.some((h) => lower.includes(h))) return false;
  return true;
}

async function fetchWithRetry(url, opts = {}, tries = 2) {
  let lastErr;
  for (let i = 0; i < tries; i++) {
    try {
      const r = await fetch(url, { ...opts, headers: { "User-Agent": "Mozilla/5.0 (Reaksiyoner build script)", ...(opts.headers || {}) } });
      if (!r.ok) throw new Error("HTTP " + r.status);
      return r;
    } catch (e) {
      lastErr = e;
      await new Promise((res) => setTimeout(res, 400 * (i + 1)));
    }
  }
  throw lastErr;
}

async function pickAndCacheCover(images, slug) {
  for (const img of images) {
    if (!isLikelyHeroUrl(img.url)) continue;
    try {
      const r = await fetchWithRetry(img.url);
      const buf = Buffer.from(await r.arrayBuffer());
      if (buf.length < 12000) continue;
      const mime = r.headers.get("content-type") || "";
      const ext = mime.includes("avif") ? "avif" : mime.includes("webp") ? "webp" : mime.includes("png") ? "png" : mime.includes("gif") ? "gif" : "jpg";
      await fs.mkdir(COVERS_DIR, { recursive: true });
      const filename = slug + "." + ext;
      await fs.writeFile(path.join(COVERS_DIR, filename), buf);
      return { cover: "covers/" + filename, coverLabel: img.alt || null, sourceCoverUrl: img.url };
    } catch (e) { continue; }
  }
  return { cover: null, coverLabel: null, sourceCoverUrl: null };
}

const CAT_HINTS = {
  "dünya": ["nato","iran","russia","china","ukraine","lithuania","trump","israel","gaza","world","путин","китай"],
  "siyaset": ["election","parliament","president","policy","government","правительств"],
  "tarih": ["history","century","1923","lozan"],
  "ekonomi": ["oil","wall street","trading","bank","inflation","tariff","supertanker","газопровод","нефть"],
  "teknoloji": ["ai","artificial intelligence","robot","slopaganda","deepfake","lesswrong","model"],
  "bilim": ["climate","physics","research"],
  "kültür": ["culture","art","film","novel"],
  "savaş": ["war","drone","military","missile","bunker"]
};

const FMT_HINTS = {
  "belgesel": ["investigation","inside","leaked","exclusive"],
  "yorum": ["opinion","comment","view","argues","should stop","overrated","tribune"],
  "saha": ["rushed","on the ground","dispatch","reporting from"],
  "veri": ["data","chart","in numbers"],
  "uzun": ["long read","essay"],
  "soylesi": ["interview","in conversation"]
};

function guess(map, text) {
  const lc = text.toLowerCase();
  const scored = Object.fromEntries(Object.entries(map).map(([k, v]) => [k, v.reduce((n, kw) => n + (lc.includes(kw) ? 1 : 0), 0)]));
  const best = Object.entries(scored).sort((a, b) => b[1] - a[1])[0];
  return best && best[1] > 0 ? best[0] : null;
}

function guessOutlet(filename) {
  const lc = filename.toLowerCase();
  if (lc.includes("guardian")) return "The Guardian";
  if (lc.includes("lesswrong")) return "LessWrong";
  if (lc.includes("коммерс") || lc.includes("kommersant")) return "Kommersant";
  if (lc.includes("риа") || lc.includes("ria")) return "RIA Novosti";
  if (lc.includes("brexit") || lc.includes("ft") || lc.includes("financial") || lc.includes("oil_drops")) return "Financial Times";
  if (lc.includes("le monde") || lc.includes("victoire")) return "Le Monde";
  return null;
}

async function main() {
  const log = (...a) => console.log("·", ...a);
  if (!existsSync(IN_DIR)) { console.error("yazılar/ klasörü yok: " + IN_DIR); process.exit(1); }
  const files = (await fs.readdir(IN_DIR)).filter((f) => f.toLowerCase().endsWith(".md")).sort();
  log("MD bulundu: " + files.length);
  const articles = {}; const slotAssignments = {}; const report = [];
  let idx = 1;
  for (const file of files) {
    const full = path.join(IN_DIR, file);
    const raw = await fs.readFile(full, "utf-8");
    const { meta, body } = parseFrontmatter(raw);
    const title = meta.title || extractTitle(body, file) || file.replace(/\.md$/i, "");
    const stripped = stripBody(body);
    const paragraphs = paragraphsFromMD(stripped);
    const images = extractImages(stripped);
    if (meta.cover) images.unshift({ url: meta.cover, alt: meta.imageLabel || "" });
    const slug = slugify(title);
    const lead = meta.lead || leadFromParagraphs(paragraphs);
    const readMin = meta.readMin || readMinFrom(paragraphs);
    const fmt = meta.fmt || guess(FMT_HINTS, title + " " + paragraphs.slice(0, 3).join(" ")) || "yorum";
    const category = meta.category || guess(CAT_HINTS, title + " " + paragraphs.slice(0, 3).join(" ")) || "dünya";
    const date = meta.date || "20 Mayıs 2026";
    log("[" + idx + "/" + files.length + "] " + title.slice(0, 70) + (title.length > 70 ? "…" : ""));
    log("     fmt=" + fmt + " · category=" + category + " · " + paragraphs.length + " paragraf · " + images.length + " resim");
    const id = "g" + String(idx).padStart(2, "0");
    const { cover, coverLabel, sourceCoverUrl } = await pickAndCacheCover(images, slug);
    if (cover) log("     ↳ kapak indirildi: " + cover);
    else log("     ↳ kapak: yok (tipografik teaser kullanılacak)");
    articles[id] = {
      id, fmt, category, title, lead,
      writer: meta.writer || "ceviri",
      date, readMin,
      imageLabel: coverLabel || null,
      cover, sourceCoverUrl,
      body: paragraphs,
      source: {
        url: (meta.source && meta.source.url) || null,
        outlet: (meta.source && meta.source.outlet) || guessOutlet(file),
        original_title: (meta.source && meta.source.original_title) || title,
        original_lang: (meta.source && meta.source.original_lang) || null
      }
    };
    
    if (meta.slot !== undefined) {
      const s = parseInt(meta.slot, 10);
      if (!isNaN(s)) {
        slotAssignments[s] = { ref: id, cover, coverLabel };
      }
    }

    report.push({ file, id, title: title.slice(0, 60), fmt, category, cover: !!cover, slot: meta.slot, paragraphs: paragraphs.length });
    idx++;
  }

  let generatedOverrides = "if (typeof FRONT !== 'undefined') {\n";
  for (const [s, data] of Object.entries(slotAssignments)) {
    generatedOverrides += `  if (FRONT[${s}]) {\n`;
    generatedOverrides += `    FRONT[${s}].ref = "${data.ref}";\n`;
    if (data.cover) {
      generatedOverrides += `    if (FRONT[${s}].image) {\n`;
      generatedOverrides += `      FRONT[${s}].image.src = "${data.cover}";\n`;
      generatedOverrides += `      FRONT[${s}].image.label = "${data.coverLabel || ""}";\n`;
      generatedOverrides += `    }\n`;
    }
    generatedOverrides += `  }\n`;
  }
  generatedOverrides += "}\n";

  const newIds = Object.keys(articles).reverse();
  generatedOverrides += "if (typeof FEED_ORDER !== 'undefined') {\n";
  generatedOverrides += `  FEED_ORDER.unshift(...${JSON.stringify(newIds)});\n`;
  generatedOverrides += "}\n";

  const banner = "// AUTO-GENERATED by scripts/build-articles.mjs — do not edit by hand.\n// Source: yazılar/*.md  ·  " + new Date().toISOString() + "\n";
  const out = banner + "\n" +
    "const GENERATED_ARTICLES = " + jsValue(articles, 4) + ";\n\n" +
    "if (typeof ARTICLES !== \"undefined\") Object.assign(ARTICLES, GENERATED_ARTICLES);\n" +
    generatedOverrides;
  await fs.writeFile(OUT_FILE, out, "utf-8");
  console.log("\n── Özet ──");
  console.table(report);
  console.log("\n✓ " + files.length + " yazı işlendi → " + path.relative(ROOT, OUT_FILE));
  console.log("✓ kapak resimleri → " + path.relative(ROOT, COVERS_DIR) + "/");
}

main().catch((e) => { console.error("HATA:", e); process.exit(1); });
