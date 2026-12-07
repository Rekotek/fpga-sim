# Progress log

The first section says where we are now. Format of a new entry: the date, what was done, what was
postponed and why, which decisions were made (details are in `docs/decisions.md`).

## Where we are now (2026-12-06)

**Version 1 is complete.** All stages of spec section 12 (0–11) are done and merged into `main`; the
summary is `docs/v1-report.md`. New work follows the author's task, and its entry is appended to section
"After acceptance". What runs on the production URLs: section "Deployments".

Latest work (2026-12-06, deployed): testbenches without `.sv` files run in `iverilog -g2005` (decision 207); the
example runners and `e2e/prod` cover visibility mode `selected` (decision 206).

Hosting: the build server runs on a dedicated host since 2026-11-30 (moved twice; the current host since
2026-12-01; the earlier hosts were cleaned on 2026-12-06, so there is no rollback host). A second host is prepared
as a staging build server for the hackathon work (DNS name, certificate, nginx, site settings
`~/.config/fpgasim/site-stage.env`); nothing is deployed there yet, by the author's decision of 2026-12-06 (decision 208). Host
names and addresses are in the author's host map, not here (decision 173). The move plan is in the Git history:
`git show f048ea6:docs/plans/2026-11-30-own-host.md`.

## Next tasks

The author's task of 2026-11-28: the interface items of "Open: deferred → Interface", in order ("design,
fix 14–15 and further"). Done: moving parts and wiring from pin terminals (decision 187), `devices` on the drawing
(decision 195), byte codes in the terminal line (decision 197), the waveform view between sessions (decision 198), the live
waveform above 100,000 changes (decision 199), the testbench waveform's X and Z and its signals beyond 100
(decision 200), the third visibility mode (decision 203), the Surfer evaluation (decision 204, 2026-12-06): the
interface list is done. The design work
(a part dialog on a click, WS2812 size) is the designer's,
the author did not name it. On 2026-12-03 the author chose the items of "Open: deferred → Server and core" next:
`$finish` without a clock (decision 201) and the folder polling limits (decision 202) are done and deployed; on 2026-12-04
the author chose the `db restore` check: it passed on the VPS on a copy and then on the production database with a stop
of the service (entries of 2026-12-04).
Other open items are in the "Open" sections below. The postponed work of
version 2 is spec section 15.2: do not start it without the author's command. The hackathon Open Agentic
Web Challenge started on 2026-12-07 by the author's command: the author's plan
`docs/plans/hackathon/plan.md` (not in Git), decisions 210–215;
steps 1 (vendor the skill) and 2 (`/v1/llm`, decision 216) are done;
step 3 (`window.fpgasimLab`, decision 217) is done; step 4 (the network and the site actions, decision 218) is done; step 5 (the lab tab, decision 219) is done;
the next step is plan step 6 (staging: guest principal, headless lab, shared reads).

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
the older detailed stage entries: `git show c1740f0:docs/progress.md` (version 1) and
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
  02, 03, 06, 07 (decision 169); the English README and the video script `docs/video-script.md`
  (decision 170); the hackathon judges' key `judges` and `docs/submission.md` (decision 171; disable the
  key after the evaluation); documents in English (decision 172); host names in the site settings
  (decision 173); open source under MIT (decision 174).
- **2026-11-22–23. Assistant** (decisions 175–177, `7df404f`): the "Assistant" tab asks Claude Sonnet 5.5
  about the open project; the browser runs the five tools. The real model is checked by hand
  (`e2e/manual/assistant-live.spec.ts`). Not done: storing conversations, a spend screen in the interface.
  Live check on production 2026-11-23: three questions on `lesson07_ped` answered correctly; the defects
  found went into the fixes below.
- **2026-11-23. Assistant fixes** (decisions 178–180, `5fc1666`): the tool step stays on the screen and the
  tools used are listed under each answer; Markdown code inside bold and list numbering; tab names in the
  language of the answer; the tokens of every model of a refusal fallback; 502 for any SDK failure;
  `max_changes` at most 500; a non-UTF-8 key file turns the assistant off; "New conversation" off during an
  answer; the tab raises a low bottom panel; the end-to-end test covers all five tools. The author checked
  the assistant on the production URL on 2026-11-23 after the deployment: it works. Not checked: the shape
  of `usage.iterations` on a real fallback (no refusal happened).
- **2026-11-23.** The local service test image has a tag per repository directory,
  `fpgasim-api:dev-<number>` from `tools/dev/api-image.sh` (decision 181): `make image-api` in one worktree no
  longer replaces the image under a `make check` in another. Nothing to deploy.
- **2026-11-23.** The tab icon: a white chip on the primary blue, `web/public/favicon.svg` (decision 182).
  Deployed with static files `20261125-2019-85df444`.
- **2026-11-25.** The explanation of `BOARD_UNKNOWN` in `spec/diagnostics.json` names both boards,
  `tang-nano-20k` and `tang-nano-9k`, in both languages. Deployed: static files `20261125-2019-85df444`.
- **2026-11-25.** Server and core refusals and core notices in the interface language (decision 183): the
  core and the server add the optional field `args` (`reason` and values) to a refusal, the interface takes
  its own string by the reason, core notices by the code. The Russian `text` stays for the log and
  `fpgasim-admin`; the output of Verilator and Icarus stays as it is. Core 0.2.2. Deployed: server
  `20261125-2244-028f6f8`, static files `20261125-2258-028f6f8`.
- **2026-11-28.** Clock labels and shared pin users of board files as text per language (decision 184).
  The pin choice lists of the binding and part dialogs name the clock source: "4 CLK_27M — такт 27 МГц".
  The tooltip on the board drawing was not possible: the clock pins are on no header. Deployed: server
  `20261128-2027-58b928c`, static files `20261128-2028-58b928c`.
- **2026-11-28.** The VPS keeps two deployments, not three (decision 185): `KEEP=2` in
  `deploy/remote.sh`, because the build images and their cache filled the disk. It takes effect at the next
  `make deploy-server`.
- **2026-11-28.** The binding dialog shows the note `DEVICE_NOT_MODELED` under the port row at once
  after a pin of a board device without a model is chosen (HDMI, I2S, MS5351, TF), for the `pins` field
  and a `.cst` file (decision 186). Before, it was visible only in the "Messages" tab after a build.
  Deployed: static files `20261128-2125-cdf3a92`.
- **2026-11-28.** The `explain` of `DEVICE_NOT_MODELED` in `spec/diagnostics.json` no longer says
  that the input always reads as 0: a breadboard part on a device pin that is on a header (TF pins 36–39
  of the 9K) is simulated as usual; without a part, the output goes nowhere and the input reads as 0.
  Deployed: static files `20261128-2158-6d59983`.
- **2026-11-29.** Breadboard parts move between cells with the mouse; a drop on an occupied cell swaps
  the parts. Under each part is a row of pin terminals, and a wire is dragged from a terminal for every
  part type, the UART and the button included (decision 187, the author chose the gesture). Deployed:
  static files `20261128-2312-5bca567`.
- **2026-11-29. The assistant question check** (decision 188): TypeSafe Jev checks each new question before the
  model; off-topic questions, prompt injections, orders to destroy data and requests for other users' data get a
  refusal without model tokens. Thresholds measured on 55 labelled questions (`tools/dev/jev-measure.py`), checked
  live in the browser with the real Jev and the scripted model. The key is in the keychain (`fpgasim-typesafe`);
  production needs `make deploy-server`, the key and `guard = "jev"` (`docs/deploy-server.md`, "Question check").
  Not covered: text inside earlier turns, tool results and project files (the system prompt rule only).
  Deployed on 2026-11-29 (`20261129-2056-4789b61`); switching the check on stopped the service at start for about
  two minutes: `guard.py` imported `httpx`, a test-only dependency. Fixed with `urllib` and a test of the server
  imports against the runtime dependencies (decision 188).
- **2026-11-30.** "Open folder" no longer hangs on a stored project whose folder was moved on disk: folder
  comparisons run in parallel with a 2 s limit (decision 189, test `web/src/project/folder.test.ts`). Checked in
  the author's Chrome on the production URL with the same limit patched into the page. Not done: opening such a
  stale project still hangs (section "Open: deferred → Interface"). Deployed on 2026-11-30 (`20261130-1022-712e3d2`).
- **2026-11-30.** `tools/lessons/flatten.py` makes self-contained simulator folders `~/fpga/sim/lessonNN_<practice>`
  from the course (decision 190): 124 folders, 113 build on the dev server. Its tests run in `make check`
  (`make test-tools`). Not done: lesson 20 lacks `picorv32.v`; `.hex` files made by `make` are not generated.
- **2026-11-30.** A project whose folder was moved on disk no longer hangs on opening: the banner says the folder
  is lost and offers another folder or removing the project from the list (decision 191). Deployed on 2026-11-30.
- **2026-11-30.** The server reads `.v` files as Verilog-2005 and `.sv` files as SystemVerilog, in the build and in
  the testbench (decision 192): `inside`, `cross`, `before`, `after` are names. `~/fpga/sim` builds 118 of 124 (was
  113). SystemVerilog in a `.v` file (`logic`, `$fatal`) now needs a `.sv` file. Deployed on 2026-11-30.
- **2026-11-30.** `flatten.py` downloads `picorv32.v` by the URL and SHA-256 that the lesson 20 README pins
  (decision 193): all 124 folders of `~/fpga/sim` build on the production server. Lesson 20 still lacks `prog.hex`
  (made by `make` with `riscv64-elf-gcc`).
- **2026-11-30.** The lesson 20 CPU program comes ready-made from the course (decision 194): the course target
  `make simfiles` makes `prog.hex` and `prog_sim.hex`, and `flatten.py` copies them without a change (two tests
  pin it). Not done: the files appear after the course session adds the target and the author installs
  `riscv64-elf-gcc`; compiling C on the server is a separate task.
- **2026-11-30.** Board devices on the drawing (decision 195): the board file format got an optional rectangle for
  `devices`; HDMI, the I2S amplifier and the flash are drawn on the 20K, HDMI and the flash on the 9K; the list under the drawing
  still names all devices. The buttons, LEDs, chip, UART and WS2812 moved after the Sipeed wiki photo (USB end: buttons; the far
  end: HDMI). Not checked against a real board. Deployed on 2026-11-30 (`20261130-1731-69a5950`).
- **2026-12-01.** The "From example" button is now "Lessons and examples", the examples stand before the lessons (decision 196); the label, the order, the spec text
  and the help changed. Deployed on 2026-12-01 (static files `20261130-2303-5c8774b`).
- **2026-12-01.** The button is renamed "Examples and lessons", in the order of the menu groups (decision 196). Deployed
  on 2026-12-01 (static files `20261130-2357-f048ea6`).
- **2026-12-03.** The terminal input line takes byte codes (decision 197): the "Hex" box switches the output and the
  line; the codes go without a line ending; an invalid fragment disables "Send" and is named under the line. Keeping the
  log between runs is dropped from the queue (the author: the log starts anew with each run, the history is saved by
  "Save log"). Deployed on 2026-12-03 (`20261203-1030-cd3e177`).
- **2026-12-03.** The radix of each waveform row and the collapsed signal tree groups are remembered per project
  in the browser (decision 198, the author chose the browser over `fpgasim.json`). Deployed on 2026-12-03.
- **2026-12-03.** A running recording updates its waveform every second above 100,000 changes too: the interface
  asks only for the data after the end of the shown waveform, the ring start moves with the core's (decision 199).
  Deployed on 2026-12-03.
- **2026-12-03.** The testbench waveform shows X and Z (an X band, a Z line, x and z in the values), a `$dumpoff`
  span as X, and its "Signal" button adds any file signal beyond the first 100 (decision 200, the author chose four
  states and the button). Deployed on 2026-12-03.
- **2026-12-03.** The author's task: the items of "Open: deferred → Server and core". `$finish` in a design without
  a clock is noticed: `settle()` reports it, and the next run or step ends the model with `MODEL_FINISH`; an
  input-driven `$finish` ends it at the press (decision 201). Core 0.2.3. Checked in a browser on `make dev`: the
  `buttons` example with `initial $finish` ends at t = 0 on "Run", with `always @* if (btn1) $finish` at the S1 press.
  Deployed on 2026-12-03 (server `20261203-2136-38e5d46`).
- **2026-12-03.** Folder polling (decision 202): over 2 MB a strip warns at once that the server will not accept the
  build, the files stay in the project; a browser storage failure during a scan is shown in the strip and no longer
  disconnects the folder. Checked in a browser on `make dev` (a folder of 2.2 MB, an IndexedDB failure). Deployed on
  2026-12-03 (static files `20261203-2158-38e5d46`).
- **2026-12-04.** The third visibility mode `selected` (decision 203): in `all` mode the "Signals" tree has a mark per
  wire and register; "Fast mode with selected" writes `design.visibility: "selected"` and `design.signals` and
  rebuilds. The job marks the chosen variables readable through a `.vlt` file; speed stays within 2 % of `ports`.
  Checked in a browser on `make dev`: `lesson10_uart` in `all` mode, `top.level` and `top.led0.div` marked, the
  button wrote both paths, after the rebuild the strip says "2 selected" without missing paths.
  Deployed on 2026-12-04 (server `20261203-2249-c75a48d`, static files `20261203-2257-c75a48d`).
- **2026-12-04.** The author's task: check `fpgasim-admin db restore` on the VPS on a copy of the database. In the
  folder `/var/lib/fpgasim/restore-check` (mode 700) the daily copy of 2026-11-21 played the current database, and the
  copy of 2026-12-04 was restored into it with the command of `deploy/fpgasim-admin` (`docker compose run --rm --no-deps
  -T api fpgasim-admin`) plus `--db` and `FPGASIM_ACCOUNTS` set to the folder. Result: the row counts equal the
  source (3 users, 45 projects, 142 files), the 136 sessions are erased, the generation is new, `user_version` 1,
  `quick_check` ok, the file belongs to `root` with mode 600, no `.accounts.db.restore` is left, the previous
  database stays alongside as `accounts-before-restore-<time>.db` with the rows and the generation of the 2026-11-21
  copy; `user list` reads the restored database. A database of another schema, a file that is not SQLite and a
  missing file give code 1, and the database and the folder do not change. The production database kept its inode,
  size and time; the folder was removed after the check. Not covered: the wrapper with the default path, stopping and
  starting the service, the reaction of the service and the browsers to the new generation (item in "Open: deferred").
- **2026-12-04.** The author's task: the full `db restore` check on the production database, with a stop of the service.
  The author ran a script on the VPS: `docker compose down`; a copy of the stopped database (`Connection.backup`, so
  the check lost no changes, unlike a daily copy); `deploy/fpgasim-admin db restore <copy>` with the default path;
  `docker compose up -d --remove-orphans`. The service was down about 2 seconds. Result: the rows equal the copy
  (3 users, 46 projects, 145 files), the 138 sessions are erased, the generation is new, `quick_check` ok, `root` and
  mode 600; the previous database stays as `accounts-before-restore-20261204-214934.db`, byte for byte the database
  before the stop; the container is healthy on the same image, `/v1/health` answers 200. A browser profile of the
  `e2e` account with the synced project `blink3`, made before the stop: after the restore the page shows the login
  form, and after the login the project keeps its id, takes the new generation and is `synced` without conflicts.
  `make e2e-prod` 38 of 38. The test project went to the trash. The file `accounts-before-restore-…` is the author's
  to remove.
- **2026-12-06.** The author's task: the evaluation of embedding Surfer (decision 204). A copy of the hosted Surfer
  web build ran in an `iframe` of a local page in Chromium: our export file and the Icarus file load by URL in about
  100 ms, an 11.6 MB file of 1.02 million changes in 0.5–1.3 s (Surfer's own parse 123 ms). Surfer cannot replace the
  waveform panel: files load whole, the only live path is the CXXRTL debug protocol, which our core does not serve;
  Surfer sends no event on cursor, row or radix edits, the cursor is readable only through an unstable encoded state,
  and its interface is English only. Our panel stays the main one (assumption 12 of spec section 15.1 does not hold,
  its fallback does). The "Open in Surfer" option for a finished waveform is postponed to the author's command: under
  our content security policy it needs its own headers for the Surfer path (`frame-ancestors`, four inline scripts,
  `blob:` in `connect-src` or `LoadFromData`), a pinned build of 15.7 MB and an answer on EUPL-1.2. No code changed.
- **2026-12-06.** The author's task: fix the lesson import (decision 205). `tools/lessons/import.sh` looked for the
  old course layout `~/fpga/lessonNN_*`; it is replaced by `tools/lessons/import_lessons.py`, which reads
  `~/fpga/lessonNN/code/<practice>/` by the rules of `flatten.py`, takes lessons 02–10 and stops without writing when
  a file is missing. On the real course: 32 lessons, `examples/lessons/` unchanged. No visible behavior changed, so
  no browser check and no deployment are needed.
- **2026-12-06.** The author's task: tests of mode `selected` (decision 206). `tools/headless/run.mjs` and
  `tools/native/run_examples.py` build every example in a third mode, `selected`, with up to two wires or registers
  taken from mode `all` of the same example, and check that the core lists the ports and the picked signals only.
  The native runner repeats the server's `.vlt` pass with `select_pairs` from `server/job/job.py`. `make test-examples`:
  132 runs (was 88), 0 failed, 42 `selected` builds with two signals, 2 examples without internal signals;
  `make test-core`: 51 example runs (was 34), 0 failed. Both checks were seen failing without the list. `e2e/prod`
  has a test of mode `selected` on `lesson07_ped`; it passed on the production URL on 2026-12-06. Only tests and
  documents changed, so no deployment is needed.
- **2026-12-06.** The author's task: run the lesson testbenches (decision 207). `expect.json` has the field
  `testbenches` (spec section 11.2), and `make test-examples` runs every testbench of the examples and lessons through
  the server: 35 testbenches, 167 runs with the builds, 0 failed. The run found a server fault, also on production:
  seven lesson testbenches of lessons 8–10 printed "ТЕСТ НЕ ПРОЙДЕН" because the server ran `iverilog -g2012`, where
  an initial value in a declaration does not wake `always @(*)` at time 0. The author chose to fix it: without `.sv`
  files the job runs `iverilog -g2005`, as the course does. On the 241 course testbenches: 175 unchanged, 19 now
  pass, 47 changed output (by sample: the processor lessons 28–35 now execute their programs), none worse. In the
  browser on the local stand with the fix, the "Testbench" tab of `lesson08_breathe` prints "ТЕСТ ПРОЙДЕН". A server test covers the fix. The fix
  is in `server/job/`, so it reaches production after `make deploy-server`; until then the production testbenches
  of the seven lessons still fail (the runner against production shows it on `lesson08_breathe`). Deployed on
  2026-12-06 (`20261206-2027-45d7a1f`, section "Deployments").
- **2026-12-06.** The author's task: check the build server after the host moves and clean the earlier hosts.
  On the current host: `/v1/health` ok, `make e2e-prod` 39 passed with every request in its nginx log and none on
  the previous host, the R2 copy of the day matched. The fpga-sim leftovers on both earlier hosts were removed
  (containers, images, folders, vhosts, cron lines; the root part on the first host by the author, who also revoked
  its old Origin certificate). The second earlier host becomes the staging build server (decision 208): DNS name,
  Origin certificate, nginx and site settings are ready; the first deployment there is postponed until the first
  server change of the hackathon work exists, by the author's decision. Documents: `docs/deploy-server.md` and
  section "Deployments" checked against the live host (R2 bucket name, build time, sudo notes), the finished move
  plan removed. Left for the author: 11 old database copies under `fpgasim/` in the bucket of the first host,
  which nothing prunes any more.
- **2026-12-06.** The author's task: the failing course testbenches of decision 207 (decision 209). None fails
  because of the server: 9 (lessons 17 and `lesson18_rx`) read `.hex` files that the stale `~/fpga/sim` of
  2026-11-30 lacks and pass on a fresh `flatten.py` copy; 5 (lessons 16, `lesson24_core`, `lesson25_quad`) compare
  with data the course makes with Python in `make` and pass when it is made; `lesson35_ottens` needs the core the
  course downloads. Checked by runs through the local server; `lesson35_ottens` only by reading. Only documents
  changed, no deployment. Postponed to the author: refreshing `~/fpga/sim` and making `make` data in `flatten.py`.
- **2026-12-07.** The author's task: refresh `~/fpga/sim` and keep the course's testbench reference data in its Git
  (decision 209). `flatten.py` refreshed `~/fpga/sim`; the 9 testbenches of lesson 17 and `lesson18_rx` pass on it. The
  course got 17 reference `.hex` files of lessons 16, 24–26 made by its own `make` rules (course commit `34840c9`,
  its CLAUDE.md rule changed by the author's decision); the 5 testbenches of lessons 16, `lesson24_core`,
  `lesson25_quad` pass. No change in fpga-sim code, no deployment.
- **2026-12-07.** The author's task: the hackathon Open Agentic Web Challenge. The author answered the plan's open
  questions (decisions 210–214): the lab next to the assistant, `/v1/llm` only for the `judges` key and the author
  on a $50 workspace, the generated network files committed, `check_design` for the demo caller first, the demo
  caller on Pages, `apply_edit` on any project of the user. The plan, the submission texts and the gallery stay
  out of Git in `docs/plans/hackathon/` (ignored), by the author's decision: the repository is public. The demo
  caller's host name is chosen; it goes into the site settings (decision 173). No code change, no deployment.
- **2026-12-07.** Hackathon plan step 1: the agentify-website skill vendored at `90d561d` in `third_party/agentic-web/`
  by `tools/agentic/update.sh`; a seed network `fpga_lab` (one agent, no actions) in `agentic/site/` with its
  generated files; `make agentic` and `make check-agentic` (in `make check`) (decision 215). Checked: the build
  passes with no warning, `--check` fails with exit 1 after one changed word of the `.hocon`, `make lint-scripts`
  passes; the full `make check` passed (core 61 test cases, server 262, tools 24, web 305, end-to-end 125). Not
  run: a browser check (nothing visible changes; nothing is served before step 5). Postponed to step 4: the skill's Node tests, which need the actions.
- **2026-12-07.** Hackathon plan step 2: `POST /v1/llm/chat/completions` and `GET /v1/llm/models` (decision 216): the
  runtime's OpenAI requests translated into the native Messages API with the lab's own key, prompt cache, effort
  `medium` and thinking off; only the principals of `[llm] principals`; own counts in `<data folder>/llm/usage.db`
  with daily dollar limits; `fpgasim-admin llm key|usage`; spec sections 8.3, 8.5, 8.7; `docs/deploy-server.md`.
  Checked: `make test-server` 279 passed (17 new test cases in `test_llm.py`: translation, stream, settings, dollars,
  the operations with the scripted model); the relay's model class on the live lab key for Sonnet 5.5 and Haiku 5.5,
  two turns each through a tool call, the second turn reading 4,584 of 4,653 prompt tokens from the cache. Not
  deployed: staging first (plan step 6). Not checked in a browser: nothing in the page uses it before step 5.
- **2026-12-07.** Hackathon plan step 3: `window.fpgasimLab` (decision 217), the agent lab's operations in
  `web/src/lab/` over the functions of the buttons and the assistant's tools; `writeFileText` in `actions.ts`;
  `__fpgasim.lab()`; spec section 9.7. Checked: `web/src/lab/ops.test.ts` (10 tests) and `e2e/tests/lab.spec.ts` on the
  built interface in Chromium (the operations drive the real page: blink3 built, LED frequencies 1 and 4 Hz after
  `run_for` 1000 ms, an edit that breaks the build). No visible element: the lab tab is step 5.
- **2026-12-07.** Hackathon plan step 4 (decision 218): the lab network `agentic/site/fpga_lab.hocon` with four
  agents, the 17 actions in `agentic/site/site-actions.js` over `window.fpgasimLab`, `agentic/site/site.js` with
  the `apply_edit` dialog, the manifest's actions, the bridge the build writes (shares no actions);
  `agentic/tests/lab.test.mjs` (4 tests) in `make check-agentic`. Not in a browser yet: nothing loads these files
  before the lab tab (step 5).
- **2026-12-07.** Hackathon plan step 5 (decision 219): the "Agent lab" tab (`web/src/lab/chat.ts`,
  `LabPanel.tsx`), the lab's files at the site root (`web/vite.config.ts`), `_headers` for them, `byok_router`
  OpenRouter, the scripted lab model on the local bench, `__fpgasim.labChat()`, spec sections 9.3, 9.7, 10.1.
  Checked: `e2e/tests/lab-chat.spec.ts` (the runtime in Chromium against `/v1/llm`: actions, a delegation, the edit
  dialog's confirm, decline and refusal, a model failure, an account that is not allowed) and `lab.spec.ts` with
  `record`, `uart_send`, `run_testbench` on the real page; screenshots of the tab and the dialog in the light and
  dark themes (the runtime's white agent cards were unreadable in the dark theme, and the edit dialog sat in a
  corner; fixed). The first full run failed two e2e tests: the lab chat test left a project in the permanent bench
  account `user`, which `sync.spec.ts` expects empty (the test now makes its own account), and `stage11.spec.ts`
  expected nothing after the build server in `connect-src` (it now checks the exact provider list). Not checked: a real model
  (staging, step 6) and Cloudflare Pages' handling of `_headers` (first deployment).
- **2026-12-07.** Hackathon plan step 6, first part (decision 220): builds without an account (`[guest]`, off by
  default) on `/v1/check`, `/v1/build` and the build files; a guest class in the job queue; `/v1/health` gives
  `guest`; the nginx example shows how to take the visitor's address behind Cloudflare. Checked: `server/tests/
  test_guest.py` and the queue test of `test_units.py`. Postponed: the interface's guest entry (the page still shows
  the sign-in screen without a credential), pre-building the examples and lessons after a deployment, and a daily
  summary of guest builds in the deploy log; turning guests on (staging first, after the nginx change).
- **2026-12-07.** Hackathon plan step 6, second part (decision 221): the lab's bridge shares `list_examples`,
  `read_example` and `check_design` (`agentic/site/bridge/bridge-actions.js`, `web/src/lab/headless.ts` built at
  `bridge/headless.js`, site setting `FPGASIM_LAB_CALLERS`); the local bench turns guests on. Checked:
  `e2e/tests/bridge.spec.ts` (another site calls the bridge; guest builds without `Authorization`), the node and
  vitest tests. Fixed: `deploy/deploy-web.sh` rejected the build since decision 219. Postponed: the interface's guest
  entry (a question to the author), staging, and Cloudflare Pages' handling of the bridge's headers.
- **2026-12-07. The 20 s limit.** The author's task: whether the course testbenches that hit the 20 s limit end later
  or wait for input. Probe: `resolve_testbench` of the server and the job script `testbench` in the build image with
  the job's container flags (1 CPU, 512 MB, no network), the limit set to 600 s, on all 241 testbenches of
  `~/fpga/sim` (fresh copy, course commit `34840c9`), then the 52 above 8 s once more one at a time. Results (Mac):
  every testbench ends by `$finish`; none waits for input (`vvp` reads `/dev/null`). 27 take more than 20 s, 21 more
  than 30 s, 14 more than 60 s, 2 more than 120 s; the longest are `lesson26_smooth` 134 s, `lesson26_deep` 128 s,
  `lesson26_hd` 118 s, `lesson26_half` 100 s and the `lesson14` games 74–97 s. The waveform file is not the cost:
  four testbenches without `$dumpvars` (`lesson14_angle`, `lesson13_bars`, `lesson19_show`, `lesson18_hdmi`) took the
  same time. The production host is about 1.9 times slower: `lesson22_shake` took 9.9 s on the Mac and 19.2 s there;
  `lesson23_rate`, `lesson16_judge`, `lesson35_count/tb_alu.v` and `lesson15_uart` (10.8–18.3 s on the Mac) hit the
  limit there; the factor 1.9 rests on one passing run. The earlier counts (27 in decision 207, 36 in decision 209)
  were taken on a local server with several jobs at once; on the Mac one at a time 27 pass 20 s. Behind the limit 8 testbenches print "ТЕСТ НЕ ПРОЙДЕН": 6 lack course reference files that the course
  does not keep (section "Open: deferred → Server and core"), `lesson26_deep` lacks `step1–4.hex` that `flatten.py`
  does not copy (with them added to a copy it prints "ТЕСТ ПРОЙДЕН"), `lesson24_dive` lacks `dive_all.hex` (both
  known). Six of the eight need more than 100 s on production even with the files. The author chose a 90 s limit
  (decision 222): the default `tb_seconds`, spec sections 8.3 and 8.5, the server test of the stop with its own 5 s
  limit, the e2e test of the endless testbench at 90 s. It reaches production after `make deploy-server`.
- **2026-12-07. The references of lessons 25–26.** The author's choice (decision 223): the 15 missing reference
  frames of `lesson25_dance`, `lesson25_remote`, `lesson26_color`, `lesson26_half`, `lesson26_hd` and
  `lesson26_smooth` go to the course Git (course branch `data/testbench-refs-25-26`, commit `7866428`, to be merged by the author), and
  `flatten.py` copies the memory files among the prerequisites of `sim`, so `lesson26_deep` gets its `step1–4.hex`.
  Checked: the two new `tools/lessons` tests fail before the change and pass after; `make lint-py test-tools`;
  `flatten.py` on the course before and after: only the 19 reference files in 7 folders differ. On production
  (server `20261207-1845-cea2431`, the new copies sent to `/v1/testbench`): `lesson25_dance` 47 s and
  `lesson25_remote` 74 s print "ТЕСТ ПРОЙДЕН"; the five practices of lesson 26 stop with `TB_TIMEOUT` at 91 s, as
  expected (they need 140–255 s). Without a limit, in the build image on the Mac (`iverilog -g2005`, `vvp`), `lesson26_color` 77 s,
  `lesson26_half` 98 s, `lesson26_hd` 116 s and `lesson26_smooth` 132 s print "ТЕСТ ПРОЙДЕН" with the new files. Not changed: `lesson24_dive`. `~/fpga/sim` is to be refreshed by the author
  with `flatten.py` after both merges (it empties and refills each output folder). No deployment: `tools/` is not
  in the image or the static files.

## Deployments

Now (2026-12-07): build server `20261207-1845-cea2431` (the testbench time limit is 90 s, decision 222; the label is
UTC time) and static files `20261203-2257-c75a48d` (the interface was not part of this deployment). The deployment
also carried the server changes of the hackathon work merged before it: guests are off, `/v1/info` answers
`"guest": false`. After the deployment `/v1/info` answers `tb_seconds: 90`; `make e2e-prod`: 39 of 39; on production
the testbenches of `lesson15_uart` (25 s) and `lesson18_hdmi` (59 s) print «ТЕСТ ПРОЙДЕН». `/etc/fpgasim/config.toml`
has no `[limits]` section, so the default applies. Not checked: a testbench that waited in the queue up to 60 s and
then ran 90 s answers after the 100 s Cloudflare timeout, with a gateway error instead of `TB_TIMEOUT` (decision 222).
The previous server deployment, the rollback target, is now `20261206-2027-45d7a1f` (testbenches without `.sv` files
run in `iverilog -g2005`, decision 207).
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
2026-12-06 the log (`/var/lib/fpgasim/deploy/offsite-r2.log`) says object `fpgasim/accounts-20261206.db`, matches,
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

Tests:

- 2026-12-07: one full `make check` run had 105 of 167 `test-examples` runs fail with `fetch failed`: the local
  build server stopped answering in the middle of the run. The repeated `make test-examples` passed (167 of 167).
  The cause is not known; if it repeats, keep the server container's log (`tools/dev/server.sh with`).

English language (decision 168):

- The code and comments of examples and lessons are in Russian (the author's choice: only the
  interface).

The 9K board:

- There are no lessons for 9K: `~/fpga` holds only lessons for 20K.
- Lesson 20 has no `prog.hex`/`prog_sim.hex` in `~/fpga/sim/lesson20_*` until the course adds `make simfiles`
  (decision 194); the CPU starts with empty memory. Compiling `.c`/`.S` on the server is a separate task that
  changes the format and the protocol.
- The source does not name the purpose of pins 31, 32, 63, 79–85; the pins of flash memory, PSRAM
  and JTAG are not in the board file.

Interface:

- Design work (the author's decision): a part dialog on a click in the drawing; the size of WS2812
  in the drawing and of the strip on the breadboard (a 9 mm cell).
- An "Open in Surfer" viewer for a finished waveform (decision 204): possible, not done; costs a separate content
  security policy for the Surfer path, a pinned Surfer build of 15.7 MB and an answer on the EUPL-1.2 license.

Server and core:

- Course testbenches longer than the 20 s testbench limit (entry of 2026-12-07, "the 20 s limit"): all of them end by
  `$finish`, none waits for input. On the production host about 50 of 241 hit the limit, the longest need about
  250 s (Mac times × 1.9, an estimate from five production runs). Estimated count over a limit on production: 26 over
  40 s, 19 over 60 s, 15 over 90 s, 8 over 150 s, none over 300 s. A longer limit is bounded by Cloudflare's response wait (100 s by its
  documentation, not tried), nginx `proxy_read_timeout 150s` and the two job slots that builds share
  (`queue_seconds = 60`). The author chose 90 s (decision 222); about 15 testbenches still hit it on production, and
  a testbench that waits in the queue and then runs 90 s may answer after Cloudflare's 100 s.
- A project with a `.sv` file runs its testbench in `-g2012`, where an initial value in a declaration does not wake
  `always @(*)` at time 0 (decision 207): Icarus 12 has no language per file.
- Course testbenches that still lack files in the simulator (decision 209): `lesson35_ottens` (the downloaded Ottens
  core) and lessons 34–35 (`test.hex`, made from the GPL Dormann test, which the course does not keep);
  `lesson24_dive` (`dive_all.hex`, 900 KB, above the 512 KB file limit of the server). The references of lessons
  25–26 are in the course Git and `flatten.py` copies them since decision 223.

Tests that do not exist:

- The core's test set does not run the lessons (decision 103); `make test-examples` runs their testbenches since
  2026-12-06 (decision 207).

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
