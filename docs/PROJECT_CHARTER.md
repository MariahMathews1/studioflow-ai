# Project charter

## Purpose and business objectives

StudioFlow AI will help a solo creator produce original educational TikTok videos
consistently, with understandable explanations and controlled costs. Build a
repeatable production process that reduces manual coordination while preserving
editorial judgment and final human approval.

Initial business goals:

- Validate whether viewers find short animated technical explanations useful.
- Complete one reviewable pilot before increasing production volume.
- Measure production time, cost per approved video, revision effort, and factual
  correction rates before optimizing throughput.
- Learn from available TikTok retention, completion, saves, and engagement data
  after publishing is authorized. Establish baselines before setting targets.
- Keep monthly operating spend strictly below $50 USD. Revenue and monetization
  are future possibilities, not assumptions or Phase 1 success criteria.

## Audience and editorial strategy

Serve technically curious people who want to understand how everyday technology
works without needing prior engineering knowledge. Explain essential terms and
use concrete visual examples. Initial topic areas are technology, science,
robotics, computing, and engineering.

Each video should answer one specific question with an original explanatory
sequence: a clear hook, a visual mechanism, and an accurate takeaway. Favor
mechanisms that benefit from animation over lists of trivia. Avoid recycled
clips, generic slideshow filler, sensational claims, and engagement bait.

## Product requirements

| Property | Initial target |
| --- | --- |
| Platform | TikTok only |
| Presentation | Faceless, original animated visual explanations |
| Audio | AI-generated narration with reviewed pronunciation |
| Captions | Animated and timed to narration |
| Geometry | Vertical 9:16, 1080 × 1920 pixels |
| Frame rate | 30 FPS |
| Duration | Approximately 65–90 seconds |
| Release gate | Human review and approval of the final artifact |

## First future pilot

**“How does a 3D printer know where to move?”**

Use a typical filament printer as a bounded example. Research the path from a
3D model through slicing and motion instructions to firmware and motor movement,
including how a printer establishes its starting position. Explain that hardware
and feedback arrangements vary. These are research questions, not a verified
script; sources and claims must be reviewed during Phase 2.

The pilot succeeds when one original video meets the format, factual, licensing,
caption, narration, and human review criteria. Publishing is a separate decision.
Phase 1 records the topic only; it does not create pilot content or media.

## Operating budget

The following is an internal allocation for future planning, **not vendor pricing
or authorization to spend**. Foundation setup incurs no paid API usage.

| Category | Planned monthly allocation |
| --- | ---: |
| Local workflow, storage, rendering, open-source tools | $0 incremental service fees |
| Optional text reasoning and research APIs | Up to $25 |
| Optional narration services | Up to $10 |
| Other project services | Up to $5 |
| Contingency | Up to $5 |
| Planning total | Up to $45 |

The $5 gap below the $50 ceiling leaves room for uncertainty. Include project
service subscriptions, usage charges, taxes, and fees when tracking actual spend.
Existing hardware is already available; electricity and any shared developer
subscription costs need an agreed allocation before production economics are
evaluated. Never assume that an existing subscription includes API usage.

Prefer local processing and free, appropriately licensed assets. Before enabling
a paid provider, require user authorization, pricing verification, estimated
request costs, a monthly ledger, and a deterministic guard against overspend.
Stop paid work when the next request could breach the approved budget. An
environment variable by itself cannot provide that protection.

## Scope and constraints

Phase 1 delivers documentation, a minimal application workspace, Python 3.12
virtual environment, prerequisite verification, and smoke tests. Development is
on an Apple Silicon MacBook Air M2; avoid assuming a CUDA GPU or always-on server.
Prefer serial local work and measure resource usage before adding concurrency.

Phases 2.1–2.6 implement typed contracts, offline providers, three specialized
workers, and deterministic in-memory orchestration with partial results, events,
usage provenance, and synthetic demonstrations.
Factual review is limited to supplied evidence and demonstrated with canned
verdicts. No real pilot content has been independently verified or approved.
Phase 2.7 implements an optional OpenAI Responses adapter and a spending-only
SQLite ledger: $5/month, $0.50/workflow, 3 attempted generations, and no retries
by default. This is an allocation inside the total operating budget, not a vendor
billing limit. No paid request or real credential inspection was performed.
Phase 2.8 adds a persistent SQLite workspace for projects, terminal workflow history,
completed/partial artifacts, spending references, and inspectable exports. The
owner separately verified the live connection after Phase 2.7; this persistence
milestone uses only mocks and isolated data. No real pilot content is approved.
Future phases may add checkpoint recovery, narration, caption alignment, Remotion, and FFmpeg
production workflows. FastAPI and React are dashboard candidates. LangGraph,
PostgreSQL, and Docker require a
demonstrated need and are deferred.

Phase 1 excludes live AI integrations, paid calls, video generation, a dashboard,
LangGraph, PostgreSQL, and automatic publishing. Initial scope also excludes
other social platforms, high-volume unattended production, and a commercial
multi-user service. Follow [ROADMAP.md](ROADMAP.md) for later completion criteria.
