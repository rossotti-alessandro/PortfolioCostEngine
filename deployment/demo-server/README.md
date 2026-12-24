# FeeLens demo on a private server

Story SC-10.5. Puts the SYNTHETIC demo (prospects P-1042 and P-2077, CRM contacts) on a small Linux server
you rent, with HTTPS, sign-in and data that survives restarts. For showing FeeLens to Safe Capital and
letting them try it for a few weeks.

**SYNTHETIC data only.** No client document ever goes on this server: four-eyes is off, MFA is off and the
host is not part of any agreement with Safe Capital. Real documents go through the pilot kit
([deployment/local](../local), [docs/app/PILOT_INSTALL.md](../../docs/app/PILOT_INSTALL.md)). Public
documents (fund KIDs, published bank price lists) are fine to upload.

## Server

Ubuntu 22.04 or 24.04, 2 vCPU, **4 GB RAM**, 40 GB disk, a public IPv4 address. Prices checked 2026-12-17.

Measured 2026-12-24 on 2 cores: two statements (one a phone photo) read in about 15 seconds, those two plus 14
fund KIDs in about 95 seconds, under 1 GB of memory. The table model is off here: with it the 16 documents took
over 5 minutes and gave the same total. On 4+ cores and 8 GB, put `FEELENS_TABLE_MODEL=1` in `.env` and run
`update.sh` to turn it on. This is the demo size, not the production size.

| Host | Size | Price | Note |
|---|---|---|---|
| Infomaniak VPS Lite (Switzerland) | 2 vCPU, 4 GB, 60 GB | CHF 7.20/month, paid yearly | Swiss, same kind of host as a later pilot |
| Oracle Cloud Always Free (Zurich region) | up to 2 ARM cores, 12 GB | free | Card needed at sign-up; free capacity often sold out; idle machines can be reclaimed. Steps below |
| Hetzner Cloud CX23 (Germany/Finland) | 2 vCPU, 4 GB | EUR 5.49/month, hourly | Cancel any time |
| Render paid instance | 1 CPU, 2 GB | USD 25/month | No server to manage; see GO_LIVE §A |

## Install (about 15 minutes, most of it the first build)

Sign in to the server over SSH as a user with sudo, then:

```bash
curl -fsSLO https://raw.githubusercontent.com/rossotti-alessandro/PortfolioCostEngine/main/deployment/demo-server/install.sh
sudo bash install.sh
```

The script installs Docker and a firewall (ports 22, 80, 443 only), clones main into `/opt/feelens`,
generates the sign-in password and the session key into `deployment/demo-server/.env` (readable by root
only), builds and starts. At the end it prints the address, `https://<ip-with-dashes>.sslip.io`, which gets
a normal HTTPS certificate with no domain to buy, and the password **once**: save it in a password manager.

Own domain instead: point an A record at the server, then
`sudo FEELENS_HOST=demo.example.ch FEELENS_USER=ale bash install.sh`.

### When the repository is private

The commands above need a public repository. For a private one, give the server a read-only key first:

```bash
sudo ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/feelens && sudo cat /root/.ssh/feelens.pub
```

Paste the printed line in GitHub → repository → Settings → Deploy keys → Add deploy key, **without** "Allow
write access". Then:

```bash
sudo apt-get install -y git
sudo git clone --depth 1 -c core.sshCommand="ssh -i /root/.ssh/feelens -o StrictHostKeyChecking=accept-new" \
  git@github.com:rossotti-alessandro/PortfolioCostEngine.git /opt/feelens
sudo bash /opt/feelens/deployment/demo-server/install.sh
```

`update.sh` keeps working: the clone remembers the key. A server installed while the repository was public moves
over with the same key and:

```bash
sudo git -C /opt/feelens config core.sshCommand "ssh -i /root/.ssh/feelens -o StrictHostKeyChecking=accept-new"
sudo git -C /opt/feelens remote set-url origin git@github.com:rossotti-alessandro/PortfolioCostEngine.git
```

## Oracle Cloud Always Free, step by step

Oracle gives a small allowance free for ever to win developers over to its cloud; the catches are that the
free ARM machines are often sold out, and on a free-only account an instance that stays almost idle for 7
days can be reclaimed (stopped). Checked 2026-12-17; the console wording changes from time to time.

1. **Sign up** at oracle.com/cloud/free. Home region: **Switzerland North (Zurich)**. It cannot be changed
   later and free ARM machines exist only in the home region. The card is for identity checks; nothing is
   charged within Always Free.
2. **Create the machine**: menu → Compute → Instances → Create instance.
   - Name `feelens-demo`. Image: **Canonical Ubuntu 24.04**.
   - Shape: Change shape → **Ampere** → `VM.Standard.A1.Flex`, **2 OCPU, 12 GB** (the whole free allowance).
   - Networking: create a new virtual cloud network and public subnet; **assign a public IPv4 address**.
   - SSH keys: "Generate a key pair for me", **save the private key** (or paste your own public key).
   - Create. If it says **"Out of capacity"**: try another availability domain if the list offers one,
     try 1 OCPU / 6 GB, or retry later (early morning works best). Upgrading the account to Pay As You Go
     gets capacity more easily and stops idle reclaiming, but then usage above the free allowance is billed.
3. **Open the web ports**: on the instance page click the subnet → Security → Default security list →
   Add ingress rules: source `0.0.0.0/0`, TCP, destination port `80`; again for `443`.
4. **Connect**: `ssh -i <saved-key-file> ubuntu@<public-ip>` (Mac terminal or Windows PowerShell). On
   Mac/Linux run `chmod 600 <saved-key-file>` first.
5. **Install**: the two commands in "Install" above. `install.sh` opens 80 and 443 in Oracle's own
   iptables rules (it does not use ufw there). The first build on ARM takes 10 to 20 minutes.

## Day to day

| Task | Command (on the server) |
|---|---|
| Move to the latest main | `sudo /opt/feelens/deployment/demo-server/update.sh` |
| See the password again | `sudo grep PASSWORD /opt/feelens/deployment/demo-server/.env` |
| Logs | `cd /opt/feelens/deployment/demo-server && sudo docker compose logs -f feelens` |
| Stop / start | `sudo docker compose stop` / `sudo docker compose up -d` (same folder) |
| Start again from a clean demo | `sudo docker compose down -v && sudo docker compose up -d` (deletes uploads and users) |

Give Safe Capital their own sign-in in the app (Team & access), role analyst or viewer, rather than sharing
the admin password.
