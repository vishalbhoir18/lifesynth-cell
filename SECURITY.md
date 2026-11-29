# Security policy

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use GitHub's
[private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/guidance-on-reporting-and-writing-information-about-vulnerabilities/privately-reporting-a-security-vulnerability)
on this repository. We aim to respond within a week.

## Design notes for people running public servers

- Run public servers with `--readonly` (or `LIFESYNTH_READONLY=1`). That disables every endpoint
  that changes the world, including snapshot upload.
- Snapshots are `.npz` files loaded with `allow_pickle=False` and validated for shape and dtype.
  Loading one cannot execute code. Uploads are capped at 64 MB.
- The server streams frames to every connected client. Put a reverse proxy with connection
  limits in front of it if you expect heavy traffic.
