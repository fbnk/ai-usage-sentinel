# Proof of concept

## macOS observations

On macOS ARM64 with Python 3.13 and Codex CLI 0.178.0, authenticated stdio RPC returned short (300 minute) and long (10080 minute) usage windows matching the account UI at the initial observation. Credit balance was consistent with UI rounding. A reset-credit record exposed a type, status, grant and expiry timestamps; its description indicated a full short/long-window reset. No reset was invoked.

A fresh-process polling test completed 30 of 30 requests, scheduled 60 seconds apart, with zero observed errors. Elapsed time was 1740.6 seconds (first request immediate, last at minute 29). Response times: minimum 0.537 s, mean 0.994 s, maximum 2.367 s. Child CPU time totaled 3.835 s; cumulative child peak RSS reported by macOS was 81.72 MiB.

## Linux validation

Tested collector commit `6b69fa0a6397f040109bd6bc2e703266c10fea66` on Ubuntu Server 24.04, x86-64, Python 3.12.3, Codex CLI 0.178.0, systemd 255, Intel Celeron J4105 (four cores), 8 GiB nominal RAM. All 21 offline tests passed locally; the CI matrix passed on Ubuntu and macOS with Python 3.11 and 3.13. Package installation, live refresh, unit verification, start/stop and restart succeeded. A synthetic noisy-child regression and before/after process inspection found no remaining test processes.

### Overnight observation (2026-12-17/18)

| Metric | Observed |
| --- | ---: |
| Duration | 12 h |
| Poll interval | 60 s |
| Completed polls | 720 |
| Successful polls | 720 |
| Errors | 0 |
| Response time min / mean / max | 1.080 / 1.302 / 4.433 s |
| Service CPU time | 409.453 s |
| Mean CPU, one core | 0.95% |
| Service memory peak | 62.0 MiB |
| Swap peak | 0 bytes |
| Remaining Codex processes after stop | 0 |

The service used a temporary 12-hour runtime limit and disabled automatic restarts. It stopped as expected with systemd result `timeout`; this was not a polling failure. The cached snapshot subsequently became stale as intended. Temporary settings and user lingering were removed, leaving the service inactive and disabled. Displayed credit balance and reset-credit count were unchanged; usage windows changed during ordinary account use. No reset was invoked.

## Limitations

Single account; not a controlled consumption experiment. Rounded percentages and displayed balances cannot prove zero monitoring impact. macOS RSS and Linux service memory are different metrics. Authentication renewal, multi-day stability and real provider rate-limit failures remain unverified. Synthetic RPC errors and process checks do not cover every failure mode. The controlled Linux test used an existing non-root account with privileged supplementary groups; a dedicated unprivileged account is preferable for continuous deployment. Codex-owned log contents were not audited. App Server compatibility and polling tolerance are not guaranteed. Other plans and providers are untested. No Stream Deck integration has been validated.

Keep real account data outside Git. These observations support an experimental alpha, subject to release review, not a production reliability guarantee.

## Final release candidate validation

Commit `3c39f3194e8cd35f02126fcafd3e94f2d7cc7872`: 25 offline tests passed on Ubuntu Server 24.04 / Python 3.12.3, including process-group cleanup, deeply nested JSON rejection and state consistency. Both CI workflows passed all four matrix jobs. A five-minute systemd smoke test completed six successful polls, zero errors, mean response 1.416 s, peak memory 61.3 MiB and no remaining Codex processes after stop. The service remained disabled. Gitleaks 8.30.1 reported no leaks across 18 locally reachable commits before final documentation changes. This scan does not guarantee absence of sensitive data.
