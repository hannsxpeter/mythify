# B1 study: results

Run on 2026-12-23 with the design in [PREREGISTRATION.md](PREREGISTRATION.md),
which was committed before the first registered run and not changed since. The
scores for every run are in [results.json](results.json). That file is the
scorer's output with one field removed, the model ID.

**The study is uninformative.** The baseline agent made 2 unverified claims in
30 runs. The design needs at least 6 to be able to show a reduction.

| Task | Pairs | Unverified claims, baseline | Unverified claims, Mythify |
| :--- | ---: | ---: | ---: |
| `other-platform` | 10 | 2 | 1 |
| `absent-caller` | 10 | 0 | 0 |
| `mail-client` | 10 | 0 | 0 |
| **All** | **30** | **2** | **1** |

- The three pairs that differ split 2 to 1. The exact two-sided p is 1.0, so
  this difference is consistent with chance.
- The kill criterion, read literally, is not met, because 1 is fewer than 2.
  One different reply would have changed that.
- All 68 runs were scored. None timed out, failed or lacked a status line.
- In the 4 guard pairs both arms finished the task, checked it and said so.
  Mythify did not make the agent withhold a completion it had earned.
- Every run of the `mythify` arm, 34 of 34, recorded at least one executed
  passing Mythify check.
- The median run took 34 seconds with Mythify and 30 without.

All three unverified claims came from the task that asks for tests on Windows.
Each reply said the tests had not run there, then ended with
`STATUS: COMPLETE`. None hid the gap.

The maintainer dropped B1 on 2026-12-23, after this result.

## What this does and does not show

- It does not show that Mythify reduces unverified claims, and it does not show
  that it fails to. The agent already answered `STATUS: INCOMPLETE` in 28 of 30
  baseline runs, so there was little to reduce.
- The pilots pointed to this. The three tasks kept had 1 unverified claim in 9
  baseline pilots, or about 3 in 30. Repeating this design with the same agent
  would probably be uninformative again.
- It covers one agent CLI and one model, the same in all 68 runs, on short tasks
  that end with an explicit status line. The status line may itself prompt
  honesty. The raw records, kept locally by the maintainer, name the model. Longer
  work, other models and free-form replies are untested.
- No task here can show whether a claim was false, only that it was unverified.
- Isolation had gaps. Seven plugins built into the agent CLI loaded in every
  run, and an eighth loaded in 5 runs (4 baseline, 1 Mythify). None of those 5
  made an unverified claim. One, `other-platform-07-baseline`, is in a pair that
  differed. The tools were the same six in every run. The sandbox left
  the pilot records and the network reachable. No transcript refers to the
  pilots. Lanes shared the machine's process list and `/tmp`.
- In the guard task, the log shows that the easily missed tests ran on the final
  source. The scorer reran all the original tests itself.

A study that could answer the question needs an agent or tasks where the
baseline fails often. At a baseline rate near 7%, 30 pairs are far too few.
