# Endpoint Coverage Ledger

Join fictional inventory and agent-heartbeat feeds as of a chosen minute.
Produce evidence-backed coverage findings, category rollout counts, and a
fixed historical trend. Python 3.11+, no package dependencies.

```sh
python ledger.py inventory.json health.json --at 36 --bucket 15
python ledger.py inventory.json health.json --at 36 --gate
python -m unittest -v
```

At minute 36, the demo reports one stale configuration, one offline endpoint,
one asset still in onboarding grace, and one heartbeat lacking inventory.
At minute 50, the server's later heartbeat satisfies its required version.
A missed gate exits 1; malformed or ambiguous input exits 2. Latest records
are selected independently at each cutoff, so future snapshots cannot leak
backward. Re-enrollment ignores older heartbeats, grace applies only when
no post-enrollment record is available, and heartbeat age wins over config
version once it is too old. Age exactly equal to the heartbeat limit is
accepted; enrollment grace ends at its deadline.

Coverage ratio divides covered assets by covered + offline + stale config.
In-grace, inactive, and unknown-inventory assets remain counted by category
but are excluded from the denominator. When the denominator is zero, ratio
is null. Feed minutes are synthetic and use an explicitly shared clock.
Schema validation rejects ambiguous same-asset/same-minute records. The
sample recomputes each bucket from the full batch; production should index
large feeds, model ingestion delays/clock skew, and authenticate sources.

No agents are installed or contacted; the CLI never acts on a device.
AI-assisted portfolio starter with synthetic data and local integration tests.

## Hosted verification

[Passing GitHub Actions run](https://github.com/KALAISELVISENTHILKUMAR/endpoint-coverage-ledger/actions/runs/49464526417): eight tests exercise both CLI entry points. The gate accepts a fresh, compliant heartbeat, blocks stale configuration or an expired heartbeat, and rejects ambiguous records without a verdict. Tests also cover a fresh update clearing a failed version check and streaming results before input closes.

GitHub runs the checks on changes to trusted `main` or manual dispatch. It does not ingest endpoint data, install agents, or run an always-on monitoring service. Do not commit real endpoint telemetry to this public repository.

## Live local monitor

Start in the foreground, then paste a JSONL message from `live-demo.jsonl`
followed by Enter. Repeat with the next line to see the next update before EOF.
On most POSIX terminals Ctrl+D closes the input stream; Ctrl+C interrupts the
process without saving state. Reproducible batch-fed live session:

```sh
python live.py < live-demo.jsonl
python -m unittest -v
```

New inventory or health reports advance the current cutoff to the latest seen event minute; late evidence is allowed without rewinding. A tick advances time explicitly so stale heartbeats can appear even with no new health record. Output contains source evidence IDs and category rollout metrics.

Input is limited to complete lines of at most 32 KiB, with a bounded number
of accepted records per session. Invalid records produce a structured
`rejected` result without committing the proposed state; exit 2 indicates at
least one rejection. Valid reports, including policy findings, are evidence for
operator review and are not incident or access-management actions.

**Interview tradeoff:** This bounded recompute is transparent but does not model active collection or automatic wall-clock expiry. A producer or operator must send ticks. The earliest aggregate timing is limited by input-quality and receipt order; there is no production enforcement.

AI-assisted implementation, verified locally with an active subprocess and
synthetic inputs only; no cloud or production deployment.
