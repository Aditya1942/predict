# Run the paper-betting daemon on an Oracle Always Free VM

Researched 2026-12-11. Nothing below was executed on a remote machine. Console labels move; the clicks match Oracle's docs as of this date.

## Answer

- **Use one Always Free `VM.Standard.A1.Flex` in the home region: 1 OCPU, 6 GB RAM, Canonical Ubuntu 24.04 aarch64, the default boot volume, a public IPv4, SSH only.** That is half of the free Ampere allowance (2 OCPU and 12 GB, which Oracle equates to the first 1,500 OCPU-hours and 9,000 GB-hours per month) [S1]. A second 1 OCPU / 6 GB instance, or a later resize, still fits. Two AMD `VM.Standard.E2.1.Micro` instances (1 GB RAM each) are a capacity fallback, not the shape to run Claude on [S1].
- **Pick India West (Mumbai), `ap-mumbai-1`, or India South (Hyderabad), `ap-hyderabad-1`, at signup. The home region cannot be changed, and Always Free compute exists only there** [S2][S3][S4][S5]. Both regions have one availability domain, so Oracle's "try another AD" advice does not apply [S4][S5].
- **The daemon needs no inbound port except SSH.** Outbound HTTPS is allowed by the default security list. View the web UI with `ssh -L 8765:127.0.0.1:8765`, not by opening 8765 [S6][S7]. Ubuntu platform images allow only SSH in, and UFW can stop the instance from booting [S8][S9].
- **On the VM: Ubuntu packages, the official `uv` installer, `uv python install 3.12`, a read-only GitHub deploy key, `uv sync`.** This repo's lockfile already has a `manylinux_2_17_aarch64` wheel for `claude-agent-sdk` 0.2.172 (about 126 MB), which is the bundled Claude Code binary. No Node.js install, and no separate `claude` on the server's `PATH`, for this pin [S10][S11].
- **Authenticate with a subscription token, not an API key.** On the Mac, `claude setup-token`, then put `CLAUDE_CODE_OAUTH_TOKEN` in `~/.predict/claude.env` on the server (mode 600). The token lasts one year and needs Pro, Max, Ultra, Team, or Enterprise [S12]. This repo blanks `ANTHROPIC_API_KEY` on purpose.
- **Stop the Mac daemon before copying `~/.predict`.** `scripts/paper-launchd.sh uninstall`, then `rsync` excluding `kev-venv` and `kevfit`. Two daemons would both bet and both spend the API-Football daily quota.
- **A system unit `predict-paper.service` (`User=ubuntu`, `Restart=always`) is the right supervisor.** A user unit also works, but only if `loginctl enable-linger ubuntu` is set, or it dies at logout [S13].
- **This workload is at risk of idle reclaim on an Always Free account.** Oracle reclaims an Always Free instance when, for 7 days, CPU P95, network, and (A1 only) memory are all under 20% [S1]. A Python daemon that mostly sleeps on 6–12 GB will sit under all three. Upgrading to Pay As You Go keeps Always Free usage free [S1][S14], but Oracle does not say that upgrade turns the idle rule off.

## 1. Always Free limits

Always Free resources are free in the home region for the life of the account, on free and paid tenancies. They show an Always Free-eligible label in the Console [S1].

| Resource | Allowance | Source |
|---|---|---|
| Ampere A1 (`VM.Standard.A1.Flex`) | First 1,500 OCPU-hours and 9,000 GB-hours per month. "For Always Free tenancies, this is equivalent to 2 OCPUs and 12 GB of memory." | [S1] |
| How to split A1 | One instance using all of it, or up to two instances of 1 OCPU each (2 OCPUs total). Memory is allocated flexibly across that 12 GB. | [S1] |
| A1 shape bounds (paid sizes; the free cap is the row above) | 1 OCPU minimum, 76 maximum. Memory minimum is 1 GB or a value matching the OCPU count, whichever is greater; maximum 64 GB per OCPU. 1 OCPU = 1 core = 1 vCPU. Network bandwidth is 1 Gbps per OCPU, up to 40 Gbps. | [S15] |
| AMD micro | Up to two `VM.Standard.E2.1.Micro`. Each is 1/8 OCPU, 1 GB RAM, one public IP, up to 50 Mbps to the internet. | [S1] |
| Where they may be created | Always Free compute must be in the home region. In a multi-AD region, A1 may be created in any AD (except South Korea North / Chuncheon). The AMD micro may be created in only one AD. | [S1] |
| Block storage | 200 GB total of boot volumes and block volumes combined, in the home region, plus five volume backups (boot and block combined). | [S1] |
| Boot volume size | The Compute section says the minimum boot volume is 47 GB and uses 47 GB in its example. The Block Volume section says a new instance "automatically receives a 50 GB boot volume", that 50 GB is the default, and that the minimum is 50 GB. The create-instance page says a custom size is 50 GB to 32 TB and must be larger than the image default. | [S1][S16] |
| Outbound data | 10 TB per month. | [S1] |
| Trial credits (separate from Always Free) | US$300 for up to 30 days. Unused credits expire. Paid resources created with those credits are reclaimed unless you upgrade. Always Free resources stay. | [S3][S14] |

**What to allocate for this daemon.** 1 OCPU and 6 GB. The process is a Python loop plus occasional Claude runs; it does not need the whole free shape. Leaving 1 OCPU and 6 GB unused stays inside the published equivalent of 2 OCPU / 12 GB [S1]. Do not check "Specify a custom boot volume size". One default boot volume (the Block Volume section's 50 GB) leaves about 150 GB of the 200 GB [S1]. Raising it toward 200 GB spends the whole disk allowance on one disk.

During the trial, do not run more than 2 OCPUs and 12 GB of A1 in total. If you do, "all existing OCI Ampere A1 Compute instances are disabled and then deleted after 30 days, unless you upgrade to a paid account" [S3].

### Idle reclaim, in Oracle's words

> Idle Always Free compute instances may be reclaimed by Oracle. Oracle will deem virtual machine and bare metal compute instances as idle if, during a 7-day period, the following are true:
>
> - CPU utilization for the 95th percentile is less than 20%
> - Network utilization is less than 20%
> - Memory utilization is less than 20% (applies to A1 shapes only)

[S1]

"The following are true" means all of the listed conditions. One metric at or above 20% means the instance is not idle under this test. CPU is a 95th percentile. Memory and network are not given an aggregation, and the page does not say what the percentages are of (allocated RAM, shape bandwidth, or something else). That gap is in section 11.

### Pay As You Go

Upgrade in the Console: the **Upgrade** link in the top banner, or the Oracle Cloud logo and then **Upgrade** in the right sidebar [S3]. Billing path: **Billing & Cost Management → Upgrade and Manage Payment → Upgrade your account** [S17]. There is no downgrade. A paid account still has Always Free resources, with no minimum and no prepayment [S14].

Oracle's own statements:

- "Oracle doesn't charge for Always Free resources after you upgrade, and will only charge you for resource usage above the Always Free limits." [S1]
- "You will only be charged for services that you use that exceeds Always Free." [S14]
- "Pay As You Go accounts are subject to different capacity limits than Always Free accounts." [S14]
- "Are Always Free services available for paid accounts? Yes, for paid accounts using universal credit pricing." [S14]

The idle-reclaim paragraph does not say paid accounts are exempt. It says "Always Free compute instances", and the same page says Always Free resources exist on paid accounts [S1]. Whether PAYG stops reclaim is unverified. See section 11.

After a PAYG upgrade, set a compartment quota if you want a hard cap so a mis-click cannot bill you [S1]. The upgrade itself can take a day or two [S17].

## 2. Signup from India

1. Open https://signup.oraclecloud.com [S2]. The marketing page is https://www.oracle.com/cloud/free/ [S14].
2. Country: India. Name, email. Oracle allows one cloud account per email address [S2], and "One Oracle Cloud Free Trial or Always Free account is permitted per person. Creating or attempting to create multiple free accounts is prohibited." [S14]
3. CAPTCHA, then **Verify my email**. The link is valid for 30 minutes. Subject: "Confirm your Oracle cloud account" [S2].
4. Password: 8–40 characters, with 1 lowercase, 1 uppercase, 1 number, 1 special character. It cannot contain your first name, last name, email, spaces, or `` ` ~ < > \ `` [S2].
5. Cloud account name (permanent identifier) and **Home Region**. "You can't change this after signing up." [S2] Always Free compute and Autonomous Database can be created only in that home region [S3][S1].
6. Address and phone. "For security purposes, most users need a mobile phone number and a credit card to create an account." [S3]
7. **Add payment verification method → Credit Card.** Finish. Accept terms. **Start my free trial** [S2].

### Which card, and the hold

| Fact | Wording | Source |
|---|---|---|
| Cards that work | "We accept credit cards and debit cards that function like credit cards." Signup also allows a debit card with a Visa, Mastercard, Discover, or American Express logo that does not require a PIN. | [S14][S2] |
| Cards that do not | "We do not accept debit cards with a PIN or virtual, single-use, or prepaid cards." An Oracle tutorial says a prepaid card "is blocked by Oracle." | [S14][S18] |
| Signup hold, amount | "When you sign up for the Free Tier, your credit card is authorized for $1 USD (or its equivalent in your country) at the time of sign-up." The signup task itself only says "a small, temporary charge" and that the card "won't be charged unless you elect to upgrade." | [S17][S2] |
| Upgrade hold, amount | "When upgrading your free account, however, your credit card is authorized for $100 USD (or its equivalent in your country)." | [S17] |
| What happens to the hold | Both authorizations "are immediately reversed on the Oracle side." The bank decides how long the reversal takes. The FAQ says holds "are removed by your bank, typically within three to five days, and do not result in actual charges." | [S17][S14] |

The $1 / $100 sentences sit on the upgrade page, whose tools section says customers outside the United States should follow "Upgrade Your Free Oracle Cloud Promotion" rather than the US upgrade screen [S17]. The dollar amounts are written as Free Tier rules, not as a US-only price. There is no separate India amount in these pages. The FAQ's card rules (no PIN debit, no virtual, no prepaid) are the global ones [S14].

### Home region

| Console name | Identifier | Region key in the launch note | Availability domains | Source |
|---|---|---|---|---|
| India West (Mumbai) | `ap-mumbai-1` | BOM | 1 | [S4] |
| India South (Hyderabad) | `ap-hyderabad-1` | YYD (the April 2020 launch note; the identifier is `ap-hyderabad-1`) | 1 | [S5] |

Either is a valid home region for commercial OCI [S14][S19]. Choose the city you want the VM in. Always Free Ampere capacity is a property of that one region for the life of the account [S1][S3]. Mumbai is listed for Always Free Autonomous AI Database 26ai; Hyderabad is not in that list [S20]. This daemon does not need that database. It does need the compute allowance, which is home-region Always Free compute, not that database list [S1].

If the country or region you want is missing at signup, Oracle says contact Sales or the chat link. "For some countries, you might not be able to request a free promotion from the Oracle Cloud website." [S2][S14]

### Signup failures that the docs name

- Email link older than 30 minutes [S2].
- A second account on the same email, or a second free account for the same person. The second is prohibited and is a stated reason for suspension or termination [S2][S14].
- Prepaid, virtual, single-use, or PIN debit card [S14][S18].
- Home region chosen casually. It cannot be changed [S2].
- Services not visible yet. "Registering your account with all services and regions can take a few minutes." [S14]
- Sign-in or MFA trouble: the chat link in the menu bar [S14].
- Contact or billing details that are not "accurate, valid, and used with consent" [S14].

No Oracle page found for this research lists an India-only card failure beyond those rules.

## 3. Create the VM

**Compute → Instances → Create instance** [S16].

| Step | What to set |
|---|---|
| Name | `predict` (anything stable) |
| Placement / availability domain | The only AD. Mumbai and Hyderabad each have one [S4][S5]. |
| Image | **Change image → Platform images → Ubuntu → Canonical Ubuntu 24.04**, the build whose name contains `aarch64`, not "Minimal". Current family name pattern: `Canonical-Ubuntu-24.04-aarch64-<date>-<n>`. As of the image index fetched for this note, a build dated 2026-09-18 exists. Arm shapes must use the standard Ubuntu image, not Minimal Ubuntu. Images whose name contains `aarch64` are the Arm images. | [S8][S21] |
| Shape | **Change shape → Virtual machine → Ampere → `VM.Standard.A1.Flex`**. Oracle marks this shape Always Free. Set **1 OCPU** and **6 GB**. If the shape is disabled, it is incompatible with the image or not available in this AD. If it is missing, you have no service limit for it. | [S16][S1] |
| Networking | Leave the wizard's new VCN and public subnet, or pick an existing public subnet. **Automatically assign public IPv4 address** stays checked. A public IP on a public subnet is what makes SSH from your Mac work. | [S16] |
| SSH keys | **Paste public key** or **Upload public key files (.pub)** of a key you already have, or **Generate a key pair for me** and download the private key before you leave the page. The public key is installed for the user `ubuntu`. | [S16][S8] |
| Boot volume | Leave **Specify a custom boot volume size** unchecked. | [S16][S1] |
| Create | **Create**. The instance page shows the public IP when it is running. | [S16] |

Free Tier tenancies that are not paid and have no trial credits can have up to 2 VCNs [S1]. The wizard's default VCN is enough. Do not add a load balancer.

### "Out of host capacity"

Oracle's wording, from the Always Free page and the FAQ [S1][S14]:

> If you receive an "out of host capacity" error when trying to create a Compute instance, this indicates a temporary lack of Always Free shapes in your home region. Try creating the instance in a different availability domain, or wait a while, then try to create the instance again. You can also choose to upgrade your account to Pay as You Go or another Paid account type, which gives you access to more types of Compute resources.

The FAQ adds that more capacity "might take several days", and repeats the other-AD and wait advice [S14]. It also says PAYG accounts "are subject to different capacity limits than Always Free accounts" [S14]. It does not say a paid account skips the A1 host-capacity error, and it does not say a smaller shape is easier to place.

Because Mumbai and Hyderabad have one AD each, the other-AD step cannot be done there [S4][S5]. What Oracle still tells you to do: wait and try again, or upgrade.

**Community, not Oracle** [C1][C2][C3]: people in Mumbai report the free A1 pool as full for days, and report that a 1 OCPU shape, retrying later (often at night), or a PAYG upgrade is what eventually worked. Some of those posts say PAYG draws from a different pool. Treat that as a report. Retry scripts that hammer the API are a community workaround; Oracle does not document them, and the FAQ forbids multiple free accounts and inaccurate signup data as a way around capacity [S14]. Do not create a second free account to chase another region.

If A1 will not launch and you need the daemon up, the AMD micro is the documented Always Free shape that is still available: two instances, 1 GB RAM, x86 [S1]. Use the Ubuntu 24.04 image **without** `aarch64` in the name [S8]. 1 GB is below what a Claude Agent run comfortably needs. Prefer waiting for A1.

## 4. Networking

From the Mac, with the private key that matches the key you uploaded:

```bash
ssh -i ~/.ssh/oracle_predict ubuntu@<public-ip>
```

The username on an Ubuntu platform image is `ubuntu`. That user has sudo. Root login is disabled. The public key you supplied is written to `/home/ubuntu/.ssh/authorized_keys` [S8].

The default security list allows stateful ingress to TCP 22 from the source ranges Oracle set, and stateful egress of all traffic [S6]. This daemon only makes outbound HTTPS (API-Football, football-data.org, football-data.co.uk, and Claude). It does not need any ingress rule besides SSH. Do not add 8765, or any other port, to the security list or to iptables.

Tenancies are by default not allowed to send email out of TCP port 25 [S1]. This app does not send mail.

### Web UI through an SSH tunnel

The UI is `uv run predict serve`, which listens on `127.0.0.1:8765` (paper view: `http://127.0.0.1:8765/paper`). That command is separate from the daemon. On the Mac:

```bash
ssh -i ~/.ssh/oracle_predict -L 8765:127.0.0.1:8765 ubuntu@<public-ip>
```

Leave that session open. On the Mac, open http://127.0.0.1:8765/paper . `-L` forwards the local port to the remote address as the server sees it [S7]. Nothing on the VM needs to listen on a public interface.

On the VM, in a second SSH session, from the repo: `uv run predict serve`. Stop it when you are done looking. Do not put `predict serve` in the systemd unit.

### Ubuntu iptables on OCI

"Instances created using platform images have a default set of firewall rules that allow only SSH access." Those rules must keep letting root reach the iSCSI endpoints `169.254.0.2:3260` and `169.254.2.0/24:3260`. Removing them lets a non-root user reach the boot disk [S8].

"Do not use Uncomplicated Firewall (UFW) to edit firewall rules on an Ubuntu image. Using UFW to edit rules might cause an instance not to boot." If you ever must change a rule, edit `/etc/iptables/rules.v4` and apply it with `iptables-restore < /etc/iptables/rules.v4`. Do not use `ufw` [S9][S8].

For this app, change nothing. SSH already works, and outbound HTTPS is not what those ingress rules block.

## 5. Server setup (Ubuntu 24.04 arm64)

Oracle's Ubuntu images tell you to apply updates yourself [S8]:

```bash
sudo apt-get update
sudo apt-get upgrade -y
sudo apt-get install -y git sqlite3 ca-certificates curl
```

`git` is for the clone. `sqlite3` is the CLI used in the check below (Python's sqlite is inside the uv environment). `curl` and `ca-certificates` are what the uv and Claude installers use.

**Timezone.** Leave the instance on UTC. Confirm with `timedatectl`; it prints `Time zone: UTC` on a cloud image that was not changed [S22]. This repo's daemon calls `datetime.now(UTC)` and syncs at 05:00 UTC, so the system zone does not move Time Points. UTC still matters because `journalctl` timestamps follow the system zone. Do not run `timedatectl set-timezone Asia/Kolkata`.

**uv**, official installer [S23]. It puts the binary in `~/.local/bin` and may edit your shell profile. A systemd service does not read that profile, which is why the unit sets `PATH` itself.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"
uv --version
uv python install 3.12
```

`uv python install 3.12` installs the latest 3.12 from Astral's python-build-standalone builds and links `python3.12` into `~/.local/bin` [S24]. `uv sync` would also download a missing interpreter on its own [S24]. This repo's `requires-python` is `>=3.12`.

**Clone.** A deploy key is an SSH key that GitHub attaches to one repository. It is read-only unless you tick write access. Read-only is enough for `git pull` [S25].

On the VM:

```bash
ssh-keygen -t ed25519 -f ~/.ssh/predict_deploy -N ""
cat ~/.ssh/predict_deploy.pub
```

On GitHub: the repo → **Settings → Deploy keys → Add deploy key**. Paste the public key. Leave **Allow write access** off [S25].

On the VM:

```bash
cat >> ~/.ssh/config <<'EOF'
Host github.com
  HostName github.com
  User git
  IdentityFile ~/.ssh/predict_deploy
  IdentitiesOnly yes
EOF
chmod 600 ~/.ssh/config ~/.ssh/predict_deploy
ssh -T git@github.com
git clone git@github.com:OWNER/predict.git ~/predict
cd ~/predict
uv sync
```

`uv sync` installs the lockfile, including `claude_agent_sdk-0.2.172` `manylinux_2_17_aarch64`, into the project's environment. Ubuntu 24.04's glibc is newer than 2.17, so that wheel is the one that applies.

Alternative to a deploy key: install GitHub CLI and `gh auth login` (device code works without a browser on the server). That puts a user credential on the VM. A deploy key is the smaller credential [S25]. The `gh` manual is [S26].

Kev does not run here. `kev-venv` and `kevfit` stay on the Mac (next section). News scoring tries Kev at `127.0.0.1:8009` and, when that is down, uses Claude (`PREDICT_SCORER_MODEL`, default `haiku`). That fallback is the path this VM will take.

## 6. Claude login, headless

This repo's runner refuses an API key: if `ANTHROPIC_API_KEY` is set, it passes `ANTHROPIC_API_KEY=""` into the SDK. Do not put an API key in the environment.

The official headless credential is a long-lived OAuth token [S12]:

> For CI pipelines, scripts, or other environments where interactive browser login isn’t available, generate a one-year OAuth token with `claude setup-token`.
>
> The command opens the same browser authorization flow as `/login`, and the token prints to the terminal after you approve access in the browser. It does not save the token anywhere; copy it and set it as the `CLAUDE_CODE_OAUTH_TOKEN` environment variable.

On the **Mac** (a machine with a browser and Claude Code installed), not on the VM:

```bash
claude setup-token
```

The token requires a Pro, Max, Ultra, Team, or Enterprise plan. The free claude.ai plan does not include Claude Code [S12][S10]. The token cannot start Remote Control sessions or fetch claude.ai connectors. Bare mode ignores it [S12]. This app does not pass `--bare`.

On the VM, after the rsync in the next section has created `~/.predict`:

```bash
umask 077
printf 'CLAUDE_CODE_OAUTH_TOKEN=%s\n' 'PASTE_TOKEN_HERE' > ~/.predict/claude.env
chmod 600 ~/.predict/claude.env
```

The systemd unit loads that file. The Python SDK's `env` option is "merged on top of the inherited process environment" [S11], and this repo passes an empty `env` unless an API key is set. The token in the service environment is therefore visible to the bundled CLI. Authentication precedence places `CLAUDE_CODE_OAUTH_TOKEN` above the subscription login files, and that order applies to "the CLI and the surfaces that wrap it, including the Agent SDK" [S12].

**Node and a separate `claude` binary.** "Both the TypeScript and Python SDKs bundle a native Claude Code binary for most installs, and the spawned CLI needs no separate Node.js install." [S27] The documented Python exception is a source install with no platform wheel, "for example on ARM64 Windows" [S28]. This lockfile's Linux arm64 artifact is a wheel, so `uv sync` on this VM should not hit that exception. If a later run logs `CLINotFoundError` / "Claude Code not found", the SDK looked on `PATH` and in its usual locations and found nothing [S29]. Then install the native CLI (still no Node required at runtime) [S10]:

```bash
curl -fsSL https://claude.ai/install.sh | bash
```

That links `~/.local/bin/claude`. The unit's `PATH` already includes that directory. Confirm with `claude --version` in a login that has `~/.local/bin` on `PATH` [S10].

**Other way, if you would rather log in on the server.** Install the CLI as above, run `claude auth login` (or just `claude`). If no browser opens, press `c` to copy the login URL, open it on the Mac, and if the browser shows a code, paste it at `Paste code here if prompted` [S12]. That writes credentials under the `ubuntu` user's Claude config. The token method is the one the headless page tells you to use, and it does not depend on those files surviving. The token is also the method the Agent SDK docs give for "you run the agent yourself under your own Claude subscription" [S30].

Anthropic also says: "Unless previously approved, Anthropic does not allow third party developers to offer claude.ai login or rate limits for their products, including agents built on the Claude Agent SDK." [S28] That sentence is about offering subscription login inside a product for other people. It is not a second set of steps. The steps above are the documented way to run your own subscription on a machine you administer.

The token expires in a year. `claude setup-token` again, replace the line in `claude.env`, then `sudo systemctl restart predict-paper`. Using Claude Code does not extend the expiry [S12].

## 7. Copy state from the Mac

Do this before the systemd unit is started, and stop the Mac daemon first. The launchd agent is `scripts/paper-launchd.sh`. `uninstall` bootstraps it out and deletes the plist. Two running daemons would both place paper bets and both count against the same API-Football key (free plan: 100 requests/day). Stop it before the copy so `paper.db` is not read mid-write.

On the Mac, from the repo:

```bash
scripts/paper-launchd.sh uninstall
rsync -av \
  --exclude kev-venv \
  --exclude kevfit \
  ~/.predict/ ubuntu@<public-ip>:~/.predict/
```

`rsync -av` preserves times and copies recursively [S31]. The trailing slash on the source copies the contents into `~/.predict/` on the server. `kev-venv` and `kevfit` are the Mac Kev environment and weights; they are large and unused on the VM.

That copy includes `~/.predict/.env` (API keys), `paper.db`, `history.db`, `upcoming.db`, `predict.db`, and `cache/`. This repo's stores open those files with `sqlite3.connect` and do not set WAL mode, so once the daemon has exited, each `.db` file is the database.

Then:

```bash
ssh -i ~/.ssh/oracle_predict ubuntu@<public-ip> 'chmod 600 ~/.predict/.env ~/.predict/claude.env'
```

`chmod 600` is owner read/write, no group or other access [S32]. `.env` holds `API_FOOTBALL_KEY` and `FOOTBALL_DATA_ORG_TOKEN`. The daemon refuses to start without the football-data.org token in `~/.predict/.env`.

Do not start `scripts/paper-launchd.sh install` again on the Mac while the VM service is running.

## 8. systemd

A system unit runs at boot as `ubuntu` without a login session. A user unit (`~/.config/systemd/user/`) runs inside the user manager, which systemd stops at logout unless lingering is on. `loginctl enable-linger ubuntu` "starts a user manager for the user at boot and keeps it running after logout" [S13]. Use the system unit. Lingering is the extra step people forget.

`/etc/systemd/system/predict-paper.service`:

```ini
[Unit]
Description=Predict paper-betting daemon
Wants=network-online.target
After=network-online.target

[Service]
Type=exec
User=ubuntu
Group=ubuntu
WorkingDirectory=/home/ubuntu/predict
Environment=PATH=/home/ubuntu/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
EnvironmentFile=/home/ubuntu/.predict/claude.env
ExecStart=/home/ubuntu/.local/bin/uv run predict paper run
Restart=always
RestartSec=30

[Install]
WantedBy=multi-user.target
```

Why each line is there:

| Directive | Why |
|---|---|
| `Wants=` and `After=network-online.target` | `After=` only orders the unit. `Wants=` pulls `network-online.target` in, which is the target that waits until the network is configured. Both are required [S33]. |
| `Type=exec` | The default when `ExecStart=` is set is `Type=simple`, which marks the unit started before `execve`. `Type=exec` waits until `uv` has been executed, so a missing binary fails the start instead of looking healthy [S34]. |
| `User=ubuntu` | systemd sets `$USER`, `$LOGNAME`, `$HOME`, and `$SHELL` from that account's passwd entry [S35]. `$HOME` is `/home/ubuntu`, which is where `~/.predict` resolves. |
| `WorkingDirectory` | `uv run` must see `pyproject.toml`. This is the clone path from section 5. |
| `Environment=PATH=...` | The service manager's default `PATH` does not include `~/.local/bin`, and it does not source `.profile` [S35]. `uv` and, if you installed it, `claude` live there. |
| `EnvironmentFile=` | systemd reads this as root before dropping to `ubuntu`, so mode 600 is fine [S35]. Keeps the OAuth token out of the unit file, which is world-readable under `/etc`. |
| `ExecStart=` | Absolute path. systemd does not search `PATH` for the executable named in `ExecStart=` [S34]. `uv run` then finds the project environment. |
| `Restart=always` | Restart on a clean exit, a crash, a signal, or a timeout. It does not restart when you `systemctl stop` the unit [S34]. `RestartSec=30` waits 30 seconds; the default is 100ms [S34]. |
| `WantedBy=multi-user.target` | `enable` installs a boot symlink for a normal multi-user boot [S33]. |

`Restart=on-failure` is what systemd recommends for long-running services [S34]. `always` is what you want here: if the daemon exits 0, it should come back. Restarts are still subject to the start rate limit (`StartLimitIntervalSec=` / `StartLimitBurst=`) [S34].

```bash
sudo install -m 644 /dev/null /etc/systemd/system/predict-paper.service
sudo nano /etc/systemd/system/predict-paper.service   # paste the unit
sudo systemctl daemon-reload
sudo systemctl enable --now predict-paper
systemctl status predict-paper --no-pager
journalctl -u predict-paper -f
```

`enable --now` enables at boot and starts it now. `status` should show `active (running)`. `journalctl -u predict-paper -f` follows the unit's stdout and stderr [S36]. The daemon also appends to `~/.predict/paper.log` itself, so the file and the journal both have the log.

`systemctl stop predict-paper` is the off switch. It will not immediately respawn: a stop requested by the manager is not a restart [S34].

## 9. Verify

On the VM, after the unit is up:

```bash
cd ~/predict
uv run predict paper report --headline
sqlite3 ~/.predict/paper.db "select count(*) from paper_bets"
tail -n 50 ~/.predict/paper.log
systemctl is-active predict-paper
```

`predict paper report --headline` is the CLI's short account summary. `paper_bets` is the table the paper store creates. The count should match what you had on the Mac after the rsync. `paper.log` is the daemon's own log file. `is-active` prints `active`.

Give it a few minutes, then check the journal again. A missing `FOOTBALL_DATA_ORG_TOKEN` stops the process at startup; `Restart=always` will then try every 30 seconds, which is noisy and still wrong until `.env` is fixed.

## 10. Updating code later

On the VM:

```bash
cd ~/predict
git pull
uv sync
sudo systemctl restart predict-paper
systemctl status predict-paper --no-pager
```

`git pull` uses the deploy key. `uv sync` picks up lockfile changes, including a newer Agent SDK wheel (that wheel is how the bundled Claude Code binary moves [S27]). `restart` stops and starts the unit. Do not run `scripts/paper-launchd.sh` on the VM; that script is launchd and macOS paths.

If you rsync `~/.predict` again later, `sudo systemctl stop predict-paper` first, rsync, then start. Copying `paper.db` while the daemon has it open will race the writer.

## 11. Risks and gotchas

**Idle reclaim applies to this app.** The test is 7 days with CPU P95 under 20%, network under 20%, and A1 memory under 20%, all at once [S1]. This daemon does about 100 outbound HTTPS calls a day and runs Claude sometimes. On a 1 Gbps-per-OCPU shape [S15], that traffic is nowhere near a fifth of the link, if "network utilization" means the shape's bandwidth. Oracle does not say that it means that. A resident set of a few hundred megabytes is under 20% of 6 GB (1.2 GB) and of 12 GB (2.4 GB), if "memory utilization" means used/allocated. Oracle does not say that either. CPU P95 over a week of mostly sleeping is the easiest condition to meet. The honest reading: on 1 OCPU / 6 GB this process is the kind of guest the rule describes, and it can be reclaimed.

What Oracle tells you to do: not meet the test. It does not publish a keep-alive. It does not say that `systemd` `Restart=always` counts as utilization. A process that is alive and idle is still idle.

What is not established: that upgrading to Pay As You Go removes the rule. The reclaim sentence is still on the Always Free page, which covers paid accounts, and the FAQ's PAYG answers talk about price and capacity, not about this test [S1][S14]. Community write-ups say a PAYG upgrade is how they stopped reclaim, and some say a support mail told them that [C2][C3]. One community tool author reports an idle A1 on PAYG still present after five months, and also says the current docs do not promise it [C4]. Do not treat PAYG as a documented off switch.

If you stay on Always Free, open **Observability & Management → Monitoring** (Always Free includes a large ingestion allowance [S1]) after the instance has run for 7 days and read CPU, memory, and network. If all three are under 20%, you are inside the window Oracle described.

**Account termination is a separate rule from instance reclaim.** The FAQ [S14]:

- One free account per person. Multiple free accounts are prohibited.
- Contact and billing information must stay accurate.
- "Accounts left idle for 30 days or more may be deemed abandoned and become eligible for suspension or termination."
- Breaking those rules or the Cloud Services Agreement can suspend or terminate the account.

A different page says a free account "remain[s] active and available to you as long as the account has been used within the past 60 days" [S37]. Oracle does not define "used" or "idle" for the account (as opposed to the 7-day instance test). A VM that is running is the strongest ordinary reading of "used". The 30-day and 60-day sentences disagree; both are quoted here, and neither says a light daemon satisfies them.

Reclaimed **paid** trial resources "can’t be restored" [S14]. An idle-reclaimed compute instance is a different event; community reports say the boot volume was still there and the instance was not [C3]. Oracle's restore answer on the FAQ is about trial expiry, not about the 7-day idle test.

**Capacity.** A1 in a one-AD Indian home region can fail to launch for days [S14][S4][S5]. Community reports from Mumbai in 2026 describe the free pool as chronically full [C1][C3]. The AMD micro is the shape that is still in the Always Free list when A1 is not [S1].

**Keys.** `~/.predict/.env` and `~/.predict/claude.env` are mode 600. The OAuth token is a one-year key to your Claude subscription; anyone who can read it can use that subscription until it expires [S12]. The unit file must not contain it. Do not open extra ports. The deploy key is read-only and is a credential with no expiry [S25]; delete it in GitHub if you destroy the VM. Prefer not to put your personal GitHub SSH key on the server.

**Quota and double betting.** Only one daemon. Mac launchd uninstalled before the VM unit is enabled, and left uninstalled.

**UFW.** Enabling it on an Ubuntu platform image can make the next reboot fail, because it drops the iSCSI rules the boot volume needs [S9].

**Trial overhang.** More than 2 OCPU or 12 GB of A1, or any non-Always-Free resource, is paid-trial usage and is deleted after the trial unless you upgrade [S3][S14].

## Couldn't confirm

- That Pay As You Go exempts an Always Free shape from the 7-day idle reclaim. The docs do not say it. Community reports say it does [C2][C3][C4].
- The denominator and the aggregation for "network utilization" and "memory utilization" in the idle test. Only CPU is specified as a 95th percentile [S1].
- An India-specific card-hold amount. The documented signup authorization is $1 USD or the local equivalent, reversed on Oracle's side [S17][S14]. No Oracle page found states a different India figure, or lists Indian-bank declines.
- Whether the Hyderabad region key is still `YYD`. That is the key in the April 2020 launch note [S5]. The identifier `ap-hyderabad-1` is what the current region tables use [S19]. The Console shows the city name, which is what you select.
- That a 1 GB AMD micro can finish a Claude Agent run without being killed. The shape's RAM is 1 GB [S1]. It was not tried.
- That Oracle's "accounts left idle for 30 days" and "used within the past 60 days" refer to the same measurement [S14][S37].

## Sources

- [S1] Oracle, Always Free Resources (fetched 2026-12-11): https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm — Compute shapes and hour caps, boot-volume paragraphs, 200 GB block storage, 10 TB egress, idle-reclaim wording, home region, out-of-capacity note, PAYG billing sentence.
- [S2] Oracle, Sign Up for the Free Oracle Cloud Promotion: https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-Sign_Up_for_Free_Oracle_Cloud_Promotion.htm — signup steps, 30-minute email link, one account per email, home region cannot be changed, card types on the form, "small, temporary charge".
- [S3] Oracle, Oracle Cloud Infrastructure Free Tier: https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier.htm — $300 / 30 days, phone and card, Always Free only in the home region, A1 over-limit deletion after the trial, upgrade clicks.
- [S4] Oracle release note, New region in Mumbai, India (2019-07-26): https://docs.oracle.com/en-us/iaas/releasenotes/changes/6e550337-46d5-4b71-a743-60e6adc4ebc1/ — `ap-mumbai-1`, key BOM, one availability domain.
- [S5] Oracle release note, New region in Hyderabad, India (2020-04-30): https://docs.oracle.com/en-us/iaas/releasenotes/changes/0678da2c-4dba-4199-86e5-5e304cc59bf2/ — `ap-hyderabad-1`, key YYD, one availability domain.
- [S6] Oracle, Security Lists: https://docs.oracle.com/en-us/iaas/Content/Network/Concepts/securitylists.htm — default list allows SSH ingress and all egress.
- [S7] OpenSSH manual, `ssh`, local forwarding: https://man.openbsd.org/ssh — `-L [bind_address:]port:host:hostport`.
- [S8] Oracle, Platform Images: https://docs.oracle.com/en-us/iaas/Content/Compute/References/images.htm — Ubuntu 24.04 image names, `aarch64` means Arm, Minimal Ubuntu is not for Arm, user `ubuntu`, firewall allows only SSH, iSCSI rules, `apt-get update` / `apt-get upgrade`.
- [S9] Oracle, Known Issues for Compute: https://docs.oracle.com/en-us/iaas/Content/Compute/known-issues.htm — UFW can prevent reboot; edit `/etc/iptables/rules.v4` instead.
- [S10] Claude Code, Advanced setup: https://code.claude.com/docs/en/setup — `curl -fsSL https://claude.ai/install.sh | bash`, `~/.local/bin/claude`, native binary does not need Node at runtime, free plan has no Claude Code.
- [S11] Claude Code, Agent SDK reference, Python: https://code.claude.com/docs/en/agent-sdk/python — `env` is merged onto the inherited environment; `cli_path`.
- [S12] Claude Code, Authentication: https://code.claude.com/docs/en/authentication — `claude setup-token`, `CLAUDE_CODE_OAUTH_TOKEN`, one-year token, plan requirement, URL copy-paste login (`c`), precedence including the Agent SDK.
- [S13] systemd, `loginctl(1)`: https://www.freedesktop.org/software/systemd/man/latest/loginctl.html — `enable-linger`.
- [S14] Oracle, Cloud Free Tier FAQ: https://www.oracle.com/cloud/free/faq/ — one account per person, card types, 30-day abandonment, $300 trial, PAYG charges only above Always Free, PAYG capacity limits differ, out-of-capacity FAQ, no downgrade.
- [S15] Oracle, Compute Shapes: https://docs.oracle.com/en-us/iaas/Content/Compute/References/computeshapes.htm — A1 OCPU = 1 vCPU, memory bounds, 1 Gbps per OCPU.
- [S16] Oracle, Creating an Instance: https://docs.oracle.com/en-us/iaas/Content/Compute/Tasks/launchinginstance.htm — Create instance, Change image, Change shape, Ampere / `VM.Standard.A1.Flex`, public IPv4 checkbox, SSH key upload, custom boot volume 50 GB to 32 TB.
- [S17] Oracle, Managing Account Upgrades and Payment Method: https://docs.oracle.com/en-us/iaas/Content/Billing/Tasks/changingpaymentmethod.htm — $1 signup authorization, $100 upgrade authorization, both reversed on Oracle's side, upgrade clicks, upgrade can take a day or two. The same page says customers outside the US use a different upgrade link.
- [S18] Oracle, Get Started with OCI and OCI Console Using a Free Account: https://docs.oracle.com/en/learn/get-started-with-oci-and-oci-console/ — prepaid cards are blocked; home-region acknowledgement in the tutorial flow.
- [S19] Oracle, Regional Availability for Multicloud: https://docs.oracle.com/en-us/iaas/Content/multicloud/regions.htm — India West (Mumbai) `ap-mumbai-1` and India South (Hyderabad) `ap-hyderabad-1` listed Live.
- [S20] Oracle, Always Free Autonomous AI Database: https://docs.oracle.com/en-us/iaas/autonomous-database-serverless/doc/autonomous-always-free.html — Mumbai is in the 26ai region list; Hyderabad is not. Always Free databases only in the home region.
- [S21] Oracle, Ubuntu 24.04 image index: https://docs.oracle.com/en-us/iaas/images/ubuntu-2404/ — `Canonical-Ubuntu-24.04-aarch64-2026.09.18-0` and earlier aarch64 builds.
- [S22] Ubuntu man page, `timedatectl(1)` (noble): https://manpages.ubuntu.com/manpages/noble/man1/timedatectl.1.html — show and set the system timezone.
- [S23] uv, Installation: https://docs.astral.sh/uv/getting-started/installation/ — `curl -LsSf https://astral.sh/uv/install.sh | sh`.
- [S24] uv, Installing Python: https://docs.astral.sh/uv/guides/install-python/ — `uv python install 3.12`; missing versions are downloaded automatically. Interpreter builds are python-build-standalone, not python.org.
- [S25] GitHub Docs, Managing deploy keys: https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys — read-only by default, one repo, no expiry, `ssh-keygen` then repo Settings → Deploy keys.
- [S26] GitHub CLI, `gh auth login`: https://cli.github.com/manual/gh_auth_login — interactive login, including a device code when there is no browser.
- [S27] Claude Code, Hosting the Agent SDK: https://code.claude.com/docs/en/agent-sdk/hosting — bundled native binary, no Node.js for the spawned CLI, Python `env` merges.
- [S28] Claude Code, Agent SDK quickstart: https://code.claude.com/docs/en/agent-sdk/quickstart — bundled binary; source-install exception (example: ARM64 Windows); third-party subscription-login restriction.
- [S29] Claude Code, Troubleshoot the Agent SDK: https://code.claude.com/docs/en/agent-sdk/troubleshooting — `CLINotFoundError`, PATH differs under a service manager.
- [S30] Claude Code, Persist sessions to external storage: https://code.claude.com/docs/en/agent-sdk/session-storage — set `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token` when you run the agent yourself on your own subscription.
- [S31] rsync manual: https://download.samba.org/pub/rsync/rsync.1 — `-a` archive mode, `-v` verbose.
- [S32] GNU coreutils, `chmod`: https://www.gnu.org/software/coreutils/manual/html_node/chmod-invocation.html — numeric mode `600`.
- [S33] systemd, `systemd.special(7)`: https://www.freedesktop.org/software/systemd/man/latest/systemd.special.html — `network-online.target` (order with `After=` and pull in with `Wants=`), `multi-user.target`.
- [S34] systemd, `systemd.service(5)`: https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html — `Type=exec`, `ExecStart=` is not searched on `PATH`, `Restart=always`, `RestartSec=` default 100ms, stop is not a restart.
- [S35] systemd, `systemd.exec(5)`: https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html — `User=` sets `$HOME` from passwd, `WorkingDirectory=`, `Environment=`, `EnvironmentFile=`, default `PATH`.
- [S36] systemd, `journalctl(1)`: https://www.freedesktop.org/software/systemd/man/latest/journalctl.html — `-u` selects a unit, `-f` follows.
- [S37] Oracle, What Happens When the Promotion Expires: https://docs.oracle.com/en-us/iaas/Content/GSG/Tasks/signingup_topic-What_Happens_When_the_Promotion_Expires.htm — free account stays available if used within 60 days; 30-day grace after the trial; Always Free resources are not the ones reclaimed at trial end.

Community (workarounds and reports, not facts about Oracle's policy):

- [C1] Reddit, r/oraclecloud, "Oracle Cloud A1 Flex out of capacity in Mumbai" (2026-09-10): https://www.reddit.com/r/oraclecloud/comments/1wcedsr/oracle_cloud_a1_flex_out_of_capacity_in_mumbai/ — Mumbai A1 capacity reports; commenters suggest retrying, a retry script, or PAYG. Not an Oracle statement.
- [C2] CodeWing, "Oracle Free ARM VPS in Mumbai: Fix Out of Capacity" (2026-11-10): https://www.codewing.app/blog/oracle-cloud-free-arm-vps-mumbai-out-of-capacity — one operator's report that Mumbai's single AD is usually full, and their claim that PAYG removes idle reclaim. The idle-reclaim thresholds they repeat match [S1]; the PAYG exemption does not appear in [S1].
- [C3] Reddit, r/oraclecloud, "My Always Free Oracle instance got idle-reclaimed" (2026-07-02): https://www.reddit.com/r/oraclecloud/comments/1ulme2e/my_always_free_oracle_instance_got_idlereclaimed/ — one report of an A1 in Mumbai reclaimed after a quiet week, boot volume still present, then out of capacity on the retry.
- [C4] `deeplabua/oci-free-keeper` README: https://github.com/deeplabua/oci-free-keeper — a community reading of the same 20% rule, plus one author's report that an idle A1 on a PAYG tenancy they watched was not reclaimed over five months. Not an Oracle statement.
