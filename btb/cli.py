"""Behind the Billions command line.

Usage:
    python -m btb [--dry-run] doctor
    python -m btb [--dry-run] render <slug> [--preview]
    python -m btb [--dry-run] pilot <slug>
    python -m btb [--dry-run] topics
    python -m btb [--dry-run] research <slug> "<topic>"
    python -m btb [--dry-run] script <slug>
    python -m btb [--dry-run] scenes <slug>
    python -m btb [--dry-run] imageprompts <slug>
    python -m btb [--dry-run] package <slug>
    python -m btb [--dry-run] make <slug> "<topic>"
    python -m btb facts <slug> [--verify FACT_ID]
"""
from __future__ import annotations

import argparse
import sys


def _add_dry(p: argparse.ArgumentParser) -> None:
    # accepted both before and after the sub-command
    p.add_argument("--dry-run", action="store_true", default=argparse.SUPPRESS,
                   help="validate and plan only; never renders, sends messages or calls paid APIs")


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="btb", description="Behind the Billions video pipeline")
    ap.add_argument("--dry-run", action="store_true", default=False,
                    help="validate and plan only; never renders, sends messages or calls paid APIs")
    sub = ap.add_subparsers(dest="command", required=True)

    d = sub.add_parser("doctor", help="check the environment")
    _add_dry(d)

    r = sub.add_parser("render", help="render a project's scenes.json to video")
    r.add_argument("slug")
    r.add_argument("--preview", action="store_true", help="720p, fast preset")
    r.add_argument("--allow-tts", action="store_true", help="allow TTS fallback in a final non-preview render (logged)")
    r.add_argument("--allow-unverified", action="store_true", help="override verified-facts gate (logged)")
    r.add_argument("--allow-missing-images", action="store_true", help="override missing-images gate in final render (logged)")
    _add_dry(r)

    p = sub.add_parser("pilot", help="clean audio, align captions, render final pilot")
    p.add_argument("slug")
    p.add_argument("--preview", action="store_true", help="720p preview instead of 1080p final")
    p.add_argument("--force-tts", action="store_true", help="ignore recorded audio and use TTS placeholder")
    p.add_argument("--allow-tts", action="store_true", help="allow TTS in a final non-preview pilot (logged)")
    p.add_argument("--allow-unverified", action="store_true", help="override verified-facts gate (logged)")
    _add_dry(p)

    # Phase 03: Gemini text layer
    t = sub.add_parser("topics", help="generate 5 video topic ideas")
    _add_dry(t)

    rs = sub.add_parser("research", help="generate research.md and facts.json for a topic")
    rs.add_argument("slug")
    rs.add_argument("topic")
    rs.add_argument("--force", action="store_true", help="overwrite imported Deep Research")
    _add_dry(rs)

    ri = sub.add_parser("research-import", help="import a Gemini Pro Deep Research export (.md/.txt/.docx)")
    ri.add_argument("slug")
    ri.add_argument("file")
    ri.add_argument("--topic", default=None, help="override inferred topic")
    _add_dry(ri)

    sc = sub.add_parser("script", help="generate spoken script + readability check (backup when Claude script not used)")
    sc.add_argument("slug")
    sc.add_argument("--force", action="store_true", help="overwrite an imported Claude script")
    _add_dry(sc)

    si = sub.add_parser("script-import", help="import Claude's script_claude_vN.md -> scenes -> imageprompts -> package")
    si.add_argument("slug")
    si.add_argument("--no-chain", action="store_true", help="only import script.json + RECORD_ME.md without running scenes/imageprompts/package")
    si.add_argument("--allow-unverified", action="store_true", default=True, help="allow unverified facts during initial draft packaging")
    _add_dry(si)

    sn = sub.add_parser("scenes", help="generate scenes.json from script + facts")
    sn.add_argument("slug")
    _add_dry(sn)

    ip = sub.add_parser("imageprompts", help="generate image_prompts.md from scenes.json")
    ip.add_argument("slug")
    _add_dry(ip)

    pk = sub.add_parser("package", help="generate titles, thumbnail ideas, description, tags")
    pk.add_argument("slug")
    pk.add_argument("--allow-unverified", action="store_true", help="override verified-facts gate (logged)")
    _add_dry(pk)

    mk = sub.add_parser("make", help="run research -> script -> scenes -> imageprompts -> package")
    mk.add_argument("slug")
    mk.add_argument("topic")
    mk.add_argument("--force", action="store_true", help="overwrite imported Deep Research")
    _add_dry(mk)

    fc = sub.add_parser("facts", help="list or verify numbers in facts.json")
    fc.add_argument("slug")
    fc.add_argument("--verify", dest="verify_id", default=None, help="mark FACT_ID as verified")
    _add_dry(fc)

    # Phase 04: Telegram control bot (retired polling mode — emergency fallback via --polling)
    bt = sub.add_parser("bot", help="run the Telegram control-panel bot (use --polling for emergency fallback)")
    bt.add_argument("--ping", action="store_true", help="send one online message to ADMIN_CHAT_ID and exit")
    bt.add_argument("--polling", action="store_true", help="delete webhook and run local polling fallback")
    _add_dry(bt)

    # Phase Bot Cloud: PC worker + webhook management
    wk = sub.add_parser("worker", help="run the PC job worker polling the 24/7 Cloudflare Worker")
    wk.add_argument("--once", action="store_true", help="poll once, run at most one job, and exit")
    _add_dry(wk)

    clw = sub.add_parser("cloud", help="manage Cloudflare Worker Telegram webhook & Google Drive OAuth")
    clw.add_argument("action", choices=["webhook-on", "webhook-off", "gdrive-auth"])
    clw.add_argument("--client-secret", default=None, help="path to Google OAuth client_secret_*.json")
    _add_dry(clw)

    cj = sub.add_parser("cloud-job", help="execute a cloud pipeline job inside GitHub Actions")
    cj.add_argument("--command", dest="job_command", required=True)
    cj.add_argument("--slug", nargs="?", const="", default="")
    cj.add_argument("--args", nargs="?", const="", default="")
    cj.add_argument("--job-id", type=int, default=0)
    _add_dry(cj)

    # Phase 05: Shorts and thumbnails
    sh = sub.add_parser("shorts", help="pick and render 3-4 vertical 9:16 Shorts")
    sh.add_argument("slug")
    sh.add_argument("--preview", action="store_true", help="half-res fast preview")
    _add_dry(sh)

    th = sub.add_parser("thumbs", help="generate 3 thumbnail variants + phone-size contact sheet")
    th.add_argument("slug")
    _add_dry(th)

    # Phase 06: Full pipeline orchestrator, buffer, tracking, backup, cleanup
    rn = sub.add_parser("run", help="run resumable full pipeline from topic through thumbs")
    rn.add_argument("slug")
    rn.add_argument("--topic", default=None, help="topic description (optional if resuming)")
    rn.add_argument("--force", action="store_true", help="re-run even already completed stages")
    rn.add_argument("--preview", action="store_true", help="720p preview render")
    rn.add_argument("--allow-tts", action="store_true", help="allow TTS in final render (logged)")
    rn.add_argument("--allow-unverified", action="store_true", help="override verified-facts gate (logged)")
    _add_dry(rn)

    bf = sub.add_parser("buffer", help="list finished-but-unpublished videos (target: 3 ready)")
    _add_dry(bf)

    pb = sub.add_parser("published", help="mark a project published, log to tracking.csv, and back up")
    pb.add_argument("slug")
    pb.add_argument("url")
    pb.add_argument("--allow-unverified", action="store_true", help="override verified-facts gate (logged)")
    _add_dry(pb)

    st_p = sub.add_parser("stats", help="print weekly watch hours and 1,000 subs / 8,000 watch hours progress")
    _add_dry(st_p)

    cl = sub.add_parser("clean", help="delete build/ cache for a published project (or --all-published)")
    cl.add_argument("slug", nargs="?", default=None)
    cl.add_argument("--all-published", action="store_true", help="clean build/ caches for all published projects")
    cl.add_argument("--yes", action="store_true", help="skip interactive confirmation")
    _add_dry(cl)

    im = sub.add_parser("images", help="pull Gemini images from Drive Inbox or auto-generate via Workers AI FLUX")
    im.add_argument("action", choices=["pull", "auto", "redo"])
    im.add_argument("slug")
    im.add_argument("target", nargs="?", default=None, help="target image name for redo (e.g. IMG05)")
    im.add_argument("note", nargs="*", help="optional redo note")
    im.add_argument("--only", default=None, help="comma-separated subset for auto (e.g. IMG01,thumb_obj_A)")
    _add_dry(im)

    rl = sub.add_parser("release", help="build release pack or post due releases to Telegram channel")
    rl.add_argument("action", choices=["pack", "post", "list"])
    rl.add_argument("slug", nargs="?", default=None)
    rl.add_argument("--thumb", default="A", help="thumbnail variant A/B/C (default A)")
    _add_dry(rl)

    # Phase 07: Public Telegram channel (daily facts)
    ch = sub.add_parser("channel", help="manage daily Telegram channel facts bank and posting")
    ch.add_argument("action", choices=["build-bank", "post", "draft", "test-post"])
    ch.add_argument("--count", type=int, default=1, help="number of facts to post or draft")
    _add_dry(ch)

    ba = sub.add_parser("brand-assets", help="export Detective Buck channel avatar, banner, watermark, bug_head")
    _add_dry(ba)

    lg = sub.add_parser("logo", help="download official company logo from Wikidata/Wikimedia Commons")
    lg.add_argument("slug")
    lg.add_argument("company")
    lg.add_argument("--approve", action="store_true", help="mark downloaded logo as approved for thumbnails")
    _add_dry(lg)

    return ap


def main(argv: list[str] | None = None) -> int:
    from .logging_setup import setup_logging
    setup_logging()
    args = build_parser().parse_args(argv)
    dry = bool(getattr(args, "dry_run", False))

    if args.command == "doctor":
        from . import doctor
        return 0 if doctor.run(dry_run=dry) else 1
    if args.command == "render":
        from .render.pipeline import render_project
        render_project(
            args.slug, preview=args.preview, dry_run=dry,
            allow_tts=bool(getattr(args, "allow_tts", False)),
            allow_unverified=bool(getattr(args, "allow_unverified", False)),
            allow_missing_images=bool(getattr(args, "allow_missing_images", False)),
        )
        return 0
    if args.command == "pilot":
        from .pilot import run_pilot
        run_pilot(
            args.slug, dry_run=dry, preview=args.preview, force_tts=args.force_tts,
            allow_tts=bool(getattr(args, "allow_tts", False)),
            allow_unverified=bool(getattr(args, "allow_unverified", False)),
        )
        return 0
    if args.command == "topics":
        from .gemini import steps
        data = steps.run_topics(dry_run=dry)
        for i, item in enumerate(data.get("topics", []), start=1):
            print(f"{i}. [{item.get('slug')}] {item.get('title')} — {item.get('hook')}")
        return 0
    if args.command == "research":
        from .gemini import steps
        doc = steps.run_research(args.slug, args.topic, dry_run=dry, force=bool(getattr(args, "force", False)))
        print(f"Research saved for {args.slug} ({len(doc.get('facts', []))} facts, grounded={doc.get('grounded')})")
        return 0
    if args.command == "research-import":
        from . import research_import as RI
        res = RI.import_deep_research(args.slug, args.file, topic=args.topic)
        print(
            f"Imported Deep Research for {res['slug']}: {res['facts_count']} facts "
            f"({res['weak_source_count']} weak/unconfirmed: {', '.join(res['weak_fact_ids']) or 'none'})"
        )
        return 0
    if args.command == "script":
        from .gemini import steps
        doc = steps.run_script(args.slug, dry_run=dry, force=bool(getattr(args, "force", False)))
        rep = doc.get("readability", {})
        print(f"Script saved for {args.slug} ({len(doc.get('sections', []))} sections, Flesch={rep.get('overall_flesch')}, flagged={rep.get('flagged_count')})")
        return 0
    if args.command == "script-import":
        from . import script_import as SI
        res = SI.import_claude_script(
            args.slug,
            run_chain=not bool(getattr(args, "no_chain", False)),
            dry_run=dry,
            allow_unverified=bool(getattr(args, "allow_unverified", True)),
        )
        print(
            f"Imported Claude script {res['source_file']} for {res['slug']}: "
            f"{res['sections_count']} sections, {res['total_words']} words, Flesch={res['flesch']}, "
            f"flagged={res['flagged_count']}, rounding_issues={len(res['rounding_issues'])}"
        )
        if res.get("scenes_count"):
            print(f"  Chain complete: {res['scenes_count']} scenes, {res['titles_count']} titles, RECORD_ME.md ready")
        return 0
    if args.command == "scenes":
        from .gemini import steps
        doc = steps.run_scenes(args.slug, dry_run=dry)
        print(f"Scenes saved for {args.slug} ({len(doc.get('scenes', []))} scenes, validated OK)")
        return 0
    if args.command == "imageprompts":
        from .gemini import steps
        p = steps.run_imageprompts(args.slug, dry_run=dry)
        print(f"Image prompts saved to {p}")
        return 0
    if args.command == "package":
        from .gemini import steps
        doc = steps.run_package(args.slug, dry_run=dry, allow_unverified=bool(getattr(args, "allow_unverified", False)))
        print(f"Packaging saved for {args.slug} ({len(doc.get('titles', []))} titles, {len(doc.get('thumbnails', []))} thumbnails)")
        return 0
    if args.command == "make":
        from .gemini import steps
        res = steps.run_make(args.slug, args.topic, dry_run=dry, force=bool(getattr(args, "force", False)))
        print(
            f"make complete for {res['slug']} (model={res['model']}): "
            f"{res['facts_count']} facts, {res['sections_count']} sections, "
            f"{res['scenes_count']} scenes, {res['titles_count']} titles"
        )
        return 0
    if args.command == "facts":
        from .gemini import steps
        if args.verify_id:
            f = steps.verify_fact(args.slug, args.verify_id, verified=True)
            print(f"Verified {f['id']}: {f['claim']} ({f['value']} {f.get('unit', '')})")
        else:
            steps.print_facts(args.slug)
        return 0
    if args.command == "bot":
        if getattr(args, "polling", False) and not dry:
            from . import worker as WKR
            res = WKR.webhook_off()
            print(f"[bot --polling] Deleted webhook: {res.get('ok')}")
            print("To switch back to 24/7 Cloudflare Worker: python -m btb cloud webhook-on")
        from .bot import app as bot_app
        bot_app.run_bot(dry_run=dry, ping_only=bool(getattr(args, "ping", False)))
        return 0
    if args.command == "worker":
        from . import worker as WKR
        WKR.run_worker_loop(once=bool(getattr(args, "once", False)))
        return 0
    if args.command == "cloud":
        from . import worker as WKR
        if args.action == "webhook-on":
            res = WKR.webhook_on()
            info = res.get("getWebhookInfo", {}).get("result", {})
            print(f"Webhook ON -> {info.get('url')} (pending={info.get('pending_update_count', 0)})")
            return 0 if res.get("setWebhook", {}).get("ok") else 1
        if args.action == "webhook-off":
            res = WKR.webhook_off()
            print(f"Webhook OFF -> ok={res.get('ok')}")
            return 0 if res.get("ok") else 1
        if args.action == "gdrive-auth":
            if not args.client_secret:
                print("ERROR: --client-secret <path/to/client_secret.json> is required")
                return 2
            from pathlib import Path
            from .cloud.drive_api import run_local_oauth_flow
            run_local_oauth_flow(Path(args.client_secret), set_gh_secrets=not dry)
            return 0
    if args.command == "cloud-job":
        from .cloud.runner import run_cloud_job
        status, msg = run_cloud_job(args.job_command, slug=args.slug, args=args.args, job_id=args.job_id)
        print(msg)
        return 0 if status == "done" else 1
    if args.command == "shorts":
        from .shorts import pipeline as sh_pipe
        res = sh_pipe.generate_shorts(args.slug, dry_run=dry, preview=args.preview)
        print(f"Shorts for {args.slug}: {len(res['shorts'])} clips -> {res['posting_md']}")
        return 0
    if args.command == "thumbs":
        from .thumbs import compose as th_comp
        res = th_comp.generate_thumbnails(args.slug)
        print(f"Thumbnails for {args.slug}: {len(res['thumbnails'])} variants + {res['contact_sheet']}")
        return 0
    if args.command == "run":
        from . import orchestrator
        res = orchestrator.run_pipeline(
            args.slug, topic=args.topic, force=args.force, dry_run=dry, preview=args.preview,
            allow_tts=bool(getattr(args, "allow_tts", False)),
            allow_unverified=bool(getattr(args, "allow_unverified", False)),
        )
        print(f"Pipeline '{res['slug']}' reached stage '{res['stage']}' (executed: {', '.join(res['executed']) or 'none'})")
        return 0
    if args.command == "buffer":
        from . import tracking
        items = tracking.get_buffer()
        print(f"Buffer ({len(items)}/3 target):")
        for it in items:
            print(f"  - {it['slug']} ({it['stage']})")
        return 0
    if args.command == "published":
        from . import orchestrator
        res = orchestrator.mark_published(
            args.slug, args.url, dry_run=dry,
            allow_unverified=bool(getattr(args, "allow_unverified", False)),
        )
        print(f"Published {res['slug']} ({res['url']}) | {res['backup_status']}")
        if res.get("channel_status"):
            print(f"Channel: {res['channel_status']}")
        return 0
    if args.command == "stats":
        from . import tracking
        print(tracking.format_stats(tracking.compute_stats()))
        return 0
    if args.command == "clean":
        from . import orchestrator
        confirmed = bool(args.yes)
        if getattr(args, "all_published", False):
            if not confirmed:
                ans = input("Delete build/ caches for ALL published projects? [y/N]: ").strip().lower()
                confirmed = ans in ("y", "yes")
            print(orchestrator.clean_all_published(confirmed=confirmed))
            return 0
        if not args.slug:
            print("Specify a project slug or pass --all-published.")
            return 2
        if not confirmed:
            ans = input(f"Delete build/ cache for published project '{args.slug}'? [y/N]: ").strip().lower()
            confirmed = ans in ("y", "yes")
        print(orchestrator.clean_project(args.slug, confirmed=confirmed))
        return 0
    if args.command == "images":
        if args.action == "pull":
            from . import drive as DRV
            res = DRV.pull_inbox_images(args.slug)
            print(res["message"])
            if res.get("unmatched"):
                print("Unmatched files (rename or send in Telegram):", ", ".join(res["unmatched"]))
            return 0 if res.get("ok") else 1
        if args.action == "auto":
            from . import images_auto as IA
            only = [x.strip() for x in args.only.split(",") if x.strip()] if getattr(args, "only", None) else None
            res = IA.run_auto_images(args.slug, only=only)
            print(f"Auto-images for {args.slug}: {res['count']} image(s), ~{res['total_neurons_est']} neurons "
                  f"(today: {res['neurons_used_today']}/10000) in {res['elapsed_s']}s -> {res['contact_sheet']}")
            return 0
        if args.action == "redo":
            from . import images_auto as IA
            if not args.target:
                print("Specify an image name: python -m btb images redo <slug> IMG05 [note]")
                return 2
            note = " ".join(args.note or []).strip()
            res = IA.run_auto_images(args.slug, only=[args.target], extra_note=note, seed_offset=int(time.time()) % 997 + 1)
            print(f"Redone {args.target} for {args.slug}: ~{res['total_neurons_est']} neurons")
            return 0
    if args.command == "release":
        from . import release as REL
        if args.action == "pack":
            if not args.slug:
                print("Specify a project slug: python -m btb release pack <slug>")
                return 2
            res = REL.build_release_pack(args.slug, thumb=args.thumb)
            print(f"Release pack ready in {res['release_dir']}: thumb={res['thumb_bytes']//1024}KB, "
                  f"teaser={res['teaser_bytes']/(1024*1024):.2f}MB ({res['teaser_cut_s']}s+3s), caption={res['caption_chars']} chars")
            return 0
        if args.action == "post":
            res = REL.post_due_releases(dry_run=True if dry else None)
            print(res["message"])
            return 0 if not res["failed"] else 1
        if args.action == "list":
            print(REL.format_releases_list())
            return 0
    if args.command == "channel":
        from .channel import bank as ch_bank
        from .channel import poster as ch_post
        if args.action == "build-bank":
            res = ch_bank.build_bank_from_projects()
            print(f"Facts bank updated: {res['total']} total ({res['added']} added, {res['unposted_verified']} unposted verified)")
        elif args.action == "post":
            res = ch_post.post_daily(count=args.count, dry_run=dry)
            print(res["message"])
        elif args.action == "draft":
            drafts = ch_bank.draft_new_facts(count=args.count, dry_run=dry)
            print(f"Drafted {len(drafts)} unverified fact(s) into data/facts_bank.json for admin approval.")
        elif args.action == "test-post":
            res = ch_post.test_channel_post()
            print(res["message"])
        return 0
    if args.command == "brand-assets":
        from . import brand_assets as BA
        out = BA.export_channel_brand_assets()
        for k, v in out.items():
            print(f"  {k}: {v}")
        return 0
    if args.command == "logo":
        from .thumbs import logo as LOGO
        res = LOGO.fetch_company_logo(args.slug, args.company, approve=bool(getattr(args, "approve", False)), dry_run=dry)
        print(res["message"])
        return 0 if res["status"] in ("ok", "dry_run") else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
