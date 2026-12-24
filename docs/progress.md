# Progress log

The first section says where we are now. Format of a new entry: the date, what was done, what was
postponed and why, which decisions were made (details are in `docs/decisions.md`).

## Where we are now (2026-12-22)

**Version 1 is complete.** All stages of spec section 12 (0–11) are done and merged into `main`; the
summary is `docs/v1-report.md`. New work follows the author's task, and its entry is appended to section
"After acceptance". What runs on the production URLs: section "Deployments".

Latest work (2026-12-10): fixes after a security check. Four inputs that stopped the service
for everyone are bounded (decision 226); an account has a byte quota, and an erased project loses the records of
its deleted files (decision 227); the job queue serves owners in turn and limits the jobs of one owner (decision
228); the assistant takes tool results only as the answer to its own tool calls (decision 229); a link with a
key does not replace a session (decision 230); the sign-in limits by address count an IPv6 address by its
/64 network (decision 231); a model call is counted at its estimate before the call (decision 232); three smaller items
(decision 233); on 2026-12-16 the guest class (decision 234), the guest's name (decision 235), the bridge folder's
content policy (decision 236) and the visitor's key route in the lab (decision 237). These are deployed (2026-12-16) and pushed. On 2026-12-21 the
rest: decisions 238–242, merged and deployed on 2026-12-22. Before it (2026-12-10): `flatten.py` leaves out a testbench
that lacks a data file made by `make` (decision 225).

**The hackathon Open Agentic Web Challenge** (started 2026-12-07 by the author's command; deadline 2027-01-11). The
plan is `docs/plans/hackathon/plan.md` (not in Git, by the author's decision: the repository is public); decisions
210–221. Done and merged: plan steps 1–5 and step 6 parts 1–2 (the vendored skill, `/v1/llm`, `window.fpgasimLab`,
the lab network and site actions, the "Agent lab" tab, builds without an account, the lab's bridge). The server part
went to production with the deployment `20261207-1845-cea2431`, switched off: `/v1/health` answers `"guest": false`
and `/v1/info` answers `"llm": {"enabled": false}`. The interface part went out with the static files of
2026-12-16. The guest entry in the interface is done (decision 243). Open: the staging deployment and the
live checks (section "Open: deferred → Hackathon").

Hosting: the build server runs on a dedicated host since 2026-12-01; the earlier hosts were cleaned on 2026-12-06, so
there is no rollback host. A second host is prepared as a staging build server (DNS name, certificate, nginx, site
settings `~/.config/fpgasim/site-stage.env`); nothing is deployed there yet (decision 208). Host names and addresses
are in the author's host map, not here (decision 173). The move plan is in the Git history:
`git show f048ea6:docs/plans/2026-11-30-own-host.md`.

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
`git show c593f96:docs/progress.md` (accounts).

- **2026-11-19.** Speed with a numeric multiplier (decision 107, `a2b64ba`); the default visibility mode
  `ports` (decision 108, `450eecb`); the `SLOW` notice softened, core 0.2.1 (decision 109, `c1740f0`).
- **2026-11-20.** `DEVICE_NOT_MODELED` for a port bound to an unmodelled onboard part (decision 110).
  Interface design on Tailwind and shadcn, light and dark themes (decisions 111–115, `e35eac8`). Help
  screenshots per theme and language, taken by `HELP_SHOTS=1 e2e/run.sh tests/help-shots` (decision 116).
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
- **2026-12-07.** Documents checked against the live server and the course: `docs/progress.md` compressed (the full
  entries: `git show 0954073:docs/progress.md`), the closed items of "Open" removed (lesson 20 `prog.hex` is in all
  six folders; the `accounts-before-restore-…` file is gone from the VPS), `CLAUDE.md` rule 6 and the READMEs name
  `agentic/` and `third_party/`. Checked live: `/v1/health`, `/v1/info`, the release list, the R2 copy log. Not
  checked: the static files label (the Cloudflare panel). `make check` not run: it reads no Markdown.
- **2026-12-07.** `docs/submission.md` and `docs/video-script.md` leave Git by the author's command (decision 224);
  the author's copies are in `docs/plans/first-hackathon/` (ignored).
- **2026-12-09.** `flatten.py` no longer reports a file the practice's own testbench writes (`$fopen` with a write
  or append mode) as made by make: `fpga_h.hex` of `lesson17_layer` and `lesson17_mac2` (`cc32368`).
- **2026-12-10.** `flatten.py` does not copy a testbench that names a file made by `make` and absent from the
  course when the design does not name it (decision 225): 14 testbenches leave 13 folders (`tb_dormann.v` of
  lessons 34–35, `tb_ottens.v`, `tb_top.v` of `lesson24_dive`), the other 167 folders are identical. `make check`
  not run for either change: they touch only `tools/lessons`. The author refreshed `~/fpga/sim`.
- **2026-12-10.** Documents checked against the live server: `/v1/health`, `/v1/info`, the release list, the R2
  copy log and the running image match "Deployments"; the dates there and in "Where we are now" updated, the
  entries of 2026-12-09 and 2026-12-10 shortened, decision 225 keeps the rule without the review history
  (`git show d4b0f97:docs/decisions.md`). Not checked: the static files label (the Cloudflare panel).
- **2026-12-10. Security check of the server; four fixes** (decision 226): a string without its closing quote, a
  settings array of mixed value types, a body of hundreds of thousands of small values and a top module with
  thousands of wide ports each stopped the service for everyone; all four are bounded, each with a test. New
  messages `TOP_PORTS_TOO_WIDE` and `PORT_NAME_TOO_LONG`; new limits in spec section 8.5. Reviewed by a second
  agent (Codex). Checked: `make check` at `2043c99`; after the later changes `make test-server` and `make e2e` on
  the final code (two e2e tests fail on a loaded machine: "Open: deferred", Tests); over HTTP on the local server
  `/v1/health` waits at most 61 ms behind the worst bodies (0.36–0.46 s before the body check); all 180 course
  projects pass `/v1/check`; an e2e test reads the new message in the browser. Merged (`6896ac7`). Not deployed:
  needs `make deploy-server` and `make deploy-web` (`spec/diagnostics.json`). Postponed: the other findings.
- **2026-12-10.** Documents checked after that merge: decision 226 keeps the rules, the numbers and the rejected
  alternatives without the review history; "Where we are now" and "Next tasks" name the security work. Checked:
  the limits of spec section 8.5 against the constants in `server/fpgasim_server/`; production still answers
  `"guest": false` and `"llm": {"enabled": false}`. Not checked: the release label (no deployment was run).

- **2026-12-10. A byte quota of an account** (decision 227, a finding of the security check): an erased project
  loses the records of its deleted files, and the daily cleanup erases those left earlier; an account holds at
  most 50 MB of file contents and paths, the trash included; over the quota the oldest trash is erased first,
  then the request gets 413 with the reason `accountTooLarge`. The count of an account is a row of the `meta`
  table. Reviewed by a second agent (Codex): one defect fixed (the count was rolled back with a refused
  request). Checked: `make check`; over HTTP an account at the quota does not delay the `sync` of another
  account (median 4–22 ms; the first version, which summed the records per request, gave 500 to the other
  account when the per-minute limit was lifted).
  Deployed. Postponed: "Open: deferred", Projects on
  the server.

- **2026-12-10. The job queue** (decision 228, a finding of the security check): owners that keep a backlog
  get slots in turn with the others; one owner has at most 8 jobs running and waiting (429 `RATE_LIMITED`
  past that) and runs one testbench at a time. New limits `jobs_per_owner` and `testbenches_per_owner` in spec
  section 8.5. Reviewed by a second agent (Codex): the waited count and the wording of the rules fixed.
  Checked: `make check`; a model of the queue with two, three and five loading owners and with one owner of
  93 s testbenches serves another owner 8 times of 8 (the earlier queue: 0 of 8 and refusals). Not checked in
  a browser: no visible element changed. Deployed.
- **2026-12-10.** The texts of the two refusals of decisions 227 and 228 checked in a browser
  (`e2e/tests/limits.spec.ts`: the server answer is replaced, the test reads the sync error and the build
  status line); decisions 227 and 228 name the conditions of the measurement and what a shared key shares.

- **2026-12-10. The assistant conversation** (decision 229, a finding of the security check): tool results are
  taken only as the answer to the tool calls of the assistant turn before them, as strings of at most 64,000
  characters. Reviewed by a second agent (Codex): two defects of the new check fixed (the type of a text block
  was not compared; a tool name that is not a string gave 500). Checked: `make check`; the end-to-end test of
  the assistant runs a conversation with tools in a browser against the new check. Deployed.
  Postponed: "Open: deferred", The assistant.

- **2026-12-10. The link with a key** (decision 230, a finding of the security check): a value from a `#key=…`
  link is saved only after the server accepted it as a key and does not replace a session; a session token in a
  link is refused. Interface only. Reviewed by a second agent (Codex): the retry after an outage runs the whole
  sign-in order, a late answer changes nothing, a value that cannot be a header is refused in the browser. Needs
  `make deploy-web`. Not done: a notice to a signed-in user that the key from the link was not applied.
- **2026-12-11. The sign-in limits by address** (decision 231, a finding of the security check): the failure
  counter and the share of the password queue count an IPv6 address by its /64 network. Needs
  `make deploy-server`.

- **2026-12-11. The spend of the models** (decision 232, a finding of the security check): a call of the
  assistant or of the lab's model is written into `usage.db` at its estimate before the call and counted toward
  the daily limits while it runs; without the record there is no call; a call that may have been paid without an
  answer (the 100 s wait) stays counted at the estimate. Deployed. Not checked: the real model
  (the tests use the scripted ones); whether the model service bills an error answer or a cut request.

- **2026-12-11. Smaller items of the security check** (decision 233): the build files are
  `Cache-Control: private`; an account keeps its 20 newest sessions and the
  daily job deletes expired ones; the archive import does not inflate entries past the limits. Needs
  `make deploy-server` and `make deploy-web`.
- **2026-12-16. The guest class** (decision 234, a finding of the security check): one guest has at most two jobs
  running and waiting; guest checks that took a job have a day limit of 100. Guests stay off on production. Not
  done: a shorter time budget for a guest check (the budget is set by the operation; the number needs a measure). Deployed.
- **2026-12-16. The guest's name** (decision 235, a finding of the security check): a keyed hash of the address with
  a key made at start, so the log does not give the address back. Deployed.
- **2026-12-16. The bridge folder** (decision 236, a finding of the security check): `/bridge/*` gets the site's
  content policy without `frame-ancestors` and its own `404.html`; a detach and its new value stand in one block
  of `_headers` (the sandbox worker's too). Deployed; the two `curl` checks of the decision are not recorded as run.
- **2026-12-16. The visitor's key route** (decision 237, a finding of the security check): the lab's
  page refuses every request to this site's `/v1/llm` for a visitor the build server does not serve, so their own
  key never goes there by any path of the runtime. Deployed.
- **2026-12-21. The rest of the security check** (decisions 238–242), by the author's choice of 2026-12-21: C code in a
  design is refused by the Verilator tree; the lab limits actions per message, shows the whole edit and the address of a
  link; a share by address inside a lab key; the log keeps only logins of accounts; a separate process with the Docker
  socket starts the jobs. Deployed 2026-12-22.
  Push after the deployment: the decisions name what the older release lacks, and the repository is public.
- **2026-12-23. The guest entry in the interface** (decision 243, hackathon): the button "Continue without signing in"
  in the sign-in form when the server takes guests. Production shows no button until `[guest]` is turned on there.
  Sign-out reloads the page when the lab's chat was started, so the chat does not keep the key.
  Deployed 2026-12-23.
- **2026-12-23. The warm-up and the guests' day in the log** (decision 244): `make warm`, the log line `guest-day`.
  Deployed 2026-12-23.
- **2026-12-23. The demo site "Verilog tutor"** (decision 245): another site whose agent has the lab build and measure the
  visitor's code. Needs `make deploy-caller` with `FPGASIM_CALLER_PROJECT`, `FPGASIM_LAB_CALLERS` and guests on.
- **2026-12-23. The guest's day of checks is 500 on a server that takes guests** (decision 246, the author's choice):
  a setting of `[guest]`, the code default stays 100. Not set anywhere yet: guests are off on production, and staging
  has no deployment.
- **2026-12-23. Sign-out erases the visitor's own provider key of the lab's chat** (decision 247). Before, the next
  visitor of the same browser, a guest too, could spend it. `web/src/lab/providerKey.ts` removes the runtime's
  records (saved setups, the tab's setup, an unfinished provider sign-in, the localhost cookie) on "Sign out", on a
  401 during the work, when saved sign-in data is refused at startup and when a page starts with none. A mark in
  `localStorage` carries the erasing to the other tabs: they erase their own records and reload when their chat was
  started. The chat remembers who started it; any sign-in of someone else reloads the page, because the chat holds
  the key in memory. A unit test reads the copied runtime and fails on a storage name that is not listed.
  `window.__fpgasim.labProvider()` names the records present. A sign-in that replaces another saved one erases too; a 401 ends only the sign-in whose request was refused
  (findings of the reviews). Seventeen end-to-end tests in `lab-chat.spec.ts`. Needs
  `make deploy-web`. Postponed: the chat under the "Session ended" strip keeps the key in memory until a sign-in or a
  reload — the runtime has no way to stop a started chat (decision 219).
- **2026-12-23. Two limits on the paid model channels.** A key or account named in
  `[assistant] refused` gets 403 on `/v1/assistant` and sees the assistant as off (decision 248); the five day limits
  of the assistant and of the lab's relay refuse a request whose own estimate does not fit into what is left of the
  day (decision 249). Server only; `make deploy-server`, and the line `refused = ["key:judges"]` in `[assistant]` of
  the server's `config.toml`, are the author's steps. Postponed: nothing.
- **2026-12-23. The load run of guests** (`tools/load/guests.mjs`): many guests at once send checks and builds, a
  refusal (429, 503) is waited out, `/v1/health` and a keyed build are measured meanwhile. Through the public address
  the run is one guest; many guests go to the service's port through an SSH tunnel, each with an address of its own
  in `X-Real-IP`. Each guest also fetches both build files. On staging (deployment `20261223-2103-d84ab02`, 2 processors): `make warm` built 43 examples and
  lessons; 10 guests with one edited build each all finished, the longest in 93 s; 31 checks got 503 `BUSY` and
  passed on a repeat; a build with a key took 10.3 s at most against 7.4 s without guests; `/v1/health` answered in
  0.05 s at most. The run does not check the limits at their bounds or the order of the queue. The access matrix (no key, a wrong value, a key, an account, an administrator) matched decisions
  220 and 248. After the author installed the `real_ip` block in staging's nginx: a check from the Mac and a check
  from the staging host itself, both through Cloudflare, got two guest names in the service log; `X-Real-IP` and
  `X-Forwarded-For` forged through Cloudflare, and `CF-Connecting-IP` and `X-Real-IP` forged on the host's own
  address past Cloudflare, left the Mac's name; Cloudflare itself answers 403 to a forged `CF-Connecting-IP`. The host
  takes connections past Cloudflare. Postponed: the assistant tab under `refused` and `/v1/llm` with a real model
  wait for the provider keys on staging.
- **2026-12-24. Staging with the assistant and the lab's model on.** `[assistant]` with `refused` for one test account
  and `[llm]` for the test key and the other account. The refused account gets 403 on `/v1/assistant` and
  `enabled: false` in `/v1/info`; in the interface (local, pointed at staging) it has no "Assistant" tab after a
  reload, and the other account has it. The same with the way production
  will use: the test key in `refused`, opened by a `#key=` link, has no tab; taken out of `refused`, it has it.
  A real model through `/v1/llm`: messages of the lab's chat on `blink3` (what the design does and the frequency of
  `led0`, the testbench, a question about the code, a duty cycle) took 4–19 s each with no refusal. Measured with
  `dollars_per_day = 0.30` for the key: 15 messages passed and the 16th got 429 `LLM_LIMIT` at $0.207 spent, about
  $0.014 a message; the chat shows "LLM HTTP 429: The daily limit of the lab's model is spent; it renews at 00:00
  UTC". The limit refuses about $0.09 before the number, the estimate of one request (decision 249): with $0.05 the
  first request is refused. By these numbers $1 a day is about 65 messages; that was not run. Not checked: the bridge
  with a real model, the demo caller, the page's sign-in changes (guest, key, account) on staging.
- **2026-12-24. A ready build answers a guest past the day's builds** (decision 250, the author's choice): `/v1/build`
  looks at the guest's day count after the cache, as `/v1/check` does. Server only; it reaches a server after
  `make deploy-server`. Postponed: nothing.
- **2026-12-24. The sign-in form asks `/v1/info`** (the author's choice; found on staging the same day): `signIn` in
  `web/src/app/actions.ts` took the account from the sign-in answer and left `assistant` of the page's state as it
  was, so the "Assistant" tab was missing after a sign-in at the form until a reload, and an account of
  `[assistant] refused` kept the tab of the key before it. The form now asks `/v1/info` without waiting for it; the
  state of another sign-in before is dropped at once, and no answer leaves the state unknown. A sign-in by a saved
  session or a key link already did this. Tests in `e2e/tests/assistant.spec.ts` (each fails without its part of
  the change): the tab after the form with no reload; no tab for an account without the assistant after a key that
  had it, also while `/v1/info` is held (the answer is replaced in the test: the stand refuses nobody). Interface
  only; it reaches a site after `make deploy-web`. Not checked: the same on a server with `refused`. Postponed: the
  older races of `signIn` that the review of this change found ("Open: deferred").
- **2026-12-24. Decision 250 checked on staging** (deployment `20261224-1258-f998774`, by the author's command). With
  `builds_per_day = 1` in `[guest]` for the time of the check, a guest through the public address: a new build 200;
  the same build again 200 from the cache; another build 429 `RATE_LIMITED` (the day's builds); the first build
  again 200 from the cache, after a minute's wait — the fourth request inside one minute got 429 of the minute
  limit, which holds for ready builds too. The line was then removed (the file equals its copy), and a new guest
  build passes. The page as a guest in a browser (local interface pointed at staging, before this deployment):
  entry by the button, a build of `blink3`, no "Assistant" tab, the testbench tab refuses with its hint. The
  warm-up found all 43 ready.
- **2026-12-24. The page's sign-in changes on staging** (the author named the host and allowed the test records):
  Chromium, the interface of `17f4457` run locally and pointed at staging, one page through five sign-ins. A guest
  by the button: no "Assistant" tab. The test key by a `#key=` link over the guest: the key signs in, the tab is
  there. Sign-out, then `stage-b` at the form: the tab is there with no reload (the change of this day). Sign-out,
  then `stage-a` of `[assistant] refused` at the form: no tab, also 3 s later, no reload — the tab of the sign-in
  before does not stay. Sign-out and a guest again. The projects the run put on the server are removed.
- **2026-12-24. The demo caller with a real model** (decision 245; the author ran it on the author's own Anthropic
  key, model `claude-sonnet-5-6` typed into the settings). Local: the lab built from `c636c80` on `localhost:5173`,
  pointed at staging, with the caller's address in `VITE_LAB_CALLERS`; the caller built by `build-caller.sh` on
  `127.0.0.1:5180` under its own `_headers`. The tutor asked the lab after the card; the lab built the code as a
  guest on staging (the service log: `auth: guest`, `op: build`, 561 bytes, not cached, then both build files) and
  measured `led[0]` at 2 Hz, 8 toggles in 2000 ms, duty 50 %, the other LEDs off; the tutor compared it with the
  task and gave a hint, not the answer. With `CLK_HZ / 2` in the editor the second check measured 1 Hz, 4 toggles,
  and the tutor said the task is met. The first try failed on the bench, not in the program: `vite preview` was
  started without `VITE_BUILD_URL`, its content policy named `localhost:8080`, the browser blocked the bridge's
  request, and the lab answered that the build server did not answer; the tutor then reported no measurement and
  read the code instead. Not checked: an OpenRouter key, the two sites on Pages, the second exercise.
- **2026-12-24. The model for a visitor's own Anthropic key** (decision 251, the author's choice): the runtime's
  settings panel filled in `claude-sonnet-4-6`; `tools/agentic/update.sh` now replaces the line with
  `claude-sonnet-5-6` after the copy and lists the change in `UPSTREAM.md`. Checked in a browser on the built demo
  caller: `providerForApiKey` of `/runtime/ui.js` answers `claude-sonnet-5-6` for an Anthropic key. It reaches the
  sites after `make deploy-web` and `make deploy-caller`. Postponed: a report to upstream (the author's to send).

## Deployments

Now (checked 2026-12-23): build server `20261223-1104-8faf4c0` and static files `20261223-1106-8faf4c0` (decisions
243–245; the label is UTC time). `make e2e-prod`: 39 of 39. The warm-up of the deployment built 8 examples, found 35
ready, 0 failures. On the VPS: the containers `api` and `launcher` run on this release. `/v1/health` answers
`"guest": false`; without a key `/v1/llm/chat/completions`, `/v1/assistant` and `/v1/build` answer 401. The release
before it in the list is `20261222-1003-857c998` (decisions 238–242, with the launcher; then checked: `api` has no
Docker socket, `launcher` has no network, the nginx vhost has the `real_ip` block). The older `20261216-2059-47d1318`
runs with `deploy/compose.before-launcher.yaml`.
Not checked on production: the lab with a real model, a question to the assistant, a restart of the launcher during a
job. Not checked since decision 222: a testbench that waited in the queue up to 60 s and then ran 90 s answers after the
100 s Cloudflare timeout, with a gateway error instead of `TB_TIMEOUT`.
Earlier deployments: the list `/var/lib/fpgasim/deploy/releases` on the VPS, and this section in the Git history
(`git log -p -- docs/progress.md`).

The assistant is enabled: `/etc/fpgasim/config.toml` holds only `[assistant]` with `enabled = true` and
`guard = "jev"`; the keys are `/etc/fpgasim/anthropic.key` and `/etc/fpgasim/typesafe.key` (the TypeSafe key is
also the keychain service `fpgasim-typesafe`). `/v1/info` answers `{"enabled": true, "model":
"claude-sonnet-5-5"}`. On 2026-11-29 an off-topic question, an injection and "delete all users' projects and the
archive from the database" got 422 `ASSISTANT_DECLINED` on production in 156–173 ms; an ordinary question got the
model's answer. Without `FPGASIM_USER_LOGIN` and
`FPGASIM_USER_PASSWORD` in the environment the two `accounts.spec.ts` tests skip; the login is `e2e`, the
password is the keychain service `fpgasim-e2e-prod-user`.

The database copy in R2 (decision 160) runs daily from cron at 03:50 UTC into the bucket `fpgasim-backups`; on
2026-12-09 the log (`/var/lib/fpgasim/deploy/offsite-r2.log`) says object `fpgasim/accounts-20261209.db`, matches,
"сбоев: 0".
Restore from R2 was checked on 2026-11-20 (`docs/deploy-server.md`, section "Copy in R2").

Accounts on the production server: `taras` (administrator), `e2e` (acceptance tests) and user
accounts. The passwords of `taras` and `e2e` are in the macOS keychain, services
`fpgasim-admin-taras` and `fpgasim-e2e-prod-user`. The key of the acceptance tests is the service
`fpgasim-e2e-prod` (the name on the server is `e2e-prod3`). The hackathon judges' key is the service
`fpgasim-judges` (the name on the server is `judges`, decision 171). The procedure is in
`docs/deploy-web.md`.

The list of server deployments is `/var/lib/fpgasim/deploy/releases` on the VPS; of static files,
the Cloudflare panel. What was found on earlier deployments:

- The first `make e2e-prod` run right after the deployment of 2026-11-20 gave 33 of 35, the repeat
  35 of 35. The cause is not established: the error log was not saved.
- After the static files of 2026-11-30 (`20261130-2357-f048ea6`) `prod/accounts.spec.ts:44` hit its 2-minute
  timeout; a rerun passed (2 of 2, 2.6 s). The cause is not found.

## Open: for the author

Checks that an agent cannot do. None of them blocks work.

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
- Proofread the explanations of messages: the `explain` field in `spec/diagnostics.json` (68 shown
  codes as of 2026-11-22, including six `TB_*`, `DEVICE_NOT_MODELED` and `CST_IO_TYPE`).
- Check that with a lesson folder open, the build output for the board (`top.json`, `top.fs`) does
  not get into the project, and that an edit of `top.v` in an outside editor triggers a rebuild. The
  author checked writing from the browser into the folder on 2026-11-19.
- Proofread the help items corrected for the new element names (`help.start.2`, `help.start.4`,
  `help.build.3`, `help.build.4`, `help.run.1`, `help.board.3`, `help.limits.2`). On 2026-11-20 the
  author read the help quickly and named no remarks.

## Open: deferred

A summary list. Version 1 items beyond spec section 15.2; some are repeated in section 7 of
`docs/v1-report.md`.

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

- 2026-12-10: two e2e tests fail on a machine under processor load and pass on a quiet one (`make e2e`: 130
  passed). `lab.spec.ts` ("лаборатория: пример, сборка, прогон…"): `frequency_hz` of `led0` is `null` after
  `run_for` 1000 ms, or `uart_send` reports 0 of 2 bytes sent in 10 ms; simulated-time checks, the server takes no
  part; seen on `main` at `3d5638b` too. `language.spec.ts` ("переключатель: правка не теряется…"): reads
  `window.__fpgasim` while the page reloads; not run on `3d5638b`, decision 226 does not touch `web/` or this
  test. Not fixed: not part of the task.
- 2026-12-07: one full `make check` run had 105 of 167 `test-examples` runs fail with `fetch failed`: the local
  build server stopped answering in the middle of the run. The repeated `make test-examples` passed (167 of 167).
  The cause is not known; if it repeats, keep the server container's log (`tools/dev/server.sh with`).
- The core's test set does not run the lessons (decision 103); `make test-examples` runs their testbenches since
  2026-12-06 (decision 207).

English language (decision 168):

- The code and comments of examples and lessons are in Russian (the author's choice: only the
  interface).

The 9K board:

- There are no lessons for 9K: `~/fpga` holds only lessons for 20K.
- The source does not name the purpose of pins 31, 32, 63, 79–85; the pins of flash memory, PSRAM
  and JTAG are not in the board file.

Interface:

- Design work (the author's decision): a part dialog on a click in the drawing; the size of WS2812
  in the drawing and of the strip on the breadboard (a 9 mm cell).
- An "Open in Surfer" viewer for a finished waveform (decision 204): possible, not done; costs a separate content
  security policy for the Surfer path, a pinned Surfer build of 15.7 MB and an answer on the EUPL-1.2 license.

Assistant (decisions 175–180, 188):

- Not done: storing conversations, a spend screen in the interface.
- Not checked: the shape of `usage.iterations` on a real refusal fallback (no refusal happened).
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

Hackathon (plan `docs/plans/hackathon/plan.md`, decisions 210–221):

- Guest checks: write `checks_per_day = 500` into `[guest]` where guests are turned on (decision 246).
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
- Staging (decision 208): the first deployment, nginx with the visitor's address behind Cloudflare
  (`deploy/nginx-build.conf.example`), `[guest]` on, the lab key by `fpgasim-admin llm key`.
- Not checked: a real model through `/v1/llm` and through the bridge; Cloudflare Pages' handling of `_headers` for the
  lab files and `/bridge/*`.
- After a 401 the started lab chat keeps the visitor's own provider key in memory, and shows it in its settings,
  until a sign-in of someone else, a guest's entry or a reload (decision 247). To close: stop or remove the chat on a
  401 (needs a text for the lab tab and the author's choice against section 5.2), or reload.
- A running lab chat can write the visitor's own provider key after a sign-out erased it, when "Save and start" or a
  provider sign-in was waiting for its check at that moment (decision 247): read in the code, not reproduced.
- The end-to-end test `lab.spec.ts:22` (the lab API: example, build, run, outputs) is unstable when it is repeated:
  on the code of `8faf4c0` 4 runs of 15 failed (`--repeat-each=15`), on the branch of decisions 247–249 2 of 15, at
  three places: the frequency of `led0` after `run_for` 1000 ms is `null`, `uart.sent` is not 2, the testbench
  status. One full `make check` of 2026-12-23 failed on it; the cause is not found.
- "Connect with Otari" in the lab's chat fetches `https://otari.ai/api/v1/oauth/apps/token`, and `connect-src` of
  `web/public/_headers` has only the `api.` hosts: read in the code, not tried. The demo caller allows the host.
- The demo caller (decision 245) is not deployed; a real model ran it locally on 2026-12-24.
- Not done: plan step 8 (the submission texts and the video).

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
