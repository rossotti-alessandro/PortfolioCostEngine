# FeeLens pilot install: one office machine, real client data

Story SC-11.6. Kit: [`deployment/local/`](../../deployment/local/). Gates: [READINESS.md](../READINESS.md) G3 to G9.
Engineering instructions, not legal advice: the DPIA, consent text and retention period are Safe Capital's
decisions (READINESS.md section 7).

**Recommended path.** Start on one machine in the Safe Capital office, reachable only from the office
network. Move to a Swiss host the firm controls only when more people or remote access are needed
(section 7). The Render demo never receives client documents.

Tested on 2026-12-06 against main (SC-11.16), in a Linux container with Docker Engine, using the kit as
written: Caddy served HTTPS with its own certificate authority; the setup admin needed password plus
authenticator code; the admin role saw no client data; a named analyst signed in with the one-time
password, chose a password, turned on the authenticator, uploaded two SYNTHETIC statements and downloaded
the Italian report; `backup.sh` wrote an age-encrypted file; `restore.sh` brought it back and the analyst
signed in again with password and code, prospect intact; `feelens.sh retention --dry-run` ran. Still to do
once on the pilot machine itself, before the first real document: the same steps there, plus installing
the Caddy root certificate on each analyst's computer.

Repeated on 2026-12-24 (SC-11.33, Docker 29, SYNTHETIC): two clients uploaded, backup, one erased, restore
(the erased client stayed erased, activity log intact), an update to a broken version (undone by itself in
30 s with the data intact) and an update to a good one.

## 1. The machine

| Need | Why |
|---|---|
| A dedicated computer (mini PC or desktop), 4+ cores, 16 GB RAM, 256 GB SSD | OCR of scanned statements is CPU-bound |
| Full-disk encryption on: LUKS (choose "encrypt" in the Ubuntu 24.04 LTS installer), FileVault (Mac) or BitLocker (Windows) | A stolen machine must not expose documents (FADP art. 8, data security) |
| Ubuntu 24.04 LTS with Docker Engine (recommended), or Docker Desktop on Mac or Windows | One supported setup, automatic security updates (`unattended-upgrades`) |
| Office network only. No port forwarding on the router. Remote use only through the firm's VPN | Nothing from the internet can reach the app |
| A second encrypted disk or a NAS share for backups, and a place offline for the backup key (a USB key in the safe) | A backup that sits next to its key protects nothing |
| Screen lock after 5 minutes, separate OS accounts, no shared login | Professional secrecy (FinIA art. 69) applies to the whole machine |

## 2. Install

```bash
sudo git clone https://github.com/rossotti-alessandro/portfoliocostengine.git /opt/feelens
cd /opt/feelens/deployment/local   # private repository: clone with a read-only GitHub token
cp .env.example .env
chmod 600 .env
openssl rand -base64 48        # paste as PCE_SECRET_KEY in .env
age-keygen -o backup-key.txt   # copy the "public key" line into BACKUP_RECIPIENT in .env,
                               # then move backup-key.txt OFF this machine (USB key in the safe)
```

In `.env` set `PCE_ADMIN_TENANT` (the firm id, e.g. `safe-capital`), `FEELENS_HOST` (the name analysts
type, e.g. `feelens.safecapital.local`, added to the office DNS or each computer's hosts file) and
`PCE_RETENTION_DAYS` (Safe Capital's decision; 90 is a placeholder). Generate `PCE_AUDIT_KEY` the same
way as `PCE_SECRET_KEY` and keep a copy offline with the backup key: without it the activity log check
cannot vouch for older entries.

```bash
docker compose up -d --build   # first build takes 5 to 10 minutes
docker compose ps              # feelens and caddy "running"
```

The compose file fixes the safe settings: sign-in with an authenticator app required (`PCE_REQUIRE_MFA=1`),
secure cookies, no demo data, an app without root rights on a read-only system, bounded logs, no outside AI (`PCE_ALLOW_EXTERNAL_AI=false`), the app reachable only through
Caddy on port 443.

**HTTPS certificate.** Caddy makes its own certificate authority. Install
`caddy/caddy/pki/authorities/local/root.crt` once on each analyst's computer as a trusted root
(Windows: double-click → Install → Local Machine → Trusted Root; Mac: Keychain Access → System → Always
Trust). With a public DNS name and a real certificate, remove the `tls internal` line from `Caddyfile`.

## 3. First admin and the other accounts

The setup admin comes from `.env`. Fill the three lines and restart:

```bash
python3 -c "import base64,os; print(base64.b32encode(os.urandom(20)).decode())"   # PCE_ADMIN_TOTP_SECRET
# also set PCE_ADMIN_USERNAME and a long PCE_ADMIN_PASSWORD, then:
docker compose up -d
```

Add the same TOTP secret to an authenticator app (Microsoft Authenticator, Google Authenticator,
1Password, Bitwarden: any TOTP app; no Microsoft 365 needed). Sign in on `https://<FEELENS_HOST>` with
username, password and the 6-digit code. The admin role sees no client data: it only manages people.

In **Settings, Team** add one account per person (never shared), with their roles (analyst, senior
reviewer, relationship manager, viewer; admin for whoever manages people, at least two people). Each add
prints a one-time password once. Give it to the person directly (in person or by phone, never by email or
chat). At the first sign-in the person:

1. signs in with the username and one-time password;
2. chooses their own password (12+ characters);
3. taps the link on the phone, or types the setup key into the authenticator app;
4. types the 6-digit code. From now on every sign-in asks for password and code;
5. is offered a two-minute guided tour on a SYNTHETIC demo client ("Take the tour" in the account menu
   repeats it). Starting it loads the demo clients; a senior reviewer erases them under Cost reviews.

Until those steps are done the account reaches nothing but account setup. The same page resets a lost
phone or password (new one-time password, authenticator removed, all sessions end), signs a person out
everywhere, and deactivates a leaver the same day. Nobody can deactivate themselves or remove their own
admin role.

Once two named people have the admin role, empty the three `PCE_ADMIN_*` lines in `.env` and run
`docker compose up -d`.

## 4. Backups (daily) and restore test (quarterly)

```bash
sudo ./deployment/local/install-schedule.sh /mnt/backup/feelens   # once; running it again changes nothing
# installs: 02:00 backup.sh, 03:00 retention (root's crontab, lines tagged "# feelens-...")
```

- `backup.sh` takes a consistent copy of the database and the stored documents, checks it (`dbcheck.py`:
  SQLite integrity check, row counts, every stored document file present), and only then encrypts it with
  the age public key before it touches the backup folder. A failed check or step deletes the copy, exits 1
  and, with `PCE_ALERT_WEBHOOK` in `.env`, posts "FeeLens backup failed: <step>" to the chat channel. It
  keeps 30 days; older backups are deleted. An erased prospect therefore disappears from backups within
  30 days: the DPIA and the deletion confirmation to the prospect must say so.
- Every quarter, prove the latest backup restores, on any machine with `age` and `python3` and the offline
  private key: `./verify-backup.sh <file> <backup-key.txt>`. It decrypts into a private temporary folder,
  runs the same checks, prints the counts and deletes the folder; the running FeeLens and `./data` are not
  touched. Record the date and the result: a backup that was never restored is not a backup.
- `restore.sh <file> <backup-key.txt>` is the real restore. It decrypts and checks the backup while FeeLens
  keeps running, then swaps it in, keeps the previous data aside, and deletes again every client erased
  after the backup was made (`data/erased.jsonl`, copied next to the backups each night: row ids and dates,
  no names). On a new machine, deletions made after the last nightly copy must be repeated by hand.
- age: <https://age-encryption.org> (BSD-3-Clause), `apt install age`.

### Updates

`sudo ./update.sh /mnt/backup/feelens` makes a backup, builds the new version while FeeLens keeps running,
swaps it and waits until it answers. If the build or the start fails, the previous version and the previous
database come back by themselves. Expect under a minute without service.

## 5. Retention and deletion

- `./feelens.sh retention --dry-run` lists prospects with no activity for `PCE_RETENTION_DAYS` days that did
  not become clients (CRM stage "won"); without `--dry-run` it erases them, with any stored file older than
  a day that no client refers to. Output is ids and counts only.
- On a prospect's request a senior reviewer erases the prospect from the cost reviews list (bin icon):
  pick the reason, optionally delete the CRM contact, type the prospect code. Documents, extracted figures, reviews,
  proposals and earlier log entries go; one log entry with the reason and counts stays as proof.

## 6. What is logged

Each sign-in, failed authenticator code, document viewed, change, export and erasure is logged with user,
time and ids, never file contents or names. Every entry is sealed with `PCE_AUDIT_KEY`; the **Activity
log** page checks the seals and reports any entry changed or removed outside the app. The web server log keeps request paths, including the prospect code typed to confirm a deletion:
use codes like `P-1042`, never a person's name, as the prospect code.

Errors go to `var/errors.jsonl` and, with `PCE_ALERT_WEBHOOK` set, to a chat channel; point an uptime
monitor at `/api/health/ready` ([OPERATIONS.md](OPERATIONS.md)).

## 7. Later: a Swiss host

When the pilot needs remote access or more users: a Swiss-owned provider with Swiss data centres
(for example Infomaniak, Geneva, or Exoscale, Geneva and Zurich zones), a small VM with an encrypted
volume, the same kit, a real DNS name with a public certificate, SSH by key only, firewall open on 443
only, and a signed processing agreement with the provider (FADP art. 9). PostgreSQL is
supported ([OPERATIONS.md](OPERATIONS.md)); single sign-on comes with SC-11.2.

## 8. Before the first real document

Tick every gate in [READINESS.md](../READINESS.md) section 2. The engineering gates G4 to G7 close with
this kit; G3 (where it runs) and G9 (DPIA, consent text, processing record, compliance sign-off) need
Safe Capital's decision and signature.
