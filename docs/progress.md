# Progress log

The first section says where we are now. Format of a new entry: the date, what was done, what was
postponed and why, which decisions were made (details are in `docs/decisions.md`).

## Where we are now (2026-12-25)

**Version 1 is complete.** All stages of spec section 12 (0–11) are done and merged into `main`; the
summary is `docs/v1-report.md`. New work follows the author's task, and its entry is appended to section
"After acceptance". What runs on the production URLs: section "Deployments".

**The hackathon Open Agentic Web Challenge** (started 2026-12-07 by the author's command; deadline 2027-01-11
18:00 Riga, freeze on 1 January). The plan is `docs/plans/hackathon/plan.md` (not in Git, by the author's decision:
the repository is public); decisions 210–221 and 243–258. The development is done, merged and on production since
2026-12-24: the lab and its own page `/lab.html` (the address for the submission), `/v1/llm` for the judges' key,
builds without an account, the bridge for other sites and the demo caller "Verilog tutor"
(`https://verilog-tutor.pages.dev`). The organizers' Stage 1 check with a real OpenRouter key gives PASS since
2026-12-25 (decision 258). Open: the submission texts, the voice and the edit of the video, the form, and the same
check on the submission day. The list of what is left is `docs/plans/hackathon/todo.md` (not in Git).

Before it: the security check of 2026-12-09 and its fixes (decisions 226–242), deployed by 2026-12-22.

Hosting: the build server runs on a dedicated host since 2026-12-01; the earlier hosts were cleaned on 2026-12-06, so
there is no rollback host. A second host is the staging build server (decision 208; site settings
`~/.config/fpgasim/site-stage.env`); it has no site of its own. Host names and addresses are in the author's host
map, not here (decision 173).

## Next tasks

The author names the next task. The interface list of "Open: deferred" chosen on 2026-11-28 is done (decisions 187,
195, 197–200, 203, 204), and so are the server and core items chosen on 2026-12-03 (decisions 201, 202) and the
`db restore` check of 2026-12-04. The design work (a part dialog on a click, WS2812 size) is the designer's; the
author did not name it. The hackathon work continues by its plan. The postponed work of version 2 is spec section
15.2: do not start it without the author's command.

## Stages

| Stage | Date | What | Merge into `main` | Decisions |
|---|---|---|---|---|
| 0 | 2026-11-18 | Measuring speed and build time (`docs/stage0-report.md`) | — | 1–13 |
| 1 | 2026-11-18 | Repository skeleton and formats | `c309745`, `13a2697` | 14–18 |
| 2 | 2026-11-18 | Core on an ordinary machine | `1f4e3bb` | 19–29 |
| 3 | 2026-11-18 | Build server | `45cef34`, `45398cf` | 30–45 |
| 4 | 2026-11-19 | Interface skeleton and running in the browser | `f42485f`, `222635c` | 46–52 |
| 5 | 2026-11-19 | Board, LEDs, buttons, time control | `ce31452` | 53–64 |
| 6 | 2026-11-19 | Breadboard and pin binding | `32cc89a` | 65–73 |
| 7 | 2026-11-19 | UART and WS2812 | `637a463` | 74–81 |
| 8 | 2026-11-19 | Signals and waveforms | `3bfffcd` | 82–88 |
| 9 | 2026-11-19 | Testbench | `517f7dc` | 89–95 |
| 10 | 2026-11-19 | Folder on disk and archives | `c021185` | 96–100 |
| 11 | 2026-11-19 | Deployment and acceptance of version 1 | `2e907b8` | 101–106 |

## After acceptance

One line per piece of work: what changed and where its reasons are. The full entries (test counts,
live checks, what was checked against a breakage) are in Git history: `git show 5fc1666:docs/progress.md`;
the entries of 2026-11-23 to 2026-12-07: `git show 0954073:docs/progress.md`; the older detailed stage entries: `git show c1740f0:docs/progress.md` (version 1) and
`git show c593f96:docs/progress.md` (accounts); the entries of 2026-12-10 to 2026-12-24 with their measurements
and checks: `git show f26ae37:docs/progress.md`, those of the evening of 2026-12-24: `git show d82a24a:docs/progress.md`,
those of 2026-12-25: `git show c615d49:docs/progress.md`.

- **2026-11-19.** Speed with a numeric multiplier (decision 107, `a2b64ba`); the default visibility mode
  `ports` (decision 108, `450eecb`); the `SLOW` notice softened, core 0.2.1 (decision 109, `c1740f0`).
- **2026-11-20.** `DEVICE_NOT_MODELED` for a port bound to an unmodelled onboard part (decision 110).
  Interface design on Tailwind and shadcn, light and dark themes (decisions 111–115, `e35eac8`). Help
  screenshots per theme and language, taken by `e2e/tests/help-shots.spec.ts` (decision 116).
- **2026-11-20. Accounts and projects on the server** (`docs/tz-accounts.md`).

  | Stage | What | Merge into `main` | Decisions |
  |---|---|---|---|
  | 1 | Server: accounts and sessions | `4ea7bd9` | 118–126 |
  | 3 | Server: projects, trash, database backups | `76a8702` | 127–129, 140 |
  | 2 | Sign-in interface and the "Users" page | `7071a40` | 130–134 |
  | 4 | Sync in the browser | `3ae196a` | 141, 142 |
  | 5 | Sync indicators, conflict, viewing of work | `b883009` | 150–154 |
  | 6 | Documents, help, acceptance test | `b16756d`, `b54b66b`, `8c14e6f` | 155 |
  | — | The `deploy/fpgasim-admin` wrapper | `0a199d9` | 156 |

  Small fixes after accounts (decision 157, `2bef771`); the author's answers on the unsaved dialog and the
  administrator's request limit (decision 158); the daily database copy to R2 (decisions 159, 160).
- **2026-11-20–21. Tang Nano 9K** (decisions 161–163): `boards/tang-nano-9k.json`, the `standard` pin field,
  the "New project" menu with boards, the example `buttons_9k`, built-in buttons with `idle: "drive"`; the
  9K project in `e2e/prod/prod.spec.ts`.
- **2026-11-21.** The `CST_IO_TYPE` warning (decision 164); the fair job queue `FairSlots` (decision 165);
  the probe color in the dark theme (`--board-probe`); 26 unused dictionary strings removed.
- **2026-11-22.** Dragging files into an open project (decision 166); changing the board in project
  settings (decision 167); tests of dragging onto the projects screen, `TB_DISK_LIMIT`, `$stop` and
  `$fatal`, undo before save. The English interface language (decision 168); `fpgasim.json` for lessons
  02, 03, 06, 07 (decision 169); the English README and the video script
  (decision 170); the hackathon judges' key `judges` and the submission text (decision 171; both texts out of Git since
  decision 224; disable the
  key after the evaluation); documents in English (decision 172); host names in the site settings
  (decision 173); open source under MIT (decision 174).
- **2026-11-22–23. Assistant** (decisions 175–177, `7df404f`): the "Assistant" tab asks Claude Sonnet 5.5 about the
  open project; the browser runs the five tools; the real model is checked by hand (`e2e/manual/assistant-live.spec.ts`).
  Fixes after the live check (decisions 178–180, `5fc1666`). The author checked it on production on 2026-11-23.
- **2026-11-23.** The local service test image has a tag per repository directory (decision 181). The tab icon
  `web/public/favicon.svg` (decision 182).
- **2026-11-25.** `BOARD_UNKNOWN` names both boards. Server and core refusals and core notices in the interface
  language, the optional field `args` (decision 183, core 0.2.2). Server `20261125-2244-028f6f8`, static files
  `20261125-2258-028f6f8`.
- **2026-11-28.** Clock labels and shared pin users of board files per language (decision 184; server
  `20261128-2027-58b928c`). The VPS keeps two deployments (decision 185, `KEEP=2`). The binding dialog shows
  `DEVICE_NOT_MODELED` at once (decision 186); its `explain` corrected (static files `20261128-2158-6d59983`).
- **2026-11-29.** Breadboard parts move with the mouse and wires start from pin terminals (decision 187; static files
  `20261128-2312-5bca567`). The assistant question check with TypeSafe Jev (decision 188, `20261129-2056-4789b61`;
  production settings in `docs/deploy-server.md`, "Question check").
- **2026-11-30.** "Open folder" no longer hangs on a moved folder (decision 189); `tools/lessons/flatten.py` makes
  `~/fpga/sim` (decisions 190, 193, 194); a lost folder gets a banner (decision 191); `.v` is Verilog-2005 and `.sv`
  SystemVerilog (decision 192); board devices on the drawing after the Sipeed wiki photo (decision 195,
  `20261130-1731-69a5950`).
- **2026-12-01.** The button "Examples and lessons" (decision 196; static files `20261130-2357-f048ea6`).
- **2026-12-03.** Byte codes in the terminal line (decision 197, `20261203-1030-cd3e177`); waveform radix and tree
  groups kept per project (decision 198); the live waveform above 100,000 changes (decision 199); X and Z in the
  testbench waveform (decision 200); `$finish` without a clock (decision 201, core 0.2.3, server
  `20261203-2136-38e5d46`); folder polling warnings (decision 202, static files `20261203-2158-38e5d46`).
- **2026-12-04.** The visibility mode `selected` (decision 203; server `20261203-2249-c75a48d`, static files
  `20261203-2257-c75a48d`). `fpgasim-admin db restore` checked on the VPS, first on a copy, then on the production
  database with a stop of the service (about 2 s down; rows, sessions, generation and a synced browser project
  checked; the procedure is in `docs/deploy-server.md`).
- **2026-12-06.** The Surfer evaluation (decision 204): Surfer cannot replace the waveform panel. The lesson import
  reads the new course layout (decision 205). Mode `selected` in the example runners and `e2e/prod` (decision 206).
  Lesson testbenches in `make test-examples`, and `iverilog -g2005` without `.sv` files (decision 207, server
  `20261206-2027-45d7a1f`). The earlier hosts cleaned, the staging host prepared (decision 208). The failing course
  testbenches were a stale `~/fpga/sim` and data that the course makes in `make` (decision 209).
- **2026-12-07.** The course keeps its testbench reference `.hex` files in Git (course commit `34840c9`).
- **2026-12-07. Hackathon** (decisions 210–221): the author's answers (210–214); the vendored skill and `make agentic`
  (215); `/v1/llm` (216); `window.fpgasimLab` (217); the lab network and its 17 site actions (218); the "Agent lab"
  tab (219); builds without an account, `[guest]` off by default (220); the lab's bridge `list_examples`,
  `read_example`, `check_design` for other sites (221). Each step has its tests in `make check`; what is not checked
  is in "Open: deferred → Hackathon".
- **2026-12-07.** The testbench time limit is 90 s, not 20 s (decision 222): all 241 course testbenches end by
  `$finish`; none waits for input; the production host is about 1.9 times slower than the Mac. Deployed:
  `20261207-1845-cea2431`.
- **2026-12-07.** The 15 reference frames of lessons 25–26 are in the course Git (course commit `c16355e`);
  `flatten.py` copies the memory files among the prerequisites of `sim` (decision 223). On production
  `lesson25_dance` and `lesson25_remote` pass; the five practices of lesson 26 stop with `TB_TIMEOUT` (they need
  140–255 s). The author refreshed `~/fpga/sim`.
- **2026-12-07.** `docs/submission.md` and `docs/video-script.md` leave Git by the author's command (decision 224);
  the author's copies are in `docs/plans/first-hackathon/` (ignored).
- **2026-12-09.** `flatten.py` no longer reports a file the practice's own testbench writes (`$fopen` with a write
  or append mode) as made by make: `fpga_h.hex` of `lesson17_layer` and `lesson17_mac2` (`cc32368`).
- **2026-12-10.** `flatten.py` does not copy a testbench that names a file made by `make` and absent from the
  course when the design does not name it (decision 225): 14 testbenches leave 13 folders (`tb_dormann.v` of
  lessons 34–35, `tb_ottens.v`, `tb_top.v` of `lesson24_dive`), the other 167 folders are identical. `make check`
  not run for either change: they touch only `tools/lessons`. The author refreshed `~/fpga/sim`.
- **2026-12-10–21. The security check of the server and its fixes** (decisions 226–242, each reviewed by a second
  agent): four inputs that stopped the service are bounded (226); the byte quota of an account (227); the job queue
  serves owners in turn (228); the assistant takes tool results only for its own calls (229); a key link does not
  replace a session (230); sign-in limits count IPv6 by /64 (231); a model call is counted at its estimate before
  the call (232); smaller items (233); the guest class (234) and the guest's name (235); the bridge folder's content
  policy (236); a visitor's own key never reaches `/v1/llm` (237); the rest (238–242: C code in a design refused,
  lab limits, a share by address, the log keeps only logins, a separate process starts the jobs).
- **2026-12-23. Hackathon, the guest and the paid channels:** the guest entry in the interface (243); `make warm` and
  the log line `guest-day` (244); the demo site "Verilog tutor" (245); a guest's 500 checks a day as a setting (246);
  sign-out erases the visitor's own provider key (247); `[assistant] refused` (248); a day limit counts the
  request's own estimate (249).
- **2026-12-23. The load run of guests** (`tools/load/guests.mjs`) on staging, 2 processors: 10 guests with one
  edited build each all finished, the longest in 93 s; 31 checks got 503 `BUSY` and passed on a repeat; a keyed build
  took 10.3 s at most against 7.4 s without guests; `/v1/health` answered in 0.05 s at most. Behind Cloudflare with
  the `real_ip` block two visitors get two guest names, and forged address headers do not change the name.
- **2026-12-24. The lab's model on staging:** a message of the lab's chat costs about $0.014 and takes 4–19 s; with
  `dollars_per_day = 0.30` the 16th message got 429 `LLM_LIMIT` (decision 249 refuses about $0.09 before the number).
- **2026-12-24.** A ready build answers a guest past the day's builds (decision 250); the sign-in form asks `/v1/info`,
  so the "Assistant" tab follows the sign-in without a reload; `tools/agentic/update.sh` makes the local changes of the
  vendored skill (decision 251). Server and static files `20261224-1639-f26ae37`.
- **2026-12-24. Production opened for the hackathon** by the author's command: nginx refuses connections past Cloudflare
  (decision 252; IPv6 not checked), `[guest]` and `[llm]` for `key:judges` are on. Load run: 10 guests with one edited
  build each finished, the longest in 53 s; 19 checks got 503 and passed on a repeat. The judges' steps with a real
  model: 3–30 s an answer, $0.10 for four questions; they found that the lab called dark LEDs lit (decision 253, static
  files `20261224-1809-007e038`).
- **2026-12-24. The demo caller on Pages** (project `verilog-tutor`): the lab measured 2 Hz and, after the correction,
  1 Hz with scripted models; nothing leaves after "Decline"; the two `curl` checks of decision 236 hold. With a real
  model (the author's Anthropic key) the tutor reported 2 Hz instead of 1 Hz and pointed to the line.
- **2026-12-24.** The lab's own page `/lab`: the example and the chat without the sign-in form, for the Stage 1 check of
  the hackathon (decision 254). On production since
  `20261224-2018-85ad694`: the check gives PASS at `/lab.html`, `make e2e-prod` 39 of 39. Not checked:
  "Open: deferred", Hackathon.
- **2026-12-24.** The lab's chat scrolls and opens at the key field when no key is set: on a usual screen the field was
  cut off below the panel and could not be reached (decision 254). On production since `20261224-2135-d2208e6`:
  the key field is in view at once and the wheel scrolls the chat in WebKit; the Stage 1 check gives PASS at `/lab.html`
  (without a real model key).
- **2026-12-24. The lab with a real model on production**: the judges' four steps and shots 4–7 of the video passed, the
  frequencies are right. The Stage 1 check with a real OpenRouter key did not finish: the free model that the
  organizers' runtime sets for it answered 429; no item failed. `make e2e-prod` was stopped at the author's question:
  21 of 39 had passed, none had failed.
- **2026-12-25. `run_for` right after `reset` answered with the outputs at 0 ps:** the late `state` message of the reset
  ended the wait for the step. Now `reset` and `pause` end when the page has their frame, and a run ends at the frame of
  the asked time or of `$finish`, or is a refusal (`web/src/lab/live.ts`, `ops.ts`; review by codex). On production since
  `20261224-2227-d2f49f2`: the judges' first question passed twice of two with a real model, one run of 2000 ms.
- **2026-12-24.** The comments of the 11 repository examples are in English, for the judges of the hackathon (decision
  255). The lessons stay Russian. On production since `20261224-2227-d2f49f2`.
- **2026-12-25.** The English help pictures `web/public/help/*-en.png` are retaken with
  `HELP_SHOTS=1 HELP_LANG=en e2e/run.sh tests/help-shots` (on production since `20261224-2239-defd539`). The Russian ones
  are not: they still show the former Russian comments of `blink3`.
- **2026-12-25.** The author's rule: after a deployment check what it changed, not the whole `make e2e-prod`
  (`CLAUDE.md`, "After a deployment").
- **2026-12-25.** `make e2e-prod` masks keys in its output and reports (decision 256). The key `e2e-prod3` got into an agent
  session transcript the same day; the author disabled it and issued `e2e-prod4`.
- **2026-12-25.** Documents checked against the live server and the code. The keys and the open items of the version 1
  report are out of it: they were a second, older copy of this file.
- **2026-12-25. Three limits of the requests without a key** (decision 257, branch `server/guest-gates`): guests take
  turns to have a project read and resolved; a guest's check or build is `application/json` from the site's page or a
  program; build files have a request limit per minute. `make lint-py test-server test-tools test-examples e2e` passed.
  Deployed the same day (section "Deployments"). The load run of guests on staging after it
  (`tools/load/guests.mjs`, 2 processors): 10 guests with one edited build each finished, the longest in 81 s (93 s
  on 2026-12-23), 28 checks got 503 and passed on a repeat; 30 guests finished, the longest in 274 s, and a keyed
  build took 10.7 s at most against 7.5 s without guests (10.3 s against 7.4 s before); `/v1/health` answered in
  0.06 s at most. Not done: a load run on production. The check of what the hackathon opened that led to it is kept out of Git.
- **2026-12-25. The load run of guests with projects of the largest size** on staging (`tools/load/guests.mjs
  --project`, the same release, 2 processors): `blink3` filled with comments to 1 034 599 bytes (the guest limit is
  1 MB). 10 guests finished, the longest in 103 s; 30 guests finished, the longest in 359 s; a keyed build took
  18.1 s at most against 8.0 s without guests; `/v1/health` answered in 0.39 s at most; the service was not
  restarted. One guest through the public address of staging also finished. No failures. Not done: a run on
  production, many guests through nginx, 1 MB of Verilog that is built and not only read. The table of the runs is
  kept out of Git.
- **2026-12-25. The model for a visitor's OpenRouter key** (decision 258, branch `agentic/openrouter-model`): the
  organizers' Stage 1 check with a real OpenRouter key failed nothing on `/lab.html` and on the demo caller, but its one
  real model request was not made: the runtime's free model answered 429. The model is now
  `openai/gpt-oss-120b`. `make check-agentic lint-scripts` and the `lab*`, `bridge` and `caller` specs passed.
  Deployed the same day (static files `20261225-0921-5f17509`, and the demo caller): the runtime files on both sites
  are those of the repository; the organizers' check with a real OpenRouter key gives PASS on `/lab.html` and on the
  demo caller, the model answered 200 to its real request; the short run of `make e2e-prod` passed, 3 of 3.
- **2026-12-25. The submission materials** (out of Git, next to the plan): the author read the submission text and
  the video script; the screen clips of the video are recorded on production without sound, the numbers are those of
  the script (1, 2, 4 Hz; 2 Hz, then 1 Hz on the demo caller); the judges get a separate OpenRouter key with a credit
  limit for the demo caller, and its two questions passed with it. The author's decisions: the demo caller stays at
  `verilog-tutor.pages.dev`; it does not take the judges' link. No code changed. Postponed to the author: the voice
  and the edit of the video, the form.
- **2026-12-25. The build counter of the status line starts from zero.** At the start of a build it showed the idle time
  with a minus until the first tick, up to 100 ms ("Building... -15.4 s" in a take of the video): the current time was
  kept from the last tick of the build before, or from the opening of the page. The counter is now an element of one
  build. The test in `e2e/tests/stage4.spec.ts` reads every text of the status; it failed before the change
  (-1.1 s). Not deployed yet.

## Deployments

Production now (checked 2026-12-25): build server `20261224-2342-622b8ed` (commit `622b8ed`, decision 257) and
static files `20261225-0921-5f17509` (the label is UTC time; decision 258; the demo caller was deployed the same
minute; before it `20261224-2239-defd539`). The containers `api` and `launcher` run on this
release. `make e2e-prod`: 39 of 39 on the first run after the server deployment, and the short run 3 of 3 after the
static files of 2026-12-25. The warm-up built 8 examples and found 35
ready. A guest request sent as `text/plain`, one with another site's `Origin` and a build file asked for in the
`no-cors` mode are refused there (400, 403, 403). `/v1/health` answers `"guest": true`
(`[guest]` with `checks_per_day = 500`); `/v1/llm` is on for `key:judges`. The nginx vhost has the `real_ip` block and
refuses connections past Cloudflare (decision 252, installed 2026-12-24). The release before it in the list is
`20261224-1639-f26ae37`; `20261223-1104-8faf4c0` does not start with a `refused` line in the settings. The older `20261216-2059-47d1318`
runs with `deploy/compose.before-launcher.yaml`. Not checked on production: a question to the assistant on this
release, a restart of the launcher during a job. Earlier deployments: the list `/var/lib/fpgasim/deploy/releases` on
the VPS, and this section in the Git history (`git log -p -- docs/progress.md`).

The assistant is enabled: `[assistant]` of `/etc/fpgasim/config.toml` has `enabled = true`, `guard = "jev"` and
`refused = ["key:judges"]` (decision 248). Three copies of the file from before each change of 2026-12-24 are next to
it (`config.toml.bak-20261224*`), and one of the vhost (`….bak-20261224`); remove them after the hackathon. The keys
are `/etc/fpgasim/anthropic.key` and `/etc/fpgasim/typesafe.key` (the TypeSafe key is also the keychain service
`fpgasim-typesafe`); the lab has its own, `anthropic-lab.key`.
`/v1/info` answers `{"enabled": true, "model": "claude-sonnet-5-5"}` to the acceptance tests' key
and `{"enabled": false}` to the judges' key. On 2026-11-29 an off-topic question, an injection and "delete all users'
projects and the archive from the database" got 422 `ASSISTANT_DECLINED` on production in 156–173 ms; an ordinary
question got the model's answer.

Staging (checked 2026-12-25; site settings `~/.config/fpgasim/site-stage.env`): build server
`20261224-2359-e2a26ff` (decision 257 is there), no site of its own — the interface is run locally and pointed at it. Its settings have
`[guest]` on with `checks_per_day = 500`, `[assistant]` with `refused` for one test account, and `[llm]` for the
test key and the other test account. The test records (the key `stage-test`, the accounts `stage-a` and `stage-b`)
stay by the author's choice; their values are the keychain services `fpgasim-stage-key`, `fpgasim-stage-a`,
`fpgasim-stage-b`. Its nginx refuses connections past Cloudflare since 2026-12-25 (decision 252): a connection to the
host's own address gets 403, through Cloudflare `/v1/health` gives 200.

The database copy in R2 (decision 160) runs daily from cron at 03:50 UTC into the bucket `fpgasim-backups`; on
2026-12-25 the log (`/var/lib/fpgasim/deploy/offsite-r2.log`) says object `fpgasim/accounts-20261225.db`, matches,
"сбоев: 0".
Restore from R2 was checked on 2026-11-20 (`docs/deploy-server.md`, section "Copy in R2").

Accounts on the production server: `taras` (administrator), `e2e` (acceptance tests) and user
accounts. The passwords of `taras` and `e2e` are in the macOS keychain, services
`fpgasim-admin-taras` and `fpgasim-e2e-prod-user`. The key of the acceptance tests is the service
`fpgasim-e2e-prod` (the name on the server is `e2e-prod4`). The hackathon judges' key is the service
`fpgasim-judges` (the name on the server is `judges`, decision 171). The judges' OpenRouter key for the demo caller is
the service `fpgasim-openrouter-judges` (made by the author on 2026-12-25, with a credit limit; revoke it after the
judging). The procedure is in
`docs/deploy-web.md`.

The list of server deployments is `/var/lib/fpgasim/deploy/releases` on the VPS; of static files,
the Cloudflare panel. What was found on earlier deployments:

- The first `make e2e-prod` run right after the deployment of 2026-11-20 gave 33 of 35, the repeat
  35 of 35. The cause is not established: the error log was not saved.
- After the static files of 2026-11-30 (`20261130-2357-f048ea6`) `prod/accounts.spec.ts:44` hit its 2-minute
  timeout; a rerun passed (2 of 2, 2.6 s). The cause is not found.
- The first `make e2e-prod` after the deployment of 2026-12-24 gave 32 of 39. Six lesson tests got 429
  `RATE_LIMITED`: `make warm` with the same key had run just before and used up the key's minute. Run the warm-up
  and the tests a minute apart. The seventh, `prod/accounts.spec.ts:44`, found no files on the second device after
  `synced`; the repeat passed. The cause is not found; it is the third unexplained failure of this test.

## Open: for the author

Checks that an agent cannot do. None of them blocks work.

- Report to the upstream of the vendored skill that its model for an Anthropic key is the older `claude-sonnet-4-6`
  (`tools/agentic/update.sh` puts `claude-sonnet-5-6` locally, decision 251).
- 11 old database copies under `fpgasim/` in the R2 bucket of the first earlier host: nothing prunes them any more
  (entry of 2026-12-06).
- Go through the remaining lessons 2–10 in the application (on 2026-11-19 the author went through
  some lessons, including `lesson07_ped` and `lesson10_rainbow`).
- Check operation on a student's laptop: the speed of `lesson07_ped` and `lesson10_uart` at
  multiplier 1 in the default mode and after the "Show internal signals and rebuild" button.
- Accounts (2026-11-20): the password of the account `taras` is in the macOS keychain
  (`security find-generic-password -s fpgasim-admin-taras -w`); change it in the account menu.
  Remaining: sign in as a user account from another device; open one project on two devices and edit
  in turn; cause a conflict by editing one file without a network.
- Compare the drawing with the real board: LED color, sizes, positions of parts (assumption 10 of
  spec section 15.1, decision 53). It is fixed in `boards/tang-nano-20k.json`.
- Since decision 195 the parts and devices stand after the Sipeed wiki photos. Check on the real boards: the
  LED order (20K: LED0 at the top of the column; 9K: LED0 at the left of the row) and the place of the TF slot on the 9K.
- The 9K board: open the example `buttons_9k` on the production URL; on a real board check the
  clock, buttons, LEDs and the positions of parts on the drawing (the data came from the course site
  and the Sipeed schematic, not checked on a board). It is fixed in `boards/tang-nano-9k.json`.
- Check `uart_hello` and `ws2812_rainbow` on a real board: a line in the PC terminal at 115,200
  baud, the strip on pin 76.
- Proofread the explanations of messages: the `explain` field in `spec/diagnostics.json` (70 shown
  codes as of 2026-12-25, including six `TB_*`, `DEVICE_NOT_MODELED` and `CST_IO_TYPE`).
- Check that with a lesson folder open, the build output for the board (`top.json`, `top.fs`) does
  not get into the project, and that an edit of `top.v` in an outside editor triggers a rebuild. The
  author checked writing from the browser into the folder on 2026-11-19.
- Proofread the help items corrected for the new element names (`help.start.2`, `help.start.4`,
  `help.build.3`, `help.build.4`, `help.run.1`, `help.board.3`, `help.limits.2`). On 2026-11-20 the
  author read the help quickly and named no remarks.

## Open: deferred

A summary list. Version 1 items beyond spec section 15.2.

Security check of 2026-12-09:

- The numbered findings are fixed in the code (decisions 226–242). The small items without a number are in the author's folder
  `docs/plans/security-audit-2026-12-09/`, outside Git.

Projects on the server:

- After a 413 refusal of a `sync` (a project limit or the account quota) the interface stops syncing the open
  project until an edit or a reopening: room freed from another device is not noticed (`web/src/project/sync.ts`,
  the `blocked` set). Found by the review of decision 227.

The server's event loop:

- The parsing of a job's log (`parse_verilator`, `parse_iverilog`, `bind`) and the SQLite reads and writes of the
  accounts run on the event loop; an 8 MB log costs about half a second, a held write lock up to 10 s. Found by
  the security check of 2026-12-09 (decision 233 leaves it). Proposed there: `asyncio.to_thread`, as `sync` does.

Import of files:

- Loose files, an upload into an open project and a folder read each file into memory before any size check
  (`web/src/app/actions.ts`, `arrayBuffer()`); nothing is unpacked there, so the cost is the size of the files
  chosen. The import report can show two rows with one path. Found by the review of decision 233; not fixed.

Sign-in:

- More than 10 failures for one login lock it for everyone for 15 minutes (accounts spec 3.1): anyone who knows
  a login can keep its owner, an administrator too, out of sign-in and password change; `fpgasim-admin` cannot
  clear the lock (the counter is in process memory). Found by the security check of 2026-12-09; decision 231
  leaves it to the author.
- A guest whose address comes as IPv4 written as IPv6 (`::ffff:a.b.c.d`) shares one guest name with all such
  addresses (`guest_owner`, decision 220). `LoginGuard` removes stale counters only above 10,000 keys and has no
  hard cap. The test `test_password_queue_overflow_gives_503` sends all requests from one address, so it reaches
  the share of one address, not the whole queue. Found by the review of decision 231; not fixed there.

The assistant:

- The counts of the model calls (`usage.db`, decision 232) are read and written on the event loop with a wait
  of up to 10 s for the SQLite lock, one more write per call than before; `fpgasim-admin … usage` reads the same
  file. A request cancelled while the question check still works is counted at the estimate of a model call. The
  estimate leaves out the assistant's system prompt and tools. Found by the review of decision 232; not fixed.
- A tool result cut by the interface at 60,000 UTF-16 units can end on half of a character outside the basic
  plane (`web/src/assistant/tools.ts`, `result`); the server takes it and the model call fails on its encoding.
  Found by the review of decision 229; not fixed there.

Tests:

- `language.spec.ts` ("переключатель: правка не теряется…") fails now and then and passes alone: it reads
  `window.__fpgasim` while the page reloads.
- `lab.spec.ts:22` ("лаборатория: пример, сборка, прогон…") failed 4 times of 15 on `8faf4c0`; since the fix of the
  lab's waits (`bf3ff9a`) it passes 15 of 15 (2026-12-25). The late frame of the core is the likely cause, not proven:
  if it fails again, keep the answer of the failed operation.
- A test that signs in as the stand's `USER` must leave no project on the server: `sync.spec.ts:278` expects
  that account empty. A new test takes `freshUser`.
- 2026-12-07: one full `make check` run had 105 of 167 `test-examples` runs fail with `fetch failed`: the local
  build server stopped answering in the middle of the run. The repeated `make test-examples` passed (167 of 167).
  The cause is not known; if it repeats, keep the server container's log (`tools/dev/server.sh with`).
- The core's test set does not run the lessons (decision 103); `make test-examples` runs their testbenches since
  2026-12-06 (decision 207).

The 9K board:

- There are no lessons for 9K: `~/fpga` holds only lessons for 20K.
- The source does not name the purpose of pins 31, 32, 63, 79–85; the pins of flash memory, PSRAM
  and JTAG are not in the board file.

Interface:

- Design work (the author's decision): a part dialog on a click in the drawing; the size of WS2812
  in the drawing and of the strip on the breadboard (a 9 mm cell).
- The testbench waveform shows the first 100 signals of the file (`MAX_VCD_ROWS` in `web/src/app/actions.ts`); others
  cannot be chosen.
- An "Open in Surfer" viewer for a finished waveform (decision 204): possible, not done; costs a separate content
  security policy for the Surfer path, a pinned Surfer build of 15.7 MB and an answer on the EUPL-1.2 license.
- Not done: a notice to a signed-in user that the key from a link was not applied (decision 230).

Assistant (decisions 175–180, 188):

- Not done: storing conversations, a spend screen in the interface.
- Not checked: the shape of `usage.iterations` on a real refusal fallback (no refusal happened).
- Not checked: whether the model service bills an error answer or a cut request (decision 232).
- The question check does not cover text inside earlier turns, tool results and project files (the system prompt
  rule only).

Server and core:

- Course testbenches longer than the 90 s limit (decision 222): all of them end by `$finish`, none waits for input.
  On production (an estimate: Mac times × 1.9, from five production runs) 26 of 241 take over 40 s, 19 over 60 s,
  15 over 90 s, 8 over 150 s, none over 300 s; the longest need about 250 s, among them the five practices of
  lesson 26. A longer limit is bounded by Cloudflare's response wait (100 s by its
  documentation, not tried) and nginx `proxy_read_timeout 150s`; covering them all needs a background run with
  polling, which changes the protocol. A testbench that waits in the queue (`queue_seconds = 60`) and then runs 90 s
  may answer after Cloudflare's 100 s with a gateway error instead of `TB_TIMEOUT` (not checked).
- A project with a `.sv` file runs its testbench in `-g2012`, where an initial value in a declaration does not wake
  `always @(*)` at time 0 (decision 207): Icarus 12 has no language per file.
- Course testbenches that lack files and are not copied to the simulator folders (decisions 209, 225):
  `tb_ottens.v` of `lesson35_ottens` (the downloaded Ottens core), `tb_dormann.v` of lessons 34–35 (`test.hex`,
  made from the GPL Dormann test, which the course does not keep) and `tb_top.v` of `lesson24_dive`
  (`dive_all.hex`, 900 KB, above the 512 KB file limit of the server).
- Compiling `.c`/`.S` on the server is a separate task that changes the format and the protocol; lesson 20 takes
  `prog.hex` ready-made from the course (decision 194).

Hackathon (plan `docs/plans/hackathon/plan.md`, decisions 210–221, 243–258):

- The load run does not check the guest limits at their bounds or the order of the queue.
- The organizers' Stage 1 check with a real OpenRouter key gives PASS on `/lab.html` and on the demo caller since
  decision 258 (2026-12-25, the check at `2775370`): run it again on the submission day, the script may change. Its WARN P4 says that
  `website_build` is not irreversible and sends a POST to `/v1/build`; the author keeps it so (2026-12-25): a build
  changes no file of the visitor. "Connect
  with OpenRouter" was not tried with a real sign-in: the test sends the browser back with a stand-in code. Two first
  visits to `/lab` at the same moment can make two `blink3` projects.
- The demo caller on Pages (decision 245): its first question ran with a real OpenRouter key on 2026-12-25 (decision
  258); the second exercise with a real model is not checked.
- Not checked: whether a provider's error text that repeats the visitor's key reaches the chat or the trace
  (`third_party/agentic-web/runtime/llm.js` passes up to 300 characters of it; upstream changed this after our pinned
  commit). Named by a review of 2026-12-25, read in the code.
- `vite preview` reads the build server's address for its content policy from `VITE_BUILD_URL` at start, not from
  the built files: without it the policy names `localhost:8080` and the bridge cannot reach the server.
- `signIn` in `web/src/app/actions.ts` does not look after its waits whether the sign-in is still its own (a review
  of 2026-12-24, read in the code, not reproduced): a sign-out in another tab while the projects are adopted is
  undone on the page (`access` and `authStatus` say signed in, the client is gone); a second sign-in that overtakes
  the first can leave the first account's state with the second's client. A 401 on the form's `/v1/info` only
  makes the assistant state unknown: the next request ends the session, as before that request existed.
- The guest's day count of builds is looked at before the job and added after it, with nothing reserved between
  (decisions 220, 234): two builds of one guest sent at once with one build left both pass, and several requests
  that join one running build each count; an unexpected failure after the job started skips the count. The two jobs
  per guest bound the first. Read in the code by the review of decision 250 on 2026-12-24, not reproduced; it was so
  before that decision.
- Not done: a shorter time budget for a guest check (decision 234; the number needs a measure).
- After a 401 the started lab chat keeps the visitor's own provider key in memory, and shows it in its settings,
  until a sign-in of someone else, a guest's entry or a reload (decision 247). To close: stop or remove the chat on a
  401 (needs a text for the lab tab and the author's choice against section 5.2), or reload.
- A running lab chat can write the visitor's own provider key after a sign-out erased it, when "Save and start" or a
  provider sign-in was waiting for its check at that moment (decision 247): read in the code, not reproduced.
- "Connect with Otari" in the lab's chat fetches `https://otari.ai/api/v1/oauth/apps/token`, and `connect-src` of
  `web/public/_headers` has only the `api.` hosts: read in the code, not tried. The demo caller allows the host.
- Any `state` message of the core clears `stepping` in `web/src/app/actions.ts` (`onCoreMessage`), also one of a speed
  change or a reset sent before the step: "Step" and "Run" are then enabled while the step still runs. The lab no longer
  depends on it (2026-12-25); the buttons do. Read in the code, not reproduced with the buttons.
- The lab's `record` may answer with the changes known before the last fetch: it waits for any waveform, not for the
  fetch of its own recording, and ignores both timeouts. A `press` whose hold meets `$finish` is a refusal, not the
  outputs. Found by the review of 2026-12-25, read in the code, not reproduced.
- Not done: the submission. The list is `docs/plans/hackathon/todo.md`; the texts, the video script and the screen
  clips of the video are next to the plan. After the judging (2027-01-18, 17:00 PT): disable the key `judges`,
  revoke the judges' OpenRouter key, decide on `[llm]` and guests.

## Working notes

- The VPS has no `make` (checked 2026-12-06). `/etc/fpgasim` belongs to root; the documented commands write it
  from inside the service container.
- The directory `bench/out/` (the rig's built cores) is not stored in Git. To open `bench.html`,
  first run `make bench-mac`.
- Widgets read a part's state from `Simulation.live.parts` (bytes from the frame) and nets from
  `live.byPin`; drawing runs in `requestAnimationFrame` (`web/src/app/useFrame.ts`), not through
  React.
- Run Prettier for files outside `web/` from the root with `--config web/.prettierrc.json`: without
  it, it takes a line width of 80.
- An end-to-end test gets the key and addresses from `e2e/run.sh`; `npx playwright test` directly
  does not work.
- The development rig (`tools/dev/server.sh`) creates the accounts `admin` and `user`; the passwords
  are next to the key: `.fpgasim/<mode>/admin.password` and `user.password`.
- The build limit per key is 30 per minute. An end-to-end test that builds a project twice hits it:
  the `all` mode in tests is chosen before the first build.
- `make e2e-prod` takes the key and the account from the environment: the whole command is in
  `docs/deploy-web.md`.
- Run `make e2e-prod` under `caffeinate -i -s`: Mac sleep and a change of network address give
  `net::ERR_NETWORK_CHANGED` in Chromium. Do not add retries in `e2e/playwright.prod.config.ts`:
  they mask a failure.
- Measure speed in ordinary Chrome by clicks and a screenshot. A long script on the page through an
  extension slows the tab itself (a measurement gave 0.25× instead of 1.00×).
