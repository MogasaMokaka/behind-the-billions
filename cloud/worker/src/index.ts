/**
 * Behind the Billions — 24/7 Telegram Webhook Worker (Cloudflare Workers + D1, Free Plan).
 *
 * - Answers light commands directly (/start, /help, /status, /queue, /cancel, /releases, /release, /unrelease).
 * - Queues heavy PC commands (/pullimages, /usescript, /render, /build, /thumbs, /voice, etc.) in D1.
 * - Exposes authenticated /pc/* endpoints (X-PC-Key) for the Windows PC worker.
 */

export interface Env {
  DB: D1Database;
  AI: any;
  TELEGRAM_BOT_TOKEN: string;
  OWNER_CHAT_ID: string;
  WEBHOOK_SECRET: string;
  PC_WORKER_KEY: string;
  GITHUB_TOKEN?: string;
  GITHUB_REPO?: string;
  GDRIVE_CLIENT_ID?: string;
  GDRIVE_CLIENT_SECRET?: string;
}

const PC_ONLINE_WINDOW_MS = 2 * 60 * 1000;      // < 2 minutes = online
const STALE_JOB_WINDOW_MS = 30 * 60 * 1000;     // 30 minutes without heartbeat -> re-queue
const DAILY_NEURON_SAFETY_CAP = 9000;           // safety cap under 10,000 free daily neurons
const EPISODE_IMAGE_NEURONS = 940;              // ~18 FLUX images per episode

const CASE_IDEAS: Array<{ slug: string; title: string }> = [
  { slug: "ryanair-ep3", title: "How Ryanair Makes Money With €20 Flights" },
  { slug: "duolingo-ep4", title: "How Duolingo Makes Money From a Free App" },
  { slug: "ikea-ep5", title: "How IKEA Keeps Furniture So Cheap" },
  { slug: "visa-ep6", title: "How Visa Makes Billions Without Lending Money" },
  { slug: "mcdonalds-ep7", title: "How McDonald's Really Makes Its Money" },
  { slug: "rolex-ep8", title: "How Rolex Controls the Luxury Watch Market" },
  { slug: "nvidia-ep9", title: "How Nvidia Built a Trillion-Dollar AI Tollbooth" },
  { slug: "zara-ep10", title: "How Zara Turns Runway Trends Into Billions" },
  { slug: "netflix-ep11", title: "How Netflix Makes Money Spending $17B on Shows" },
  { slug: "starbucks-ep12", title: "How Starbucks Runs a $1.8 Billion Unofficial Bank" },
];

async function getRunnerMode(env: Env): Promise<"cloud" | "pc"> {
  const row = await env.DB.prepare("SELECT value FROM state WHERE key = 'runner_mode'").first<{ value: string }>();
  const v = String(row?.value || "cloud").trim().toLowerCase();
  return v === "pc" ? "pc" : "cloud";
}

async function setRunnerMode(env: Env, mode: "cloud" | "pc"): Promise<void> {
  await env.DB.prepare("INSERT INTO state (key, value) VALUES ('runner_mode', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
    .bind(mode)
    .run();
}

async function dbGetState(env: Env, key: string): Promise<string | null> {
  const row = await env.DB.prepare("SELECT value FROM state WHERE key = ?").bind(key).first<{ value: string }>();
  return row?.value ?? null;
}

async function dbSetState(env: Env, key: string, value: string): Promise<void> {
  await env.DB.prepare("INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
    .bind(key, value)
    .run();
}

function buildGoogleAuthUrl(env: Env, redirectUri: string): string {
  const params = new URLSearchParams({
    client_id: env.GDRIVE_CLIENT_ID || "",
    redirect_uri: redirectUri,
    response_type: "code",
    scope: "https://www.googleapis.com/auth/drive",
    access_type: "offline",
    prompt: "consent",
  });
  return `https://accounts.google.com/o/oauth2/v2/auth?${params.toString()}`;
}

async function exchangeGoogleCode(
  env: Env,
  code: string,
  redirectUri: string
): Promise<{ ok: boolean; refresh_token?: string; error?: string }> {
  if (!env.GDRIVE_CLIENT_ID || !env.GDRIVE_CLIENT_SECRET) {
    return { ok: false, error: "GDRIVE_CLIENT_ID / GDRIVE_CLIENT_SECRET not set on Worker." };
  }
  const body = new URLSearchParams({
    code,
    client_id: env.GDRIVE_CLIENT_ID,
    client_secret: env.GDRIVE_CLIENT_SECRET,
    redirect_uri: redirectUri,
    grant_type: "authorization_code",
  });
  const res = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  const data = (await res.json().catch(() => ({}))) as { refresh_token?: string; error?: string; error_description?: string };
  if (!res.ok || !data.refresh_token) {
    return { ok: false, error: data.error_description || data.error || `HTTP ${res.status}` };
  }
  await dbSetState(env, "gdrive_refresh_token", data.refresh_token);
  await dbSetState(env, "gdrive_token_issued_at", nowIso());
  return { ok: true, refresh_token: data.refresh_token };
}

async function checkGoogleTokenHealth(env: Env): Promise<{ ageDays: number; expired: boolean; issuedAt: string | null }> {
  const issuedAt = await dbGetState(env, "gdrive_token_issued_at");
  const ageDays = issuedAt ? Math.max(0, (Date.now() - Date.parse(issuedAt)) / (86400 * 1000)) : 0;
  const rt = await dbGetState(env, "gdrive_refresh_token");
  if (!rt || !env.GDRIVE_CLIENT_ID || !env.GDRIVE_CLIENT_SECRET) {
    return { ageDays, expired: false, issuedAt };
  }
  const body = new URLSearchParams({
    client_id: env.GDRIVE_CLIENT_ID,
    client_secret: env.GDRIVE_CLIENT_SECRET,
    refresh_token: rt,
    grant_type: "refresh_token",
  });
  const res = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: body.toString(),
  });
  if (!res.ok) {
    const txt = (await res.text().catch(() => "")).toLowerCase();
    if (txt.includes("invalid_grant") || txt.includes("expired") || txt.includes("revoked")) {
      return { ageDays, expired: true, issuedAt };
    }
  }
  return { ageDays, expired: false, issuedAt };
}

function todayNeuronKey(): string {
  return `neurons_${new Date().toISOString().slice(0, 10)}`;
}

function estimateImageNeurons(model: string, width: number, height: number, steps: number): number {
  const tiles = Math.max(1, (width * height) / (512 * 512));
  const low = model.toLowerCase();
  if (low.includes("flux-2-klein-4b")) return Math.ceil(tiles * 26.05);
  if (low.includes("flux-2-klein-9b")) return Math.ceil(tiles * 58.0);
  if (low.includes("flux-1-schnell")) return Math.ceil(tiles * (4.8 + 9.6 * Math.max(1, steps || 8)));
  return Math.ceil(tiles * 40.0);
}

async function getNeuronsUsedToday(env: Env): Promise<number> {
  const row = await env.DB.prepare("SELECT value FROM state WHERE key = ?").bind(todayNeuronKey()).first<{ value: string }>();
  return Number(row?.value || 0) || 0;
}

async function addNeuronsUsedToday(env: Env, delta: number): Promise<number> {
  const key = todayNeuronKey();
  const cur = await getNeuronsUsedToday(env);
  const next = cur + Math.max(0, Math.round(delta));
  await env.DB.prepare("INSERT INTO state (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
    .bind(key, String(next))
    .run();
  return next;
}

function nowIso(): string {
  return new Date().toISOString();
}

function timingSafeEqual(a: string, b: string): boolean {
  if (!a || !b || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) {
    diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return diff === 0;
}

async function tgCall(token: string, method: string, payload: Record<string, unknown>): Promise<any> {
  const res = await fetch(`https://api.telegram.org/bot${token}/${method}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return res.json().catch(() => ({}));
}

async function sendText(env: Env, chatId: string | number, text: string, replyMarkup?: Record<string, unknown>): Promise<void> {
  const payload: Record<string, unknown> = {
    chat_id: chatId,
    text: text.slice(0, 4000),
  };
  if (replyMarkup) payload.reply_markup = replyMarkup;
  await tgCall(env.TELEGRAM_BOT_TOKEN, "sendMessage", payload);
}

async function ghDispatchCloudJob(
  env: Env,
  command: string,
  slug: string,
  args: string,
  jobId: number
): Promise<void> {
  if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN secret is not configured on Worker.");
  const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
  const res = await fetch(`https://api.github.com/repos/${repo}/dispatches`, {
    method: "POST",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      "Content-Type": "application/json",
      "User-Agent": "btb-bot-worker",
    },
    body: JSON.stringify({
      event_type: "btb_job",
      client_payload: {
        command,
        slug,
        args,
        job_id: String(jobId),
      },
    }),
  });
  if (!res.ok) {
    const txt = await res.text().catch(() => "");
    throw new Error(`GitHub dispatch failed (${res.status}): ${txt.slice(0, 140)}`);
  }
}

async function ghCommitTextFile(env: Env, repoPath: string, textContent: string, commitMsg: string): Promise<void> {
  if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN secret is not configured on Worker.");
  const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
  const headers: Record<string, string> = {
    Accept: "application/vnd.github+json",
    Authorization: `Bearer ${env.GITHUB_TOKEN}`,
    "User-Agent": "btb-bot-worker",
  };
  let sha: string | undefined;
  const check = await fetch(`https://api.github.com/repos/${repo}/contents/${repoPath}`, { headers });
  if (check.ok) {
    const existing = (await check.json()) as { sha?: string };
    sha = existing.sha;
  }
  const body: Record<string, unknown> = {
    message: commitMsg,
    content: btoa(unescape(encodeURIComponent(textContent))),
  };
  if (sha) body.sha = sha;
  const put = await fetch(`https://api.github.com/repos/${repo}/contents/${repoPath}`, {
    method: "PUT",
    headers: { ...headers, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!put.ok) {
    const txt = await put.text().catch(() => "");
    throw new Error(`GitHub commit failed (${put.status}): ${txt.slice(0, 140)}`);
  }
}

async function ghNextScriptVersion(env: Env, slug: string): Promise<number> {
  const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
  const headers: Record<string, string> = {
    Accept: "application/vnd.github+json",
    "User-Agent": "btb-bot-worker",
  };
  if (env.GITHUB_TOKEN) headers.Authorization = `Bearer ${env.GITHUB_TOKEN}`;
  const res = await fetch(`https://api.github.com/repos/${repo}/contents/projects/${slug}`, { headers });
  if (!res.ok) return 1;
  const items = (await res.json()) as Array<{ name: string }>;
  let maxV = 0;
  for (const it of items) {
    const m = /^script_(?:claude_)?v(\d+)\.md$/i.exec(it.name || "");
    if (m) maxV = Math.max(maxV, Number(m[1]));
  }
  return maxV + 1;
}

function validateScriptGuards(md: string): string[] {
  const issues: string[] = [];
  const words = (md.match(/\b[\w'-]+\b/g) || []).length;
  if (words < 150) issues.push(`Too short (${words} words; expected >= 150)`);
  if (words > 3200) issues.push(`Too long (${words} words; target <= 2,200)`);
  const headings = (md.match(/^#{1,3}\s+.+/gm) || []).length;
  if (headings < 3) issues.push(`Only ${headings} heading(s); expected >= 3 section headings`);
  const longDec = md.match(/\$?\d+\.\d{3,}/g) || [];
  if (longDec.length) issues.push(`Unrounded decimals: ${longDec.slice(0, 4).join(", ")}`);
  if (/\b(buy this stock|sell this stock|strong buy|price target|financial advice)\b/i.test(md)) {
    issues.push("Possible investment-advice phrasing detected");
  }
  return issues;
}

async function getHeartbeatInfo(env: Env): Promise<{ online: boolean; lastSeen: string | null }> {
  const row = await env.DB.prepare("SELECT pc_last_seen FROM heartbeat WHERE id = 1").first<{ pc_last_seen: string | null }>();
  const lastSeen = row?.pc_last_seen ?? null;
  if (!lastSeen) return { online: false, lastSeen: null };
  const ageMs = Date.now() - Date.parse(lastSeen);
  return { online: Number.isFinite(ageMs) && ageMs >= 0 && ageMs < PC_ONLINE_WINDOW_MS, lastSeen };
}

async function touchHeartbeat(env: Env, bufferCount?: number): Promise<void> {
  const ts = nowIso();
  await env.DB.prepare("INSERT INTO heartbeat (id, pc_last_seen) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET pc_last_seen = excluded.pc_last_seen")
    .bind(ts)
    .run();
  if (typeof bufferCount === "number" && Number.isFinite(bufferCount)) {
    await env.DB.prepare("INSERT INTO state (key, value) VALUES ('buffer_count', ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value")
      .bind(String(bufferCount))
      .run();
  }
}

async function requeueStaleJobs(env: Env): Promise<void> {
  const hb = await getHeartbeatInfo(env);
  const cutoff = new Date(Date.now() - STALE_JOB_WINDOW_MS).toISOString();
  // If PC heartbeat is stale (> 30 min old or null), return running jobs started > 30 min ago back to queued
  if (!hb.lastSeen || hb.lastSeen < cutoff) {
    await env.DB.prepare(
      "UPDATE jobs SET status = 'queued', started_at = NULL WHERE status = 'running' AND (started_at IS NULL OR started_at < ?)"
    ).bind(cutoff).run();
  }
}

// -- GitHub API helpers for /releases, /release, /unrelease -------------------

function eatToUtcIso(dateStr: string, timeStr: string): string {
  const mD = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateStr.trim());
  const mT = /^(\d{2}):(\d{2})$/.exec(timeStr.trim());
  if (!mD || !mT) throw new Error("Use YYYY-MM-DD HH:MM (Dar es Salaam time)");
  const utcMs = Date.UTC(+mD[1], +mD[2] - 1, +mD[3], +mT[1] - 3, +mT[2], 0);
  return new Date(utcMs).toISOString().replace(/\.\d{3}Z$/, "Z");
}

function utcToEatLabel(utcIso: string): string {
  if (!utcIso) return "—";
  const ms = Date.parse(utcIso);
  if (!Number.isFinite(ms)) return utcIso;
  const d = new Date(ms + 3 * 3600 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())} ${pad(d.getUTCHours())}:${pad(d.getUTCMinutes())} EAT`;
}

interface ScheduleEntry {
  slug: string;
  case: string;
  title: string;
  youtube_url: string;
  publish_at: string;
  status: string;
  failures: number;
}

function parseScheduleYaml(raw: string): ScheduleEntry[] {
  const entries: ScheduleEntry[] = [];
  let cur: Record<string, string> | null = null;
  for (const line of raw.split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#") || trimmed === "releases:") continue;
    if (trimmed.startsWith("- ")) {
      if (cur && cur.slug) entries.push(toEntry(cur));
      cur = {};
      const rest = trimmed.slice(2).trim();
      const idx = rest.indexOf(":");
      if (idx > 0) cur[rest.slice(0, idx).trim()] = unquote(rest.slice(idx + 1).trim());
    } else if (cur) {
      const idx = trimmed.indexOf(":");
      if (idx > 0) cur[trimmed.slice(0, idx).trim()] = unquote(trimmed.slice(idx + 1).trim());
    }
  }
  if (cur && cur.slug) entries.push(toEntry(cur));
  return entries;
}

function unquote(s: string): string {
  if ((s.startsWith("'") && s.endsWith("'")) || (s.startsWith('"') && s.endsWith('"'))) {
    return s.slice(1, -1);
  }
  return s;
}

function toEntry(m: Record<string, string>): ScheduleEntry {
  return {
    slug: m.slug || "",
    case: m.case || "",
    title: m.title || m.slug || "",
    youtube_url: m.youtube_url || "",
    publish_at: m.publish_at || "",
    status: m.status || "waiting_url",
    failures: Number(m.failures || 0) || 0,
  };
}

function dumpScheduleYaml(entries: ScheduleEntry[]): string {
  if (!entries.length) return "releases: []\n";
  const q = (s: string) => `'${String(s || "").replace(/'/g, "''")}'`;
  const lines = ["releases:"];
  for (const e of entries) {
    lines.push(`- slug: ${e.slug}`);
    lines.push(`  case: ${q(e.case)}`);
    lines.push(`  title: ${q(e.title)}`);
    lines.push(`  youtube_url: ${q(e.youtube_url)}`);
    lines.push(`  publish_at: ${q(e.publish_at)}`);
    lines.push(`  status: ${e.status}`);
    lines.push(`  failures: ${e.failures}`);
  }
  return lines.join("\n") + "\n";
}

async function ghGetSchedule(env: Env): Promise<{ entries: ScheduleEntry[]; sha: string | null }> {
  const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
  const headers: Record<string, string> = {
    Accept: "application/vnd.github+json",
    "User-Agent": "btb-bot-worker",
  };
  if (env.GITHUB_TOKEN) headers.Authorization = `Bearer ${env.GITHUB_TOKEN}`;
  const res = await fetch(`https://api.github.com/repos/${repo}/contents/release/schedule.yaml`, { headers });
  if (res.status === 404) return { entries: [], sha: null };
  if (!res.ok) throw new Error(`GitHub read failed (${res.status})`);
  const data = (await res.json()) as { content: string; sha: string };
  const raw = atob(data.content.replace(/\s+/g, ""));
  return { entries: parseScheduleYaml(raw), sha: data.sha };
}

async function ghSaveSchedule(env: Env, entries: ScheduleEntry[], sha: string | null, commitMsg: string): Promise<void> {
  if (!env.GITHUB_TOKEN) throw new Error("GITHUB_TOKEN secret is not configured on Worker.");
  const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
  const content = btoa(unescape(encodeURIComponent(dumpScheduleYaml(entries))));
  const body: Record<string, unknown> = { message: commitMsg, content };
  if (sha) body.sha = sha;
  const res = await fetch(`https://api.github.com/repos/${repo}/contents/release/schedule.yaml`, {
    method: "PUT",
    headers: {
      Accept: "application/vnd.github+json",
      Authorization: `Bearer ${env.GITHUB_TOKEN}`,
      "Content-Type": "application/json",
      "User-Agent": "btb-bot-worker",
    },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    const txt = await res.text().catch(() => "");
    throw new Error(`GitHub write failed (${res.status}): ${txt.slice(0, 120)}`);
  }
}

// -- Telegram command handlers ------------------------------------------------

async function handleStatus(env: Env, chatId: string): Promise<void> {
  const runner = await getRunnerMode(env);
  const hb = await getHeartbeatInfo(env);
  const bufRow = await env.DB.prepare("SELECT value FROM state WHERE key = 'buffer_count'").first<{ value: string }>();
  const jobs = await env.DB.prepare("SELECT id, command, args, status FROM jobs ORDER BY id DESC LIMIT 5").all<{
    id: number; command: string; args: string; status: string;
  }>();

  const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
  const runnerLine = runner === "cloud"
    ? "☁️ Runner: CLOUD (GitHub Actions — PC can stay off)"
    : "🖥️ Runner: PC (local Windows worker)";
  const pcLine = hb.online
    ? `🟢 PC Worker: ONLINE (last seen ${hb.lastSeen})`
    : `⚪ PC Worker: OFFLINE (${hb.lastSeen ? `last seen ${hb.lastSeen}` : "stopped"})`;
  let readyCount: number | string = bufRow?.value ?? "?";
  try {
    const { entries } = await ghGetSchedule(env);
    const waiting = entries.filter((e) => e.status === "waiting_url").length;
    readyCount = waiting;
    await dbSetState(env, "buffer_count", String(waiting));
  } catch {
    // keep cached D1 value on transient GitHub API error
  }
  const bufLine = `📦 Ready buffer: ${readyCount}/3`;
  const usedNeurons = await getNeuronsUsedToday(env);
  const leftNeurons = Math.max(0, DAILY_NEURON_SAFETY_CAP - usedNeurons);
  const episodesLeft = Math.floor(leftNeurons / EPISODE_IMAGE_NEURONS);
  const neuronLine = `⚡ FLUX neurons today: ${usedNeurons} / ${DAILY_NEURON_SAFETY_CAP} (${leftNeurons} left ≈ ${episodesLeft} episode(s))`;
  const jobLines = (jobs.results || []).map((j) => {
    const icon = j.status === "done" ? "✅" : j.status === "failed" ? "❌" : j.status === "running" ? "⏳" : "📋";
    return `${icon} #${j.id} /${j.command}${j.args ? " " + j.args : ""} (${j.status})`;
  });
  const txt = [
    "🤖 Behind the Billions — 24/7 Cloud Bot",
    runnerLine,
    pcLine,
    bufLine,
    neuronLine,
    `🔗 Cloud runs: https://github.com/${repo}/actions/workflows/episode.yml`,
    "",
    "Last 5 jobs:",
    ...(jobLines.length ? jobLines : ["(none yet)"]),
  ].join("\n");
  await sendText(env, chatId, txt);
}

async function handleQueue(env: Env, chatId: string): Promise<void> {
  const rows = await env.DB.prepare(
    "SELECT id, command, args, status, created_at FROM jobs WHERE status IN ('queued', 'running') ORDER BY id ASC"
  ).all<{ id: number; command: string; args: string; status: string; created_at: string }>();
  const list = rows.results || [];
  if (!list.length) {
    await sendText(env, chatId, "📋 Job queue is empty.");
    return;
  }
  const lines = ["📋 Active / Queued Jobs:"];
  for (const j of list) {
    const icon = j.status === "running" ? "⏳" : "📋";
    lines.push(`${icon} #${j.id} /${j.command}${j.args ? " " + j.args : ""} (${j.status})`);
  }
  await sendText(env, chatId, lines.join("\n"));
}

async function handleCancel(env: Env, chatId: string, args: string): Promise<void> {
  const id = Number(args.trim());
  if (!Number.isInteger(id) || id <= 0) {
    await sendText(env, chatId, "Usage: /cancel <job_id>");
    return;
  }
  const res = await env.DB.prepare(
    "UPDATE jobs SET status = 'failed', finished_at = ?, result_text = 'Cancelled by owner' WHERE id = ? AND status = 'queued'"
  ).bind(nowIso(), id).run();
  if ((res.meta?.changes ?? 0) > 0) {
    await sendText(env, chatId, `❌ Cancelled queued job #${id}.`);
  } else {
    await sendText(env, chatId, `Job #${id} is not queued (already running, done, or not found).`);
  }
}

async function enqueueJob(env: Env, chatId: string, command: string, args: string): Promise<number> {
  const runner = await getRunnerMode(env);
  const parts = args.trim().split(/\s+/).filter(Boolean);
  const slug = parts[0] || "";
  const restArgs = parts.slice(1).join(" ");

  if (runner === "cloud") {
    // Check FLUX budget before dispatching /autoimages
    if (command === "autoimages") {
      const used = await getNeuronsUsedToday(env);
      if (used + EPISODE_IMAGE_NEURONS > DAILY_NEURON_SAFETY_CAP) {
        const qRow = await env.DB.prepare(
          "INSERT INTO jobs (command, args, status, created_at) VALUES (?, ?, 'queued', ?) RETURNING id"
        ).bind(command, args, nowIso()).first<{ id: number }>();
        const qid = qRow?.id ?? 0;
        await sendText(
          env,
          chatId,
          `⏳ Daily FLUX budget full (${used}/${DAILY_NEURON_SAFETY_CAP}). Queued job #${qid} — resets at 00:00 UTC (03:00 Dar es Salaam).`
        );
        return qid;
      }
    }

    const row = await env.DB.prepare(
      "INSERT INTO jobs (command, args, status, created_at, started_at) VALUES (?, ?, 'running', ?, ?) RETURNING id"
    ).bind(command, args, nowIso(), nowIso()).first<{ id: number }>();
    const id = row?.id ?? 0;
    try {
      await ghDispatchCloudJob(env, command, slug, restArgs, id);
      const repo = env.GITHUB_REPO || "MogasaMokaka/behind-the-billions";
      await sendText(
        env,
        chatId,
        `☁️ Started in the cloud (job #${id}): /${command}${args ? " " + args : ""}\nI'll message you when it's done.\nhttps://github.com/${repo}/actions/workflows/episode.yml`
      );
    } catch (err: any) {
      await env.DB.prepare("UPDATE jobs SET status = 'failed', finished_at = ?, result_text = ? WHERE id = ?")
        .bind(nowIso(), String(err?.message || err), id)
        .run();
      await sendText(env, chatId, `⚠️ Cloud dispatch failed for job #${id}: ${err?.message || err}`);
    }
    return id;
  }

  const row = await env.DB.prepare(
    "INSERT INTO jobs (command, args, status, created_at) VALUES (?, ?, 'queued', ?) RETURNING id"
  ).bind(command, args, nowIso()).first<{ id: number }>();
  const id = row?.id ?? 0;
  const hb = await getHeartbeatInfo(env);
  if (hb.online) {
    await sendText(env, chatId, `📋 Queued job #${id}: /${command}${args ? " " + args : ""}\nPC is online — will start shortly.`);
  } else {
    await sendText(env, chatId, `🖥️ PC is offline. Queued (job #${id}), will run when it's back on.`);
  }
  return id;
}

async function handleDocumentUpload(env: Env, chatId: string, msg: any): Promise<void> {
  const doc = msg.document;
  const fileName = String(doc?.file_name || "");
  const caption = String(msg.caption || "").trim();
  const m = /^(script|factcheck)\s+([a-z0-9-]+)$/i.exec(caption);
  if (!m) {
    await sendText(env, chatId, "To import a .md file, add caption: script <slug>  OR  factcheck <slug>");
    return;
  }
  const kind = m[1].toLowerCase();
  const slug = m[2].toLowerCase();
  if (!/\.(md|txt)$/i.test(fileName)) {
    await sendText(env, chatId, `Please upload a .md or .txt file (got '${fileName}').`);
    return;
  }
  try {
    const fInfo = await tgCall(env.TELEGRAM_BOT_TOKEN, "getFile", { file_id: doc.file_id });
    const filePath = fInfo?.result?.file_path;
    if (!filePath) throw new Error("Telegram getFile returned no file_path");
    const dl = await fetch(`https://api.telegram.org/file/bot${env.TELEGRAM_BOT_TOKEN}/${filePath}`);
    if (!dl.ok) throw new Error(`File download failed (${dl.status})`);
    const content = await dl.text();

    if (kind === "factcheck") {
      const repoPath = `projects/${slug}/FACT_CHECK.md`;
      await ghCommitTextFile(env, repoPath, content, `upload: ${repoPath} from Telegram [skip ci]`);
      await sendText(env, chatId, `✅ Saved ${repoPath} (${content.length} chars).`, {
        inline_keyboard: [[{ text: `🔨 Build ${slug}`, callback_data: `run_cmd:build:${slug}` }]],
      });
      return;
    }

    const nextV = await ghNextScriptVersion(env, slug);
    const repoPath = `projects/${slug}/script_v${nextV}.md`;
    const issues = validateScriptGuards(content);
    await ghCommitTextFile(env, repoPath, content, `upload: ${repoPath} from Telegram [skip ci]`);
    if (issues.length === 0) {
      await sendText(env, chatId, `✅ Committed ${repoPath} — all script guards passed!`, {
        inline_keyboard: [[{ text: `🔨 Build ${slug}`, callback_data: `run_cmd:build:${slug}` }]],
      });
    } else {
      await sendText(
        env,
        chatId,
        `⚠️ Committed ${repoPath}, but script guards flagged:\n• ${issues.join("\n• ")}`,
        { inline_keyboard: [[{ text: `🔨 Build ${slug} anyway`, callback_data: `run_cmd:build:${slug}` }]] }
      );
    }
  } catch (err: any) {
    await sendText(env, chatId, `⚠️ File upload failed: ${err?.message || err}`);
  }
}

async function handleTelegramUpdate(env: Env, update: any): Promise<void> {
  const ownerId = String(env.OWNER_CHAT_ID || "").trim();

  // 1. Inline button taps (callback_query)
  if (update.callback_query) {
    const cq = update.callback_query;
    const chatId = String(cq.message?.chat?.id ?? cq.from?.id ?? "");
    if (chatId !== ownerId) return; // Ignore non-owners silently
    const data = String(cq.data || "");
    await tgCall(env.TELEGRAM_BOT_TOKEN, "answerCallbackQuery", { callback_query_id: cq.id, text: "Started ✅" });
    if (data.startsWith("run_cmd:")) {
      const [, c, ...rest] = data.split(":");
      await enqueueJob(env, chatId, c, rest.join(" "));
      return;
    }
    if (data.startsWith("autoimages:")) {
      await enqueueJob(env, chatId, "autoimages", data.slice("autoimages:".length));
      return;
    }
    if (data.startsWith("idea_newcase:")) {
      const idx = Number(data.slice("idea_newcase:".length));
      const idea = CASE_IDEAS[idx];
      if (idea) {
        await enqueueJob(env, chatId, "newcase", `${idea.slug} ${idea.title}`);
        return;
      }
    }
    await enqueueJob(env, chatId, "callback", data);
    return;
  }

  // 2. Uploaded .md documents (script <slug> / factcheck <slug>)
  const msg = update.message;
  if (!msg) return;
  const chatId = String(msg.chat?.id ?? "");
  if (chatId !== ownerId) return; // Ignore non-owners silently
  if (msg.document) {
    await handleDocumentUpload(env, chatId, msg);
    return;
  }
  if (!msg.text) return;

  const raw = String(msg.text).trim();
  if (!raw.startsWith("/")) return;
  const sp = raw.indexOf(" ");
  const cmd = (sp === -1 ? raw.slice(1) : raw.slice(1, sp)).split("@")[0].toLowerCase();
  const args = sp === -1 ? "" : raw.slice(sp + 1).trim();

  if (cmd === "start" || cmd === "help") {
    await sendText(
      env,
      chatId,
      "🤖 Behind the Billions (24/7 Cloud Bot)\n\n" +
      "Instant commands:\n" +
      "• /status — runner mode, cloud jobs, FLUX neurons left\n" +
      "• /runner cloud | pc — switch between GitHub Actions & PC\n" +
      "• /ideas — 10 next-case ideas with 1-tap /newcase buttons\n" +
      "• /uploads — finished episodes waiting for YouTube upload\n" +
      "• /releases, /release <slug> <url> <YYYY-MM-DD> <HH:MM>, /unrelease <slug>\n" +
      "• /queue, /cancel <id>\n\n" +
      "Phone-only episode pipeline (runs in the cloud):\n" +
      "• /newcase <slug> <title>\n" +
      "• /research <slug> <Google Doc link>\n" +
      "• Upload .md file with caption: script <slug> or factcheck <slug>\n" +
      "• /build <slug> → /autoimages <slug> → /render <slug>"
    );
    return;
  }
  if (cmd === "runner") {
    const mode = args.trim().toLowerCase();
    if (mode !== "cloud" && mode !== "pc") {
      const cur = await getRunnerMode(env);
      await sendText(env, chatId, `Current runner: ${cur.toUpperCase()}\nUsage: /runner cloud  OR  /runner pc`);
      return;
    }
    await setRunnerMode(env, mode);
    await sendText(
      env,
      chatId,
      mode === "cloud"
        ? "☁️ Runner switched to CLOUD (GitHub Actions). Your PC can stay off."
        : "🖥️ Runner switched to PC (local Windows worker)."
    );
    return;
  }
  if (cmd === "uploads") {
    try {
      const { entries } = await ghGetSchedule(env);
      const waiting = entries.filter((e) => e.status === "waiting_url");
      if (!waiting.length) {
        await sendText(env, chatId, "📦 Upload buffer is empty (all finished episodes are scheduled or posted).");
        return;
      }
      const lines = [`📦 Finished episodes waiting for YouTube upload (${waiting.length}):`];
      for (const e of waiting) {
        lines.push(`• ${e.case} — ${e.slug}: ${e.title}`);
      }
      lines.push("", "After uploading in YouTube Studio, send: /release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM>");
      await sendText(env, chatId, lines.join("\n"));
    } catch (err: any) {
      await sendText(env, chatId, `⚠️ Could not read upload buffer: ${err?.message || err}`);
    }
    return;
  }
  if (cmd === "gdrive") {
    const health = await checkGoogleTokenHealth(env);
    const reauthUrl = "https://btb-bot.f1-telegram-bot-worker.workers.dev/oauth/start";
    const statusLine = health.expired
      ? "🔴 Token EXPIRED (invalid_grant) — tap below to re-authorize!"
      : health.ageDays >= 6
        ? `🟡 Day ${health.ageDays.toFixed(1)} of 7 — expires soon, tap below to refresh!`
        : `🟢 Token healthy (Day ${health.ageDays.toFixed(1)} of 7, issued ${health.issuedAt || "unknown"})`;
    await sendText(
      env,
      chatId,
      `🔑 Google Drive OAuth Status:\n${statusLine}\n\n(If Google redirects to 127.0.0.1 on your phone, copy the URL bar and send: /reauth <url>)`,
      { inline_keyboard: [[{ text: "🔑 Re-authorize Google Drive", url: reauthUrl }]] }
    );
    return;
  }
  if (cmd === "reauth") {
    const rawInput = args.trim();
    if (!rawInput) {
      await sendText(env, chatId, "Usage: /reauth <pasted_redirect_url_or_code>");
      return;
    }
    let code = rawInput;
    let redirectUri = "https://btb-bot.f1-telegram-bot-worker.workers.dev/oauth/callback";
    try {
      if (/^https?:\/\//i.test(rawInput)) {
        const u = new URL(rawInput);
        code = u.searchParams.get("code") || "";
        redirectUri = `${u.origin}${u.pathname === "/" ? "" : u.pathname}`;
      }
    } catch {
      // treat as raw code
    }
    if (!code) {
      await sendText(env, chatId, "Could not find `code=` in that URL. Please paste the full redirect URL.");
      return;
    }
    const res = await exchangeGoogleCode(env, code, redirectUri);
    if (res.ok) {
      await sendText(env, chatId, "✅ Google Drive re-authorized from phone! Fresh refresh token saved for 7 more days.");
    } else {
      await sendText(env, chatId, `⚠️ Re-auth failed: ${res.error}`);
    }
    return;
  }
  if (cmd === "ideas") {
    const lines = ["💡 10 Next-Case Ideas (tap a button to start /newcase):"];
    const buttons: Array<Array<{ text: string; callback_data: string }>> = [];
    CASE_IDEAS.forEach((idea, i) => {
      lines.push(`${i + 1}. ${idea.title} (${idea.slug})`);
      const rowIdx = Math.floor(i / 2);
      if (!buttons[rowIdx]) buttons[rowIdx] = [];
      buttons[rowIdx].push({ text: `${i + 1}. ${idea.slug.split("-")[0].toUpperCase()}`, callback_data: `idea_newcase:${i}` });
    });
    await sendText(env, chatId, lines.join("\n"), { inline_keyboard: buttons });
    return;
  }
  if (cmd === "status") {
    await handleStatus(env, chatId);
    return;
  }
  if (cmd === "queue") {
    await handleQueue(env, chatId);
    return;
  }
  if (cmd === "cancel") {
    await handleCancel(env, chatId, args);
    return;
  }
  if (cmd === "releases") {
    try {
      const { entries } = await ghGetSchedule(env);
      if (!entries.length) {
        await sendText(env, chatId, "No releases in release/schedule.yaml yet.");
        return;
      }
      const lines = ["📅 Telegram Channel Release Schedule:"];
      for (const e of entries) {
        const icon = e.status === "posted" ? "✅" : e.status === "scheduled" ? "⏰" : "⏳";
        lines.push(`${icon} ${e.slug} (${e.case}) — ${e.status} | ${utcToEatLabel(e.publish_at)}`);
      }
      await sendText(env, chatId, lines.join("\n"));
    } catch (err: any) {
      await sendText(env, chatId, `⚠️ Could not read schedule: ${err?.message || err}`);
    }
    return;
  }
  if (cmd === "release") {
    const parts = args.split(/\s+/).filter(Boolean);
    if (parts.length < 4) {
      await sendText(env, chatId, "Usage: /release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM> (Dar es Salaam time)");
      return;
    }
    const [slug, url, dStr, tStr] = parts;
    if (!/^https?:\/\//i.test(url)) {
      await sendText(env, chatId, `Invalid YouTube URL: ${url}`);
      return;
    }
    try {
      const pubUtc = eatToUtcIso(dStr, tStr);
      const { entries, sha } = await ghGetSchedule(env);
      const idx = entries.findIndex((e) => e.slug === slug);
      const next: ScheduleEntry = {
        slug,
        case: idx >= 0 && entries[idx].case ? entries[idx].case : "Case #001",
        title: idx >= 0 && entries[idx].title ? entries[idx].title : slug,
        youtube_url: url,
        publish_at: pubUtc,
        status: "scheduled",
        failures: 0,
      };
      if (idx >= 0) entries[idx] = next;
      else entries.push(next);
      await ghSaveSchedule(env, entries, sha, `release: schedule ${slug}`);
      await sendText(env, chatId, `✅ Scheduled '${slug}' for ${utcToEatLabel(pubUtc)} (${pubUtc}).\nURL: ${url}`);
    } catch (err: any) {
      await sendText(env, chatId, `⚠️ Could not schedule release: ${err?.message || err}`);
    }
    return;
  }
  if (cmd === "unrelease") {
    const slug = args.trim();
    if (!slug) {
      await sendText(env, chatId, "Usage: /unrelease <slug>");
      return;
    }
    try {
      const { entries, sha } = await ghGetSchedule(env);
      const next = entries.filter((e) => e.slug !== slug);
      if (next.length === entries.length) {
        await sendText(env, chatId, `No release entry found for '${slug}'.`);
        return;
      }
      await ghSaveSchedule(env, next, sha, `release: unrelease ${slug}`);
      await sendText(env, chatId, `❌ Cancelled scheduled release for '${slug}'.`);
    } catch (err: any) {
      await sendText(env, chatId, `⚠️ Could not cancel release: ${err?.message || err}`);
    }
    return;
  }

  // Everything else (heavy commands: /pullimages, /usescript, /render, /build, /thumbs, /voice, etc.) -> Queue for PC
  await enqueueJob(env, chatId, cmd, args);
}

// -- Main Worker fetch handler ------------------------------------------------

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    const path = url.pathname;

    // 1. Health check
    if (request.method === "GET" && (path === "/" || path === "/health")) {
      return Response.json({ ok: true, service: "btb-bot" });
    }

    // 1b. One-tap phone Google OAuth re-auth (/oauth/start -> /oauth/callback)
    if (request.method === "GET" && path === "/oauth/start") {
      if (!env.GDRIVE_CLIENT_ID) {
        return new Response("GDRIVE_CLIENT_ID not configured on Worker.", { status: 500 });
      }
      const mode = url.searchParams.get("mode") || "web";
      const redirectUri = mode === "desktop"
        ? "http://127.0.0.1:8080"
        : `${url.origin}/oauth/callback`;
      return Response.redirect(buildGoogleAuthUrl(env, redirectUri), 302);
    }

    if (request.method === "GET" && path === "/oauth/callback") {
      const code = url.searchParams.get("code") || "";
      if (!code) {
        return new Response("<h2>Missing OAuth code.</h2>", { status: 400, headers: { "Content-Type": "text/html" } });
      }
      const res = await exchangeGoogleCode(env, code, `${url.origin}/oauth/callback`);
      if (res.ok) {
        if (env.OWNER_CHAT_ID) {
          await sendText(env, env.OWNER_CHAT_ID, "✅ Google Drive re-authorized from phone! Fresh refresh token saved for 7 more days.");
        }
        return new Response(
          "<h2>✅ Google Drive connected!</h2><p>You can close this tab and return to Telegram.</p>",
          { status: 200, headers: { "Content-Type": "text/html; charset=utf-8" } }
        );
      }
      return new Response(
        `<h2>⚠️ Re-auth failed</h2><p>${res.error}</p>`,
        { status: 400, headers: { "Content-Type": "text/html; charset=utf-8" } }
      );
    }

    // 2. Telegram Webhook endpoint
    if (request.method === "POST" && (path === "/webhook" || path === "/")) {
      const hdr = request.headers.get("X-Telegram-Bot-Api-Secret-Token") || "";
      if (!timingSafeEqual(hdr, env.WEBHOOK_SECRET || "")) {
        return new Response("Unauthorized", { status: 401 });
      }
      const update = await request.json().catch(() => null);
      if (update) {
        await handleTelegramUpdate(env, update);
      }
      return Response.json({ ok: true });
    }

    // 3. PC Worker API (requires X-PC-Key header)
    if (path.startsWith("/pc/")) {
      const key = request.headers.get("X-PC-Key") || "";
      if (!timingSafeEqual(key, env.PC_WORKER_KEY || "")) {
        return new Response("Unauthorized", { status: 401 });
      }

      if (request.method === "GET" && path === "/pc/gdrive-token") {
        const rt = await dbGetState(env, "gdrive_refresh_token");
        const issuedAt = await dbGetState(env, "gdrive_token_issued_at");
        return Response.json({ ok: true, refresh_token: rt || "", issued_at: issuedAt || "" });
      }

      if (request.method === "POST" && path === "/pc/gdrive-token") {
        const body = (await request.json().catch(() => ({}))) as { refresh_token?: string; issued_at?: string };
        if (body.refresh_token) await dbSetState(env, "gdrive_refresh_token", String(body.refresh_token));
        await dbSetState(env, "gdrive_token_issued_at", body.issued_at || nowIso());
        return Response.json({ ok: true });
      }

      if (request.method === "POST" && path === "/pc/check-oauth") {
        const health = await checkGoogleTokenHealth(env);
        const today = new Date().toISOString().slice(0, 10);
        const lastReminded = await dbGetState(env, "gdrive_reminded_day");
        const reauthUrl = "https://btb-bot.f1-telegram-bot-worker.workers.dev/oauth/start";
        let notified = false;
        if (env.OWNER_CHAT_ID && lastReminded !== today) {
          if (health.expired) {
            await dbSetState(env, "gdrive_reminded_day", today);
            await sendText(
              env,
              env.OWNER_CHAT_ID,
              "🔑 Google Drive OAuth token EXPIRED (7-day Testing mode). Tap below on your phone to re-authorize so cloud jobs keep running:",
              { inline_keyboard: [[{ text: "🔑 Re-authorize Google Drive", url: reauthUrl }]] }
            );
            notified = true;
          } else if (health.issuedAt && health.ageDays >= 6) {
            await dbSetState(env, "gdrive_reminded_day", today);
            await sendText(
              env,
              env.OWNER_CHAT_ID,
              `⏰ Day-6 Reminder: Your Google Drive OAuth token is ${health.ageDays.toFixed(1)} days old and will expire tomorrow if the Google app is still in Testing mode.\nTap below to refresh from your phone:`,
              { inline_keyboard: [[{ text: "🔑 Re-authorize Google Drive", url: reauthUrl }]] }
            );
            notified = true;
          }
        }
        return Response.json({ ok: true, ...health, notified });
      }

      if (request.method === "POST" && path === "/pc/dispatch") {
        const body = (await request.json().catch(() => ({}))) as { command?: string; slug?: string; args?: string };
        const command = String(body.command || "").trim().toLowerCase();
        const slug = String(body.slug || "").trim();
        const extra = String(body.args || "").trim();
        if (!command) {
          return Response.json({ ok: false, error: "command is required" }, { status: 400 });
        }
        const combinedArgs = [slug, extra].filter(Boolean).join(" ");
        const row = await env.DB.prepare(
          "INSERT INTO jobs (command, args, status, created_at, started_at) VALUES (?, ?, 'running', ?, ?) RETURNING id"
        ).bind(command, combinedArgs, nowIso(), nowIso()).first<{ id: number }>();
        const id = row?.id ?? 0;
        await ghDispatchCloudJob(env, command, slug, extra, id);
        return Response.json({ ok: true, id, command, slug });
      }

      if (request.method === "POST" && path === "/pc/heartbeat") {
        const body = (await request.json().catch(() => ({}))) as { buffer_count?: number };
        await touchHeartbeat(env, body.buffer_count);
        return Response.json({ ok: true, ts: nowIso() });
      }

      if (request.method === "GET" && path === "/pc/next") {
        await requeueStaleJobs(env);
        await touchHeartbeat(env);
        const runner = await getRunnerMode(env);
        if (runner === "cloud") {
          return Response.json({ job: null, runner: "cloud" });
        }
        // Atomic claim of the oldest queued job (only 1 running job at a time)
        const running = await env.DB.prepare("SELECT id FROM jobs WHERE status = 'running' LIMIT 1").first<{ id: number }>();
        if (running) {
          return Response.json({ job: null, runner: "pc" });
        }
        const job = await env.DB.prepare(
          "UPDATE jobs SET status = 'running', started_at = ? WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY id ASC LIMIT 1) RETURNING *"
        ).bind(nowIso()).first();
        return Response.json({ job: job || null, runner: "pc" });
      }

      if (request.method === "POST" && path === "/pc/done") {
        const body = (await request.json().catch(() => ({}))) as {
          id?: number; status?: string; result_text?: string;
        };
        const id = Number(body.id || 0);
        const st = body.status === "failed" ? "failed" : "done";
        const resultText = String(body.result_text || "").slice(0, 3500);
        await env.DB.prepare(
          "UPDATE jobs SET status = ?, finished_at = ?, result_text = ? WHERE id = ?"
        ).bind(st, nowIso(), resultText, id).run();
        await touchHeartbeat(env);
        if (resultText && env.OWNER_CHAT_ID) {
          const prefix = st === "done" ? "✅" : "❌";
          await sendText(env, env.OWNER_CHAT_ID, `${prefix} Job #${id} ${st}:\n${resultText}`);
        }
        return Response.json({ ok: true });
      }

      if (request.method === "POST" && path === "/pc/notify") {
        const body = (await request.json().catch(() => ({}))) as { text?: string };
        if (body.text && env.OWNER_CHAT_ID) {
          await sendText(env, env.OWNER_CHAT_ID, String(body.text));
        }
        return Response.json({ ok: true });
      }

      if (request.method === "POST" && path === "/pc/image") {
        const body = (await request.json().catch(() => ({}))) as {
          model?: string; prompt?: string; width?: number; height?: number; steps?: number; seed?: number;
        };
        const model = String(body.model || "@cf/black-forest-labs/flux-2-klein-4b").trim();
        const prompt = String(body.prompt || "").trim();
        const width = Math.max(256, Math.min(2048, Number(body.width || 1536)));
        const height = Math.max(256, Math.min(2048, Number(body.height || 864)));
        const steps = Math.max(1, Math.min(8, Number(body.steps || 4)));
        const seed = typeof body.seed === "number" ? Math.floor(body.seed) : undefined;
        if (!prompt) {
          return Response.json({ ok: false, error: "prompt is required" }, { status: 400 });
        }

        const est = estimateImageNeurons(model, width, height, steps);
        const used = await getNeuronsUsedToday(env);
        if (used + est > DAILY_NEURON_SAFETY_CAP) {
          return Response.json(
            {
              ok: false,
              error: `Daily neuron safety cap reached (${used} + ${est} > ${DAILY_NEURON_SAFETY_CAP}). Resets 00:00 UTC.`,
              neurons_used: used,
              neurons_est: est,
              neurons_limit: DAILY_NEURON_SAFETY_CAP,
            },
            { status: 429 }
          );
        }

        let aiRes: any;
        try {
          if (model.toLowerCase().includes("flux-2")) {
            const form = new FormData();
            form.append("prompt", prompt);
            form.append("width", String(width));
            form.append("height", String(height));
            const formResp = new Response(form);
            const ct = formResp.headers.get("content-type") || "multipart/form-data";
            aiRes = await env.AI.run(model, {
              multipart: {
                body: formResp.body,
                contentType: ct,
              },
            });
          } else {
            const payload: Record<string, unknown> = { prompt, num_steps: steps };
            if (seed !== undefined) payload.seed = seed;
            aiRes = await env.AI.run(model, payload);
          }
        } catch (aiErr: any) {
          return Response.json(
            { ok: false, error: `Workers AI error (${model}): ${aiErr?.message || String(aiErr)}` },
            { status: 502 }
          );
        }

        const newTotal = await addNeuronsUsedToday(env, est);
        let bytes: Uint8Array;
        if (aiRes && typeof aiRes === "object" && typeof aiRes.image === "string") {
          const bin = atob(aiRes.image);
          bytes = new Uint8Array(bin.length);
          for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        } else if (aiRes instanceof Uint8Array) {
          bytes = aiRes;
        } else if (aiRes instanceof ReadableStream) {
          bytes = new Uint8Array(await new Response(aiRes).arrayBuffer());
        } else {
          return Response.json({ ok: false, error: "Unexpected Workers AI response format" }, { status: 502 });
        }

        const isJpeg = bytes.length >= 2 && bytes[0] === 0xff && bytes[1] === 0xd8;
        return new Response(bytes, {
          status: 200,
          headers: {
            "Content-Type": isJpeg ? "image/jpeg" : "image/png",
            "X-Neurons-Est": String(est),
            "X-Neurons-Used": String(newTotal),
            "X-Neurons-Limit": String(DAILY_NEURON_SAFETY_CAP),
          },
        });
      }

      return new Response("Not Found", { status: 404 });
    }

    return new Response("Not Found", { status: 404 });
  },

  async scheduled(_event: ScheduledEvent, env: Env, _ctx: ExecutionContext): Promise<void> {
    if (!env.OWNER_CHAT_ID) return;
    const health = await checkGoogleTokenHealth(env);
    const today = new Date().toISOString().slice(0, 10);
    const lastReminded = await dbGetState(env, "gdrive_reminded_day");
    if (lastReminded === today) return;

    const reauthUrl = "https://btb-bot.f1-telegram-bot-worker.workers.dev/oauth/start";
    if (health.expired) {
      await dbSetState(env, "gdrive_reminded_day", today);
      await sendText(
        env,
        env.OWNER_CHAT_ID,
        "🔑 Google Drive OAuth token EXPIRED (7-day Testing mode). Tap below on your phone to re-authorize so cloud jobs keep running:",
        { inline_keyboard: [[{ text: "🔑 Re-authorize Google Drive", url: reauthUrl }]] }
      );
    } else if (health.issuedAt && health.ageDays >= 6) {
      await dbSetState(env, "gdrive_reminded_day", today);
      await sendText(
        env,
        env.OWNER_CHAT_ID,
        `⏰ Day-6 Reminder: Your Google Drive OAuth token is ${health.ageDays.toFixed(1)} days old and will expire tomorrow if the Google app is still in Testing mode.\nTap below to refresh from your phone:`,
        { inline_keyboard: [[{ text: "🔑 Re-authorize Google Drive", url: reauthUrl }]] }
      );
    }
  },
};
