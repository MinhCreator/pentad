# Game Hub frame summary

The existing Game Hub command, `python3 helpers/pentad_game_stats.py frames SINCE`, still selects MangoHud logs, handles expiry, and emits the same JSON (`fps`, `low1`, `samples`, or `{}`). For at least **1 MiB** of eligible logs, it can use an adjacent, release-built `pentad-frame-stats` to parse CSV rows and select the 99th-percentile frame time in place. It does not record anything, start a daemon or change game frame rates.

The internal `--summary-v1 FD…` protocol accepts only already-open read-only regular file descriptors from the Python caller. It returns one line: `1 sample_count sequential_sum compensated_sum p99_ms`. Python rounds as before; if the sums would give different FPS, it uses the original reader on that interpreter. Files with noncanonical input (e.g. Unicode numeric fields), lines over 64 KiB, more than 64 inputs or more than 8,388,608 samples use the existing Python path. The native process has a 15-second timeout; Python continues to work without cargo, the binary or `/proc/self/fd`. No crates beyond the Rust standard library.

## Reproduce

From the repository root, save the **pre-change** `tools/pentad_game_stats.py` as `before.py` (e.g., with `git show` at that revision). Build and compare both CLIs:

```sh
cargo build --offline --locked --release --manifest-path native/pentad-frame-stats/Cargo.toml
python3 native/pentad-frame-stats/bench.py before.py native/pentad-frame-stats/target/release/pentad-frame-stats --samples 600000 --runs 7
```

One Linux x86-64 container, CPython 3.12.16, rustc 1.85.1, two deterministic synthetic MangoHud CSVs; elapsed time includes Python startup and the native subprocess. Order alternates; the harness checks every output. Peak RSS is summed across the whole fresh process group every 3 ms, then the median peak is reported (shared pages may count twice). Warm runs pre-read the files. Cold-hint runs use `POSIX_FADV_DONTNEED`; this is not a guaranteed cold disk or a hardware game run.

| Samples / CSV size | Runs per condition | Median wall time, warm (before → after) | Median wall time, cold hint | Median peak RSS, warm |
| --- | ---: | --- | --- | --- |
| 50,000 / 1.50 MiB | 5 | 97.7 → 65.1 ms | 96.4 → 79.7 ms | 14.7 → 11.4 MiB |
| 600,000 / 18.67 MiB | 7 | 744.5 → 186.4 ms | 723.3 → 196.6 ms | 71.8 → 15.6 MiB |

For the larger fixture all runs report 93 FPS, 41 FPS 1% low, 600,000 samples. Short logs stay entirely in Python: the extra process is not worthwhile there.
