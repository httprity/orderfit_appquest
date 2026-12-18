---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AWS access verification

Verdict: **SSM ACCESS VERIFIED**. Direct SSH from this PC was not retried.

Browser EC2 Instance Connect still works and prefix-list rule `sgr-0396b1d0acb8817aa` was left in place. At 4:55 PM Asia/Dhaka the instance registered with Session Manager. A non-interactive `aws ssm start-session` then read the host without a deploy, restart, migration, or AppLink call.

At about 4:43 PM Asia/Dhaka on 8 December 2026, browser EC2 Instance Connect logged in to `i-03d3a54237b893c02` as `ubuntu`. That path uses prefix-list rule `sgr-0396b1d0acb8817aa` (`13.239.158.0/29`), which is still in place. This PC's OpenSSH client still cannot open port 22, and the three temporary `/32` rules from 4:29 PM remain removed. No IAM change was made.

AppLink development does not wait on Session Manager. Subscription verification on this branch stays as committed in `0b589f5`. The running API digest is now known. Do not apply migration `0037`, restart containers, or call live AppLink until a new database snapshot exists.

At 4:29 PM Asia/Dhaka three temporary `/32` rules were added on `sg-000bf9b26e4da03b1`. Direct SSH to `54.206.191.253` port 22 timed out. All three rules were removed by 4:34 PM and confirmed gone. See "Temporary /32 rules" below.

Rechecked 8 December 2026, 4:24 PM Asia/Dhaka, on DESKTOP-DOVVO71. The approved source `103.91.231.225` is not this PC's current public IPv4. Three reads in that minute:

| Source | Address |
| --- | --- |
| `https://checkip.amazonaws.com` | `103.91.231.229` |
| `https://api.ipify.org` | `103.91.231.228` |
| `https://ifconfig.me/ip` | `103.91.231.230` |

The first read, and the new address to report, is `103.91.231.229`. The next two reads were different, so the egress address is not stable. No rule was added for `103.91.231.229`, `103.91.231.228`, `103.91.231.230`, or any other address. `sgr-0396b1d0acb8817aa` and every other rule were left unchanged. No ephemeral key was generated, SSH was not attempted, and the host was not inspected.

CLI access from the earlier check is unchanged. Checked 8 December 2026, 4:20 PM Asia/Dhaka. `aws sts get-caller-identity --region ap-southeast-2` succeeded. Account `467616190722`. Caller `arn:aws:sts::467616190722:assumed-role/AccountFullAccessRole/44e854c8-40e1-700b-fa0e-8e72ced0907a`. Identity was confirmed again at 4:24 PM Asia/Dhaka.

Approved rule, added this session: inbound TCP 22 on `sg-000bf9b26e4da03b1` from prefix list `com.amazonaws.ap-southeast-2.ec2-instance-connect` (`pl-0e1bc5673b8a57acc`, entry `13.239.158.0/29`). Rule id **`sgr-0396b1d0acb8817aa`**. Not `0.0.0.0/0` or `::/0`. No other security-group or IAM change.

This PC's public address was `103.91.231.225`. That address is not in the prefix list and is not the existing deploy rule. Direct SSH needs an approved `/32` for `103.91.231.225` only. It was not added.

## Identity and instance

| Check | Result |
| --- | --- |
| AWS CLI | Already installed: `aws-cli/2.43.3` at `C:\Program Files\Amazon\AWSCLIV2\aws.exe`. Not upgraded. |
| Caller | Account `467616190722`, role `AccountFullAccessRole`. Exit 0 at 4:16 PM Asia/Dhaka. |
| Instance | `i-03d3a54237b893c02`, running, `t4g.small`, `ap-southeast-2a`, public `54.206.191.253`, private `172.31.10.6`, subnet `subnet-08852043122d9edbe`, VPC `vpc-09722f48998acab69`. Launched `2026-12-05T22:54:49Z` (4:54 AM Asia/Dhaka on 6 December). Key name on the instance: `orderfit-sydney`. No IAM instance profile. |
| EIP | `54.206.191.253` is associated (`eipalloc-0652ba54aec6cd205`, `eipassoc-044b33921fd22d74c`). |
| Volume | `vol-01e68bb7489978e03`, 30 GiB `gp3`, encrypted, `/dev/sda1`, delete on termination. No snapshots owned by this account for that volume. No AMIs owned by this account in `ap-southeast-2`. |
| Key pairs in the account | None. `describe-key-pairs` for `orderfit-sydney` returned `InvalidKeyPair.NotFound`. The name remains only as the instance launch attribute. |
| SSM | Not a managed node at 4:20 PM. Online since 4:55 PM. See Session Manager. |
| Instance Connect Endpoint | None in `ap-southeast-2`. |

## Security group `sg-000bf9b26e4da03b1` (`orderfit-sydney-api`)

Port 22 after the change:

| Rule id | Source | Description |
| --- | --- | --- |
| `sgr-0396b1d0acb8817aa` | prefix list `pl-0e1bc5673b8a57acc` (`13.239.158.0/29`) | `ec2-instance-connect` (added this session) |
| `sgr-0964b553b1333d1a5` | `103.200.92.102/32` | `deploy-ssh` (unchanged) |

Other rules were not modified: TCP 80 and TCP 443 from `0.0.0.0/0`, and the existing egress rule.

The new prefix list is the EC2 console Instance Connect service range. It does not allow SSH from this PC. `aws ec2-instance-connect ssh --connection-type eice` cannot work until an endpoint exists. Creating an endpoint would be a new resource and was not done.

## Instance Connect test

At 4:19 PM Asia/Dhaka a one-time ed25519 key was generated in a temp directory, pushed, and then the temp directory was deleted. Private key material was not printed.

`aws ec2-instance-connect send-ssh-public-key` for instance `i-03d3a54237b893c02`, AZ `ap-southeast-2a`, OS user `ubuntu` returned `Success: true` (request `eda4337c-1e3f-49c4-a2a7-eb8abc35a650`).

SSH from this PC to `ubuntu@54.206.191.253` with that temporary key, `BatchMode`, and an 8 second connect timeout: `Connection timed out` (exit 255). The pushed key expires after 60 seconds. It was not left on disk.

## Public API

At 4:20 PM Asia/Dhaka, `GET https://54.206.191.253.sslip.io/health` returned HTTP 200 `{"status":"ok"}` and `GET /ready` returned HTTP 200 `{"status":"ready"}`. `server: uvicorn`, `via: 1.1 Caddy`. That does not identify the image.

Host read-only checks were not run: image digest, `docker ps`, deployed version, compose, Caddyfile, trusted proxy, AppLink env names, `df`, and `free`.

## Rollback

No AMI, EBS snapshot, container restart, deploy, or migration was performed. There is no account-owned AMI and no snapshot of `vol-01e68bb7489978e03`, so an AWS disk rollback target does not exist yet. The running image digest is unknown, so a container rollback target cannot be named. The new security-group rule can be removed later by deleting `sgr-0396b1d0acb8817aa` only. It was left in place because it is the approved rule.

## Exposed key and rotation

`C:\Users\User\.ssh\orderfit-sydney.pem` was not printed and was not used for SSH. Metadata only:

| Fact | Value |
| --- | --- |
| Size | 1652 bytes |
| Newlines | 0. It is one line, so printing the file prints the private key. |
| Banner | Unencrypted PKCS#1 (`BEGIN RSA PRIVATE KEY`). Not OpenSSH format and not an encrypted banner. |
| Times | Created 6 December 2026, 4:47:39 AM Asia/Dhaka. Last write 4:47:44 AM Asia/Dhaka. |
| ACL | `DESKTOP-DOVVO71\User:(R)` only. |
| Agent | No ssh-agent is running. |
| Git | The file is not in the repository. The path is named only in this document. |
| EC2 | The account has no key pairs. The instance launch name `orderfit-sydney` no longer exists as a key pair. |

A previous session printed this file because it is one line. Treat the key as exposed. Do not revoke it until a replacement has logged in successfully.

Rotation procedure, not performed:

1. Keep `orderfit-sydney.pem` in place and do not delete it, and do not remove its public key from the instance, until step 5 succeeds.
2. From an already allowed SSH path, generate a new ed25519 key at a new path, for example `C:\Users\User\.ssh\orderfit-sydney-2026-12.ed25519`. Do not print the private file. Do not use `Get-Content`, `type`, or `ssh-keygen -y` on `orderfit-sydney.pem`.
3. Append only the new `.pub` line to `/home/ubuntu/.ssh/authorized_keys` on `i-03d3a54237b893c02`.
4. Test `ssh -i` with the new private key from a source the security group already allows. A successful login is the test.
5. After that login works, remove the old public key from `authorized_keys` and from any deploy script that uses it. Only then stop using `orderfit-sydney.pem` and delete the local file without printing it.
6. Do not create a replacement EC2 key pair for the running instance as the rotation itself. EC2 key pairs are applied at launch, and this account currently has none. Replacing `authorized_keys` is what locks out the exposed key.

`C:\Users\User\.ssh\orderfit-sydney-ed25519` is a different key (SHA256 `ZdrQukwmglJ9Z6wx/RAdrgtzCm1sTNxXCpx56Eo+HnY`). It was not proven to be installed on the instance, so it is not yet the tested replacement.

The browser login was not used to rotate keys. `orderfit-sydney.pem` was not read or revoked.

## Temporary /32 rules

Added at 4:29 PM Asia/Dhaka, inbound TCP 22 only, then removed:

| Rule id | Source | Removed |
| --- | --- | --- |
| `sgr-025f9f5a0fdd6df80` | `103.91.231.228/32` | Yes. `DescribeSecurityGroupRules` returns `InvalidSecurityGroupRuleId.NotFound`. |
| `sgr-0421eda9f89e54f8e` | `103.91.231.229/32` | Yes. Same `NotFound` result. |
| `sgr-08aeb7047c7ff0283` | `103.91.231.230/32` | Yes. Same `NotFound` result. |

`revoke-security-group-ingress` returned `Return: true` for all three. A following list of port 22 ingress rules contained only `sgr-0396b1d0acb8817aa` (prefix list `pl-0e1bc5673b8a57acc`) and the pre-existing `sgr-0964b553b1333d1a5` (`103.200.92.102/32`). No `0.0.0.0/0` or `::/0` rule was added.

At 4:31 PM `https://checkip.amazonaws.com` reported `103.91.231.230`, which was one of the three rules then in force. TCP to `54.206.191.253:22` still timed out after 20 seconds, and again during SSH. The subnet NACL `acl-092a6a22ed2ec7706` allows all inbound traffic on rule 100, so the NACL is not the drop. The host firewall was not readable. The SSH packets may also have left this PC from an address other than the HTTPS check-IP.

Console host key fingerprints, recorded from cloud-init before any accept:

| Type | SHA256 |
| --- | --- |
| ECDSA | `SHA256:v7zNRmw4D5Mkh1IFHlr3Hk1pP6L5W/TsuQYD9B3YjfA` |
| ED25519 | `SHA256:FTrh6UgsewcTFbO4TpLCkSwJC39/WIdbZ6jN1E+4dtc` |
| RSA | `SHA256:I2tdg6ruKJHLTaTYQX320F3CcYKElycw3XdWfwWtnw4` |

`ssh-keyscan` got no key. SSH used `StrictHostKeyChecking=yes` and did not accept a host key. An ephemeral ed25519 key was created in a temp directory, `send-ssh-public-key` for `ubuntu` returned `Success: true` (request `acab5d29-0abb-4768-b0f9-71ba45e29a24`), and the temp directory was deleted. `C:\Users\User\.ssh\orderfit-sydney.pem` was not read or used.

## Public API at 4:34 PM

`GET https://54.206.191.253.sslip.io/health` returned HTTP 200 `{"status":"ok"}`. `GET /ready` returned HTTP 200 `{"status":"ready"}`. `server: uvicorn`, `via: 1.1 Caddy`. That does not identify the image. Digest, source version, containers, compose, Caddy, trusted proxy, AppLink env names, disk, and RAM were not read.

## Rollback

No AMI and no snapshot of `vol-01e68bb7489978e03` were found earlier, and none were created. There is still no disk or container rollback target that this session could name.

## Safe host inspection

Paste this in the browser Instance Connect shell as `ubuntu`. It prints names and digests only. It does not restart, deploy, migrate, or call AppLink. Do not add `echo` of a value, and do not run `env` or `docker exec ... env`.

```bash
set +e
if docker info >/dev/null 2>&1; then D=docker; else D="sudo -n docker"; fi
echo "DOCKER $D"
$D ps -a --format '{{.Names}}|{{.Image}}|{{.Status}}|{{.Ports}}'
for c in orderfit-api-1 orderfit-caddy-1; do
  echo "=== $c ==="
  $D inspect --format 'Status={{.State.Status}} Started={{.State.StartedAt}} Image={{.Image}}' "$c"
  img=$($D inspect --format '{{.Image}}' "$c")
  $D image inspect "$img" --format 'Id={{.Id}} Created={{.Created}} Tags={{json .RepoTags}} Digests={{json .RepoDigests}}'
  $D inspect --format '{{json .Config.Labels}}' "$c"
  $D inspect --format 'Entrypoint={{json .Config.Entrypoint}} Cmd={{json .Config.Cmd}}' "$c"
done
echo "=== IMAGES ==="
$D images --digests --format '{{.Repository}}|{{.Tag}}|{{.Digest}}|{{.ID}}|{{.CreatedSince}}'
echo "=== DF ==="
df -h
echo "=== FREE ==="
free -h
echo "=== ENV NAMES ==="
$D exec orderfit-api-1 python -c 'import os
keys=sorted(os.environ)
print("APPLINK")
for k in keys:
    if "APPLINK" in k.upper():
        print(k)
print("RELATED")
for k in keys:
    ku=k.upper()
    if ku.startswith("ORDERFIT_") or "PROXY" in ku or "FORWARDED" in ku or k in {"PORT","RENDER","DATABASE_URL"}:
        print(k+"=set")
print("MIGRATION_URL_ABSENT", "ORDERFIT_MOBILE_MIGRATION_URL" not in keys)
'
python3 - << "PY"
import pathlib, re
root = pathlib.Path("/opt/orderfit")
print("=== FILES ===")
for p in sorted(root.rglob("*")):
    if not p.is_file() or ".git" in p.parts:
        continue
    rel = str(p.relative_to(root))
    interesting = any(x in rel.lower() for x in (".env", "compose", "caddy", "dockerfile")) or p.suffix.lower() in {".yml", ".yaml"}
    if not interesting:
        continue
    print(f"FILE {rel} {p.stat().st_size}")
    if p.name.lower().startswith(".env") or "secret" in p.name.lower():
        print("SKIP_VALUES")
        continue
    for line in p.read_text(errors="replace").splitlines():
        low = line.lower()
        if any(k in low for k in ("password", "secret", "token", "api_key", "private")):
            m = re.match(r"\s*-?\s*([A-Za-z0-9_]+)", line.strip())
            print("SECRET_KEY " + (m.group(1) if m else "unnamed"))
            continue
        m = re.match(r"\s*-?\s*([A-Z][A-Z0-9_]+)\s*=", line)
        if m:
            print("ENVKEY " + m.group(1))
            continue
        if any(k in low for k in ("image:", "container_name:", "trusted_proxies", "reverse_proxy", "forwarded")) or line.strip().endswith(":"):
            print(line.rstrip()[:240])
PY
```

Record the API `Digests` line. That is the rollback target for the running container. `GET https://54.206.191.253.sslip.io/health` and `/ready` can be repeated from the laptop. They do not name the image. `ORDERFIT_MOBILE_MIGRATION_URL` must be absent on `orderfit-api-1`.

## Session Manager

Verified 8 December 2026, 4:55 PM Asia/Dhaka. Identity was account `467616190722`, role `AccountFullAccessRole`.

| Item | Evidence |
| --- | --- |
| Role | `arn:aws:iam::467616190722:role/orderfit-sydney-ssm`. Trust is `ec2.amazonaws.com` only. Attached policy is only `AmazonSSMManagedInstanceCore`. No inline policies. |
| Instance profile | `arn:aws:iam::467616190722:instance-profile/orderfit-sydney-ssm`, association `iip-assoc-0f8c2805152054cb6`, state `associated`. |
| Node | `i-03d3a54237b893c02` ping `Online` at 4:55 PM Asia/Dhaka. Agent `3.3.4793.0`. Ubuntu 24.04. Private IP `172.31.10.6`. The agent was already installed. No browser command was required. |
| Windows plugin | `C:\Program Files\Amazon\SessionManagerPlugin\bin\session-manager-plugin.exe`, version `1.2.896.0`. |
| Session | `aws ssm start-session --document-name AWS-StartNonInteractiveCommand` exited 0 as `ssm-user` with `sudo -n`. |

No VPC endpoint, extra instance, or access key was created. Port 22 ingress is still only `sgr-0396b1d0acb8817aa` and `sgr-0964b553b1333d1a5`.

Reconnect:

```powershell
aws ssm start-session --region ap-southeast-2 --target i-03d3a54237b893c02
```

## Host inspection

Read at about 4:57 PM Asia/Dhaka. No container was restarted.

| Item | Value |
| --- | --- |
| API image | `orderfit-mobile-api:sydney` |
| API digest | `sha256:51332a8f1db4cd955b7c0834c2ff4bc022e0648ef169b6d894a935f41f3fa82e` |
| API created | `2026-12-05T23:04:09Z` (5:04 AM Asia/Dhaka on 6 December) |
| API started | `2026-12-06T08:18:31Z` (2:18 PM Asia/Dhaka). Status running, `8000/tcp`. |
| API command | `uvicorn orderfit_mobile.api.main:app --host 0.0.0.0 --port 8000 --workers 1 --proxy-headers --forwarded-allow-ips 172.28.0.10` |
| Package version | `orderfit-mobile` and `orderfit_mobile` are not installed distributions. The deployed version is the image tag and digest above. |
| Caddy | `caddy:2-alpine`, digest `sha256:003a97808e781aa9f7e75cc2f43d34d461099031faf5e20faefb9f61126836f0`, image version `v2.11.9`, up since `2026-12-05T23:05:29Z`. Ports 80 and 443. |
| Caddy site | `54.206.191.253.sslip.io` reverse-proxies to `172.28.0.11:8000` and sets `X-Forwarded-For` and `X-Real-IP`. The Caddyfile has no `trusted_proxies` line. Uvicorn trusts only `172.28.0.10`. |
| Compose | `/opt/orderfit/compose.yaml`, 1282 bytes. Services `api` (`orderfit-mobile-api:sydney`) and `caddy` (`caddy:2-alpine`) on network `edge`. |
| Disk | `/` 29G, 5.4G used, 23G free, 20%. |
| RAM | 1.8 GiB total, 602 MiB used, 1.2 GiB available. Swap 2.0 GiB, almost unused. |
| Health | `GET /health` 200 `{"status":"ok"}`. `GET /ready` 200 `{"status":"ready"}` at 4:57 PM Asia/Dhaka. |

AppLink names set on `orderfit-api-1`, values not printed: `APPLINK_ALLOWED_SOURCE_IPS`, `APPLINK_APP_ID`, `APPLINK_CAAS_BALANCE_URL`, `APPLINK_CAAS_DEBIT_URL`, `APPLINK_CAAS_OTP_VERIFY_URL`, `APPLINK_CAAS_REPORT_AMOUNT_BDT`, `APPLINK_CA_BUNDLE_PATH`, `APPLINK_OTP_REPLAY_KEY`, `APPLINK_OTP_REQUEST_URL`, `APPLINK_OTP_VERIFY_URL`, `APPLINK_PASSWORD`, `APPLINK_SMS_SEND_URL`, `APPLINK_SUBSCRIPTION_AMOUNT_BDT`, `APPLINK_SUBSCRIPTION_CHARGING_INFO_URL`, `APPLINK_SUBSCRIPTION_FREQUENCY`, `APPLINK_SUBSCRIPTION_PLAN_NAME`, `APPLINK_SUBSCRIPTION_QUERY_BASE_URL`, `APPLINK_SUBSCRIPTION_SEND_URL`, `APPLINK_USSD_SEND_URL`. Also set: `ORDERFIT_MOBILE_AI_API_KEY`, `ORDERFIT_MOBILE_AI_BASE_URL`, `ORDERFIT_MOBILE_AI_MODE`, `ORDERFIT_MOBILE_AI_MODEL`, `ORDERFIT_MOBILE_API_PORT`, `ORDERFIT_MOBILE_CORS_ORIGINS`, `ORDERFIT_MOBILE_DATABASE_NAME`, `ORDERFIT_MOBILE_DATABASE_URL`. `ORDERFIT_MOBILE_MIGRATION_URL` is absent.

Rollback: the host has only that one API image. There is still no account-owned AMI and no snapshot of `vol-01e68bb7489978e03`. A container rollback has no second local image to start.

## Exposed key revocation, not performed

`/home/ubuntu/.ssh/authorized_keys` has one line: `ssh-ed25519`, comment `user@DESKTOP-DOVVO71`. There is no `ssh-rsa` line. The exposed `C:\Users\User\.ssh\orderfit-sydney.pem` is an RSA file, so it is not the key that can log in today. Do not print it.

Leave the ed25519 line until a replacement has logged in. SSM does not use it. When rotating: add a new `.pub` line, test that login, then delete the old line. After that, delete the local RSA pem without printing it. Do not remove the ed25519 key first. Session Manager would still work, and browser Instance Connect would not.

## What was not done

The only IAM change is role `orderfit-sydney-ssm` with `AmazonSSMManagedInstanceCore`, attached to this instance. No Instance Connect Endpoint, no VPC endpoint, no access key, no SSH from `0.0.0.0/0` or `::/0`, no use or revocation of `orderfit-sydney.pem`, no container restart, no deploy, no migration, no database write, no env change, and no live AppLink, SMS, OTP, or charge. The three temporary `/32` rules do not remain.
