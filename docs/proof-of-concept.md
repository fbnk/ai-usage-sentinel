# Proof of concept

## Observed results

On macOS ARM64 with Python 3.13 and Codex CLI 0.178.0, authenticated stdio RPC returned short (300 minute) and long (10080 minute) usage windows matching the account UI at the initial observation. Credit balance was consistent with UI rounding. A reset-credit record exposed a type, status, grant and expiry timestamps; its description indicated a full short/long-window reset. No reset was invoked.

A fresh-process polling test completed 30 of 30 requests, scheduled 60 seconds apart, with zero observed errors. Elapsed time was 1740.6 seconds (first request immediate, last at minute 29). Response times: minimum 0.537 s, mean 0.994 s, maximum 2.367 s. Child CPU time totaled 3.835 s; cumulative child peak RSS reported by macOS was 81.72 MiB. A usage change was observed during normal interactive use; subsequent displayed usage and credit balances remained stable.

## Limitations

Single account and platform; not a controlled consumption experiment. Rounded percentages cannot prove zero monitoring impact. RSS is not continuous or total system memory. No Linux benchmark, authentication renewal, long-duration run, forced failure/backoff or independent orphan-process check yet. Reset timestamps may vary slightly. App Server compatibility and polling tolerance are not guaranteed. Other plans and providers are untested.

Next: offline tests, Linux deployment and a 24-hour observation including failure recovery and authentication behavior. Keep all real account data outside Git.
