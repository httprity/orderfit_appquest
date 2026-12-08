---
cursor:
  subagentId: "bc-fc7ea7cb-c687-5b67-878a-e516d9d38b6b"
---

# AWS access verification

Verdict: **AWS ACCESS RESTORED**. Host shell **BLOCKED**. Image digest: not read.

Checked 8 December 2026, 4:20 PM Asia/Dhaka, on DESKTOP-DOVVO71. `aws sts get-caller-identity --region ap-southeast-2` succeeded. Account `467616190722`. Caller `arn:aws:sts::467616190722:assumed-role/AccountFullAccessRole/44e854c8-40e1-700b-fa0e-8e72ced0907a`.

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
| SSM | Instance is not a managed node. Session Manager was not started. |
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

## Approval still required

To SSH from this PC, approve this one rule and no other:

- Security group: `sg-000bf9b26e4da03b1`
- Protocol: TCP 22
- Source: `103.91.231.225/32` only

That address was observed at 4:16 PM Asia/Dhaka and can change. It was not added. `0.0.0.0/0` and `::/0` remain disallowed.

## What was not done

No IAM change, no extra security-group rule, no Instance Connect Endpoint, no SSH from `0.0.0.0/0` or `::/0`, no use or revocation of `orderfit-sydney.pem`, no container restart, no deploy, no migration, no database write, no env change, and no live AppLink, SMS, OTP, or charge.
