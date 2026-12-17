# FeeLens demo on a private server

Story SC-10.5. Puts the SYNTHETIC demo (prospects P-1042 and P-2077, CRM contacts) on a small Linux server
you rent, with HTTPS, sign-in and data that survives restarts. For showing FeeLens to Safe Capital and
letting them try it for a few weeks.

**SYNTHETIC data only.** No client document ever goes on this server: four-eyes is off, MFA is off and the
host is not part of any agreement with Safe Capital. Real documents go through the pilot kit
([deployment/local](../local), [docs/app/PILOT_INSTALL.md](../../docs/app/PILOT_INSTALL.md)). Public
documents (fund KIDs, published bank price lists) are fine to upload.

## Server

Ubuntu 22.04 or 24.04, 2 vCPU, **4 GB RAM** (2 GB works with the Tesseract reader only; the better scan
reader needs more than 1 GB, SC-5.26), 40 GB disk, a public IPv4 address. Prices checked 2026-12-17:

| Host | Size | Price | Note |
|---|---|---|---|
| Infomaniak VPS Lite (Switzerland) | 2 vCPU, 4 GB, 60 GB | CHF 7.20/month, paid yearly | Swiss, same kind of host as a later pilot |
| Oracle Cloud Always Free (Zurich region) | up to 2 ARM cores, 12 GB | free | Card needed at sign-up; free capacity often sold out; ARM build untested |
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
