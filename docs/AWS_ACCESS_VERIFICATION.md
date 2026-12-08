---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AWS access verification

Verdict: **BLOCKED**

Checked 8 December 2026, 4:03 PM Asia/Dhaka, on DESKTOP-DOVVO71. The AWS CLI is installed and the default profile has an expired console login for account `467616190722`, role `AccountFullAccessRole`. The refresh token is expired, so the caller identity, instance, and security group were not read. No security-group rule was added. There is no rule id. The API image digest was not read.

The approved change, not applied: inbound TCP 22 on `sg-000bf9b26e4da03b1` in `ap-southeast-2`, source prefix list `com.amazonaws.ap-southeast-2.ec2-instance-connect` only. Not `0.0.0.0/0` or `::/0`. No other rule, IAM, instance, disk, env, or container change.

## What was found

| Check | Result |
| --- | --- |
| AWS CLI | Already installed: `aws-cli/2.43.3`, Python 3.14.10, Windows exe AMD64, `C:\Program Files\Amazon\AWSCLIV2\aws.exe`. Not installed or upgraded this session. |
| Profile | `C:\Users\User\.aws\config`, profile `[default]`, region `ap-southeast-2`, output `json`. `login_session` is assumed role `AccountFullAccessRole` in account `467616190722`. |
| Credentials file | No `C:\Users\User\.aws\credentials`. No `AWS_*` environment variables. No `C:\Users\User\.aws\sso` cache. |
| Login cache | One file under `C:\Users\User\.aws\login\cache\`. Access token `expiresAt` `2026-12-06T00:43:34Z` (6:43 AM Asia/Dhaka). ID token issued `2026-12-05T22:36:51Z` and expired `2026-12-05T22:51:51Z` (4:51 AM Asia/Dhaka on 6 December). |
| `aws sts get-caller-identity --region ap-southeast-2` | Exit 255 at 4:03 PM Asia/Dhaka. CLI message: `Your session has expired. Please reauthenticate using 'aws login'.` Refresh `POST https://ap-southeast-2.signin.aws.amazon.com/v1/token` returned HTTP 401 `TOKEN_EXPIRED` (`The refresh token has expired.`). `CreateOAuth2Token` returned `AccessDeniedException`. |
| Session Manager plugin | Not on PATH. SSM was not started. |
| SSH key paths | `C:\Users\User\.ssh\orderfit-sydney-ed25519`, `C:\Users\User\.ssh\orderfit-sydney-ed25519.pub`, `C:\Users\User\.ssh\orderfit-sydney.pem` (1652 bytes, not used), `C:\Users\User\.ssh\cerebloom_rsa`, `C:\Users\User\.ssh\cerebloom_rsa.pub`, `C:\Users\User\.ssh\orderfit_oracle`, `C:\Users\User\.ssh\orderfit_oracle.pub`, `C:\Users\User\.ssh\known_hosts`, `C:\Users\User\.ssh\known_hosts.old`. |
| TCP `54.206.191.253:22` | Timed out after 8 seconds from this PC. No `/32` was added. |
| Public API | `GET https://54.206.191.253.sslip.io/health` HTTP 200 `{"status":"ok"}`. `GET /ready` HTTP 200 `{"status":"ready"}`. Both at 4:03 PM Asia/Dhaka. Headers: `server: uvicorn`, `via: 1.1 Caddy`. |
| Host inspection | Not done. Named targets remain `i-03d3a54237b893c02`, `sg-000bf9b26e4da03b1`, EIP `54.206.191.253`, user `ubuntu`, `/opt/orderfit`, `orderfit-api-1`, and `orderfit-caddy-1`. Image digest, compose, Caddy, trusted proxy, AppLink env names, `df`, and `free` were not read. |

## Why login was not started

The default profile does not currently work. Automatic refresh was attempted and AWS rejected the refresh token, so sign-in needs the account owner in a browser on this PC. This session did not run `aws login` or `aws login --remote`.

Run this in PowerShell on DESKTOP-DOVVO71:

```powershell
aws login --region ap-southeast-2
aws sts get-caller-identity --region ap-southeast-2
```

Do not paste an authorization code, access key, or token into chat. After that identity succeeds, the only approved security-group change is inbound TCP 22 on `sg-000bf9b26e4da03b1` from prefix list `com.amazonaws.ap-southeast-2.ec2-instance-connect`. If that prefix-list rule already exists, reuse its rule id. Direct SSH from this PC does not match that prefix list. Do not add this PC's public IP unless that `/32` is approved separately.

`C:\Users\User\.ssh\orderfit-sydney.pem` is a single-line private key file. Do not print it to inspect the header. It was not used and was not copied into this repository.

## Rollback

No AMI, snapshot, volume, security-group rule, or container change was made. The running image digest is unknown, so a container rollback target cannot be named. Public `/health` and `/ready` returning 200 does not identify the image.

## What was not done

No IAM change, no security group change, no SSH from `0.0.0.0/0` or `::/0`, no Instance Connect key push, no SSM session, no container restart, no deploy, no migration, no database write, no env change, and no live AppLink, SMS, OTP, or charge. The AWS plan was not changed.
