# Build server deployment

The build server runs on a VPS (in the author's deployment, a dedicated host since 2026-11-30: 6 vCPU,
11 GB; the host map is outside the repository, decision 173). Decisions are in `docs/decisions.md`, items 30, 31, 40, 41 and 173.

## Site settings

The repository holds no host names (decision 173). The addresses and hosts of one deployment are in
the site settings file `~/.config/fpgasim/site.env` (another path: `FPGASIM_SITE_ENV`); the format and
the keys are in `deploy/site.env.example`. The Makefile and the scripts in `deploy/` read it.
In the author's deployment: interface `https://fpga-sim.scriptorium.cc`, build server
`https://fpga-build.scriptorium.cc`, SSH host `fpga-build`. The commands below use these values;
for another deployment, replace them with your own.

## What lives where on the VPS

| Path | What it is |
|---|---|
| `/opt/fpgasim` | Copy of the repository (the `HEAD` state of the last deployment) |
| `/etc/fpgasim/keys.toml` | Keys: owner name → SHA-256 of the key. Written by `fpgasim-admin` |
| `/etc/fpgasim/config.toml` | Limits (spec section 8.5) and the sections `[assistant]`, `[guest]`, `[llm]`. The file may be absent: defaults apply |
| `/etc/fpgasim/*.key` | Keys of the model services: `anthropic.key` (assistant), `typesafe.key` (question check), `anthropic-lab.key` (lab) |
| `/var/lib/fpgasim/cache` | Build cache |
| `/var/lib/fpgasim/jobs` | Job folders; removed after the job |
| `/var/lib/fpgasim/deploy` | The `releases` deployment log, `compose.env`, `site.env` (CORS origins and backup bucket, written by `make deploy-server` from the site settings), image build logs |
| `/var/lib/fpgasim/testbench` | Waveforms of testbench runs; kept for one hour |
| `/var/lib/fpgasim/assistant`, `/var/lib/fpgasim/llm` | The counts of the model calls of the assistant and of the lab (`fpgasim-admin assistant usage`, `llm usage`). They belong to root |
| `/var/lib/fpgasim/bench` | Working folder of the stage 0 measurement (`make bench-vps`); absent unless it was run on this host |
| `/var/lib/fpgasim/accounts/accounts.db` | SQLite database: accounts, sessions, "in browser" projects (`docs/tz-accounts.md`, section 2.1). The folder is 700, the file is 600: the database holds password hashes |
| `/var/lib/fpgasim/backup` | Daily database copies `accounts-<YYYYMMDD>.db`, the last 14. The folder is 700 |

The Compose project is called `fpgasim`. It has two containers: `fpgasim-api-1` listens only on
`127.0.0.1:8090`, `fpgasim-launcher-1` starts the jobs (decision 242). Images: `fpgasim-tools:*`, `fpgasim-build:*`, `fpgasim-api:*`.

## Deployment

On the Mac, from the repository root, on the branch you want to deploy:

```
make deploy-server
```

The script `deploy/deploy.sh` sends the `HEAD` state to the VPS, builds the images there, restarts
the service and checks `/v1/health` first on the VPS, then at the external address. The first build
of the tools image (Verilator from source) took about 8 minutes on the current host (2026-11-30); this
document gave about half an hour for the first host. Later deployments take about a minute.

Roll back to the previous deployment:

```
deploy/rollback.sh
```

The rollback starts the previous image with the current `/etc/fpgasim/config.toml` (`deploy/remote.sh rollback`).
If that image does not answer `/v1/health`, the script starts the current one again and fails. A deployment
does not start with a setting of `config.toml` that it does not know. `20261223-1104-8faf4c0` and older do not know
`refused` (decision 248): remove that line from `[assistant]` first; the judges' key then gets the assistant. A deployment
older than `20261129-2126-6505b39` does not start with `guard = "jev"` (decision 188): before rolling back to
one, remove the `guard` line (section "Question check"). The build image tag stays the same when only
`server/job/job.py` changes, so a rollback keeps the new `job.py`; without the `vStandard` field it builds
as before (decision 192).

Status:

```
ssh fpga-build 'cd /opt/fpgasim && deploy/remote.sh status'
```

## The accounts database and its copies

`deploy/remote.sh` creates the folders `/var/lib/fpgasim/accounts` and `/var/lib/fpgasim/backup`
during deployment. The service itself creates the database at startup. Decisions: items 118, 123,
124 and 128.

The service itself writes the daily copies on the VPS, without cron. A task inside the service
checks once an hour: if there is no copy for the current day (UTC), it writes
`accounts-<YYYYMMDD>.db` with SQLite tools and deletes copies older than the last fourteen. The
first check runs right when the service starts. A failed copy goes to the service log as a line
with `"op": "backup"` and does not stop the service.

### Copy in R2

Once a day, the cron job of the SSH user on the VPS sends the latest copy to Cloudflare R2
(decision 160):

```
50 3 * * * /opt/fpgasim/deploy/offsite-r2.sh >> /var/lib/fpgasim/deploy/offsite-r2.log 2>&1
```

The bucket is `FPGASIM_BACKUP_BUCKET` from the site settings (`make deploy-server` puts it into
`/var/lib/fpgasim/deploy/site.env`; in the author's deployment it is `fpgasim-backups`, a bucket of its own
with a token limited to it). The token is the rclone profile `[backups]` in `~/.config/rclone/rclone.conf`, `rclone` in `~/bin`.
The prefix is `fpgasim/`; the script deletes copies older than 30 days. It compares the object size
in the bucket and exits with code 1 if the object is missing, the size does not match, or the
latest copy on the VPS is not from today (UTC). Log:

```
ssh fpga-build 'tail -5 /var/lib/fpgasim/deploy/offsite-r2.log'
ssh fpga-build '~/bin/rclone lsf --format sp backups:fpgasim-backups/fpgasim/'
```

Restore from R2: fetch the copy to the VPS, then continue as with a daily copy (below):

```
ssh fpga-build '~/bin/rclone copyto backups:fpgasim-backups/fpgasim/accounts-<YYYYMMDD>.db /var/lib/fpgasim/backup/accounts-<YYYYMMDD>.db'
```

### Copy on the Mac

The fallback path is manual, on the Mac, from the repository root:

```
make backup-accounts
```

The script `deploy/backup-accounts.sh` fetches the latest copy over SSH into `.fpgasim/backup/`
(folder 700, file 600; not stored in Git) and checks that the result is a SQLite file. On the VPS it
only reads. The service writes the copy as `root` with mode 600, so a one-off container of the same
image reads the file (decision 159); the service may be stopped meanwhile. Checked from the VPS on
2026-11-20.

### Restoring the database from a copy

You need a restore when the database is corrupted or something needed was deleted from it. Checked on
the VPS on 2026-12-04 with these steps on the production database (`docs/progress.md`, entries of that
day); the source was a copy of the database taken right after step 1, not a daily copy.

1. Stop the service:

   ```
   ssh fpga-build 'cd /opt/fpgasim && docker compose --env-file /var/lib/fpgasim/deploy/compose.env -f deploy/compose.yaml down'
   ```

2. List the copies and restore the one you need. The command goes through `deploy/fpgasim-admin`:
   for `db …` it starts a one-off container instead of entering the running one:

   ```
   ssh fpga-build 'ls -l /var/lib/fpgasim/backup'
   ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin db restore /var/lib/fpgasim/backup/accounts-<YYYYMMDD>.db'
   ```

   The utility checks that the file is a database of this schema. If it is not, the utility
   refuses, and the database stays as it was. The old database is not deleted: it stays next to the
   new one as `/var/lib/fpgasim/accounts/accounts-before-restore-<YYYYMMDD-hhmmss>.db`. The author
   removes these files.

3. Start the service and check it:

   ```
   ssh fpga-build 'cd /opt/fpgasim && deploy/remote.sh restart'
   curl https://fpga-build.scriptorium.cc/v1/health
   ```

What happens after the restore:

- The database gets a new generation (`docs/tz-accounts.md`, section 2.1).
- Sessions are deleted: all users sign in again.
- Browsers see the new generation and send their projects again (section 4.4, item 7, same
  document). The server accepts files that match the copy or are absent from it. Files that differ
  reach the user as a conflict: the user chooses a version.
- Account changes made after the copy (new accounts, passwords, disabled accounts) are lost.
  Projects that are not in the users' browsers return to the state of the copy.

Before the restore, put a copy from the Mac (`.fpgasim/backup/`) on the VPS in
`/var/lib/fpgasim/backup/`: the container sees only VPS folders.

## External address: nginx and certificate

The system nginx holds ports 80 and 443 on the VPS. The vhost source is the example
`deploy/nginx-build.conf.example`: replace `build.example.org` with the build server host. In the author's
deployment the vhost is `fpga-build.scriptorium.cc` (installed from the example on 2026-12-24), with a
Cloudflare Origin certificate in `/etc/ssl/cloudflare/fpga-build.scriptorium.cc.pem` (the key is next to it,
`.key`; issued 2026-11-30, valid until 2041-11-26) and the DNS record in Proxied mode.

Check:

```
curl https://fpga-build.scriptorium.cc/v1/health
```

Expected response: `{"status":"ok","guest":true}` (`false` where guests are off). The host's own address answers 403
(decision 252).

The vhost includes `/etc/nginx/cloudflare-real-ip.conf` (Cloudflare's address ranges). Install that file first: with
the vhost in place and the file missing, nginx does not start after a reboot, for any site of the host. Repeat this when
Cloudflare changes the ranges (with an old list visitors through a new range get 403, decision 252):

```
deploy/cloudflare-real-ip.sh > /tmp/cloudflare-real-ip.conf && scp /tmp/cloudflare-real-ip.conf fpga-build:/tmp/ && ssh -t fpga-build 'sudo install -m 644 /tmp/cloudflare-real-ip.conf /etc/nginx/cloudflare-real-ip.conf && sudo nginx -t && sudo systemctl reload nginx'
```

Deployment does not update the vhost on the VPS. If the example changed, install it from the Mac, from the repository
root on `main` (root on the host is required). Do not take it from `/opt/fpgasim`: that copy is as old as the last
server deployment (on 2026-12-24 it lacked the rule of decision 252). The command keeps the file before it as `….bak`
and puts it back when the check fails:

```
sed s/build.example.org/fpga-build.scriptorium.cc/g deploy/nginx-build.conf.example | ssh -T fpga-build 'F=/etc/nginx/sites-available/fpga-build.scriptorium.cc; sudo cp -p $F $F.bak && sudo tee $F > /dev/null && if sudo nginx -t; then sudo systemctl reload nginx && echo installed; else sudo cp -p $F.bak $F; echo failed: the old file is back; fi'
```

`nginx -t` is required before reloading the configuration: on an error the `reload` does not run,
and nginx keeps working with the old configuration.

In Proxied mode, Cloudflare waits for a response for at most 100 s. A build request that waited in
the queue for the full 60 s may not fit; the client gets 524 and repeats the build. If this becomes
a problem, reduce `queue_seconds` in `/etc/fpgasim/config.toml` to 30.

The Origin certificate has an expiry date; check the date in the Cloudflare panel. It is not visible
from outside: the client receives the Cloudflare edge certificate.

## Keys

A key is what the interface and scripts send to the server in the header
`Authorization: Bearer <key>`. Without a key or a session only `/v1/health`, the sign-in and, where guests are on, the
builds of guests respond. The key is printed once;
the server stores only its SHA-256. You cannot recover a key, only issue a new one with a different
name. `key list` shows which keys are issued and enabled.

```
ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin key add taras'
```

Disable a key and view the list:

```
ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin key disable taras'
ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin key list'
```

These commands do not need root: the utility runs inside the service container. Scripts need keys:
acceptance tests and measurements. People sign in with a login and password: the administrator
creates accounts on the "Users" page (`docs/deploy-web.md`, section "Users").

The key `judges` gives hackathon judges access without an account (decision 171). It was issued on
2026-11-22 and is stored in the macOS keychain, service `fpgasim-judges`. Link for the submission
form: `https://fpga-sim.scriptorium.cc/?lang=en#key=<key>`. After the judging ends (Cognizant:
2027-01-18, 17:00 PT), disable the key: `key disable judges`. Until then guests and `/v1/llm` stay on: the judges and
the demo site need them.

## Assistant

The assistant (decision 175) works when the key file exists and `[assistant] enabled = true` is set.
Enabled on production since 2026-11-23. The key is in the macOS keychain, service `fpgasim-anthropic`.
It goes through standard input, so it appears neither on the screen nor in the shell history:

```
security find-generic-password -s fpgasim-anthropic -w | ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin assistant key'
```

`/etc/fpgasim` belongs to root. `config.toml` is written from inside the service container, so the commands do not
depend on `sudo` on the host. Look at the file first (`ssh fpga-build 'cat /etc/fpgasim/config.toml'`; it holds no keys).
**On a new host only**, creating the file with the assistant on; on an existing one this command erases `[guest]` and
`[llm]`:

```
ssh fpga-build 'cd /opt/fpgasim && docker compose --env-file /var/lib/fpgasim/deploy/compose.env -f deploy/compose.yaml exec -T api sh -c "printf \"[assistant]\nenabled = true\n\" > /etc/fpgasim/config.toml"'
ssh fpga-build 'cd /opt/fpgasim && deploy/remote.sh restart'
```

The model and the effort are the keys `model` and `effort` of the same section (defaults
`claude-sonnet-5-5` and `medium`); the file is read at start, so restart as above. `/v1/info` shows
`assistant.enabled`.

`refused` of the same section lists the keys and accounts that do not get the assistant (decision 248), by
`Principal.limit_id`: `refused = ["key:judges"]`. A key given to many people would otherwise open a second paid
channel that the lab's dollar limits do not cover. A listed principal gets 403 on `/v1/assistant`, and `/v1/info`
tells it `enabled: false`, so the tab does not show. Insert the line after `[assistant]` as `guard` below: appended to
the end of the file it lands in the last section, and the server does not start. The server does not start with a value that is not a list of
`key:<name>` and `session:<login>`.

The spend for the last seven days:

```
ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin assistant usage'
```

### Question check (Jev)

The question check (decision 188) asks TypeSafe Jev about each new question before the model. Switched on on
production since 2026-11-29. The key is in the macOS keychain, service `fpgasim-typesafe`; `deploy/typesafe-key.sh`
puts it there with hidden input and checks it with one Jev call. Switching it on (the key, the setting, the
restart):

```
security find-generic-password -s fpgasim-typesafe -w | ssh fpga-build '/opt/fpgasim/deploy/fpgasim-admin assistant guard-key'
ssh fpga-build 'cd /opt/fpgasim && docker compose --env-file /var/lib/fpgasim/deploy/compose.env -f deploy/compose.yaml exec -T api sh -c "sed -i \"/^\[assistant\]/a guard = \\\"jev\\\"\" /etc/fpgasim/config.toml"'
ssh fpga-build 'cd /opt/fpgasim && deploy/remote.sh restart'
```

After the restart check `${FPGASIM_BUILD_URL}/v1/health` and the container status. If the service does not start,
the running container cannot be entered; remove the line from a one-off container and restart (this is also the
step before a rollback to a deployment without the check; used on 2026-11-29):

```
ssh fpga-build 'cd /opt/fpgasim && C="docker compose --env-file /var/lib/fpgasim/deploy/compose.env -f deploy/compose.yaml"; $C run --rm --no-deps -T api sh -c "sed -i \"/^guard = /d\" /etc/fpgasim/config.toml" && deploy/remote.sh restart'
```

The `sed` inserts `guard = "jev"` right after the line `[assistant]`. Look at the file before the restart: a second
`guard` line keeps the server from starting. With `guard = "jev"` and no key the
assistant is off (`/v1/info` says `enabled: false`), not unguarded. `guard_on_failure` (`block` by default) decides what a
question gets when Jev does not answer. The log line of each checked question has `guard` and `guardScores`.

### Agent lab model (`/v1/llm`)

The agent lab's model relay (decisions 211, 216) has its own key, from a separate Claude Console workspace with a
monthly spend limit, in the macOS keychain, service `fpgasim-anthropic-lab`. Its counts are separate from the
assistant's. On since 2026-12-24: on production for `key:judges`, on staging for test records. The key command is the author's to run: an agent's secrets guard refuses a key piped into `ssh`.

```
security find-generic-password -s fpgasim-anthropic-lab -w | ssh <host> '/opt/fpgasim/deploy/fpgasim-admin llm key'
```

The settings are a `[llm]` section of `/etc/fpgasim/config.toml`: `enabled = true` and `principals`, the
`Principal.limit_id` values allowed to use it (`"key:judges"` and `"session:<the author's login>"`); everyone else gets
403 and uses their own provider key in the lab. Append the section to the end of the file, once. Optional keys:
`models`, `effort`, `max_tokens`, `dollars_per_day` (one principal, $3 by default), `dollars_per_day_per_address` (one
visitor address inside a key, $1), `dollars_per_day_total` ($10). The share by address needs the visitor's address
from nginx (the `real_ip` block of `deploy/nginx-build.conf.example`).
Restart as above; `/v1/info` shows `llm.enabled` and, for the caller, `llm.allowed`. The spend:

```
ssh <host> '/opt/fpgasim/deploy/fpgasim-admin llm usage'
```

## Builds without an account (decision 220)

The `[guest]` section of `/etc/fpgasim/config.toml` admits `/v1/check`, `/v1/build` and the build files without a key
or session. It is off by default; `enabled = false` (or no section) turns it off again after a restart. Optional
keys and their defaults: `builds_per_minute = 3`, `checks_per_minute = 30`, `builds_per_day = 40` and
`checks_per_day = 100` (requests that took a job), `jobs_at_once = 1`, `jobs_waiting = 4`, `jobs_per_guest = 2`
(decision 234), `max_project_bytes = 1048576`; `requests_at_once = 1`, `requests_waiting = 8`,
`requests_per_guest = 2` (guests' projects read and resolved in turn) and `artifacts_per_minute = 60` (decision 257).
`/v1/health` shows `guest`. A guest's check or build must be `application/json`; a page of another site is refused.
Where guests are on, set `checks_per_day = 500` (decision 246): the editor's checks use up 100 inside one lesson.

A guest is counted by the address in `X-Real-IP`. Behind Cloudflare in Proxied mode nginx's `$remote_addr` is a
Cloudflare address, so all guests would share a few counters (and the login failure counters per address of
accounts spec section 3.6 are shared the same way). The visitor's address comes from
the block in `deploy/nginx-build.conf.example` (`real_ip_header CF-Connecting-IP`)
includes `/etc/nginx/cloudflare-real-ip.conf`, one `set_real_ip_from` line for each Cloudflare range; make it with
`deploy/cloudflare-real-ip.sh` (section "External address"). On a new host turn guests on after that block works and a load
run is done (`tools/load/guests.mjs`; the head of the file says how). Staging has guests on since 2026-12-23,
production since 2026-12-24.

After a deployment build the examples once, so that a guest's first build of them takes no job (decision 244);
`make deploy-server` does it itself when `FPGASIM_KEY` is set:

```
FPGASIM_KEY="$(security find-generic-password -s fpgasim-e2e-prod -w)" make warm
```

The log line `guest-day` has the number of guests, builds, checks, cache answers and refusals of a day. The service
writes it when the day changes and when it stops: a day with a restart has several lines, a day without guests none.

## Checking a build on the VPS

The key is passed through an environment variable. It stays out of the shell history if the command
starts with a space:

```
 FPGASIM_KEY=<key> node tools/headless/run.mjs --server https://fpga-build.scriptorium.cc examples/blink3
```

The command builds `blink3` on the server in two visibility modes, loads the core into Node and
compares the result with `examples/blink3/expect.json`. The result line shows the build time on the
server.
