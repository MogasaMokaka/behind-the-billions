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
}

const PC_ONLINE_WINDOW_MS = 2 * 60 * 1000;      // < 2 minutes = online
const STALE_JOB_WINDOW_MS = 30 * 60 * 1000;     // 30 minutes without heartbeat -> re-queue
const DAILY_NEURON_SAFETY_CAP = 9000;           // safety cap under 10,000 free daily neurons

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

async function sendText(env: Env, chatId: string | number, text: string): Promise<void> {
  await tgCall(env.TELEGRAM_BOT_TOKEN, "sendMessage", {
    chat_id: chatId,
    text: text.slice(0, 4000),
  });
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
  const hb = await getHeartbeatInfo(env);
  const bufRow = await env.DB.prepare("SELECT value FROM state WHERE key = 'buffer_count'").first<{ value: string }>();
  const jobs = await env.DB.prepare("SELECT id, command, args, status FROM jobs ORDER BY id DESC LIMIT 5").all<{
    id: number; command: string; args: string; status: string;
  }>();

  const pcLine = hb.online
    ? `🟢 PC Worker: ONLINE (last seen ${hb.lastSeen})`
    : `🔴 PC Worker: OFFLINE (${hb.lastSeen ? `last seen ${hb.lastSeen}` : "never seen"})`;
  const bufLine = `📦 Ready buffer: ${bufRow?.value ?? "?"}/3`;
  const usedNeurons = await getNeuronsUsedToday(env);
  const leftNeurons = Math.max(0, 10000 - usedNeurons);
  const neuronLine = `⚡ AI neurons today: ${usedNeurons} / 10,000 (${leftNeurons} left, cap ${DAILY_NEURON_SAFETY_CAP})`;
  const jobLines = (jobs.results || []).map((j) => {
    const icon = j.status === "done" ? "✅" : j.status === "failed" ? "❌" : j.status === "running" ? "⏳" : "📋";
    return `${icon} #${j.id} /${j.command}${j.args ? " " + j.args : ""} (${j.status})`;
  });
  const txt = [
    "🤖 Behind the Billions — 24/7 Cloud Bot",
    pcLine,
    bufLine,
    neuronLine,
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

async function handleTelegramUpdate(env: Env, update: any): Promise<void> {
  const ownerId = String(env.OWNER_CHAT_ID || "").trim();

  // 1. Inline button taps (callback_query)
  if (update.callback_query) {
    const cq = update.callback_query;
    const chatId = String(cq.message?.chat?.id ?? cq.from?.id ?? "");
    if (chatId !== ownerId) return; // Ignore non-owners silently
    const data = String(cq.data || "");
    await tgCall(env.TELEGRAM_BOT_TOKEN, "answerCallbackQuery", { callback_query_id: cq.id, text: "Queued for PC ✅" });
    await enqueueJob(env, chatId, "callback", data);
    return;
  }

  // 2. Normal messages
  const msg = update.message;
  if (!msg || !msg.text) return;
  const chatId = String(msg.chat?.id ?? "");
  if (chatId !== ownerId) return; // Ignore non-owners silently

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
      "Instant commands (work when PC is off):\n" +
      "• /status — PC online/offline, buffer, last 5 jobs\n" +
      "• /queue — queued & running jobs\n" +
      "• /cancel <id> — cancel a queued job\n" +
      "• /releases — list scheduled channel posts\n" +
      "• /release <slug> <youtube_url> <YYYY-MM-DD> <HH:MM>\n" +
      "• /unrelease <slug>\n\n" +
      "PC jobs (auto-queued if PC is offline):\n" +
      "• /autoimages <slug>, /reimage <slug> IMGxx [note]\n" +
      "• /pullimages <slug>, /usescript <slug>, /render <slug>, /thumbs <slug>, /build <slug>, /clean <slug>"
    );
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

      if (request.method === "POST" && path === "/pc/heartbeat") {
        const body = (await request.json().catch(() => ({}))) as { buffer_count?: number };
        await touchHeartbeat(env, body.buffer_count);
        return Response.json({ ok: true, ts: nowIso() });
      }

      if (request.method === "GET" && path === "/pc/next") {
        await requeueStaleJobs(env);
        await touchHeartbeat(env);
        // Atomic claim of the oldest queued job (only 1 running job at a time)
        const running = await env.DB.prepare("SELECT id FROM jobs WHERE status = 'running' LIMIT 1").first<{ id: number }>();
        if (running) {
          return Response.json({ job: null });
        }
        const job = await env.DB.prepare(
          "UPDATE jobs SET status = 'running', started_at = ? WHERE id = (SELECT id FROM jobs WHERE status = 'queued' ORDER BY id ASC LIMIT 1) RETURNING *"
        ).bind(nowIso()).first();
        return Response.json({ job: job || null });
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
};
