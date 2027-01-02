# Evaluation results (30 December 2026)

See [dataset.md](dataset.md) for how the data was made and its limits.

## Method

1. The dataset was generated and its hashes recorded before any rule changed.
2. The original engine (commit `837c872`) was measured. The frozen baseline
   gives the same score and rules as that commit on all 240 payments.
3. Rules were changed using the published sources and the development half.
4. The rules were fixed, then the evaluation half was measured once. No rule
   was changed afterwards.

"Caught" means a scam received a warning (score 40 or more). "False alarm"
means a genuine payment did.

## Main results: evaluation half

| | Original rules | Improved rules |
|---|---:|---:|
| Scams caught | 36/60 (60.0%) | 47/60 (78.3%) |
| 95% interval | 47.4-71.4% | 66.4-86.9% |
| Weighted by police complaint mix | 57.7% | 78.7% |
| False alarms | 12/60 (20.0%) | 11/60 (18.3%) |
| 95% interval | 11.8-31.8% | 10.6-29.9% |
| Scams given the 15-second delay | 2/60 (3.3%) | 21/60 (35.0%) |
| Genuine payments given the delay | 1/60 (1.7%) | 1/60 (1.7%) |

On the development half, scams caught rose from 33/60 to 45/60 and false
alarms fell from 8/60 to 5/60. That fall was not repeated on the evaluation
half, so **no reduction in false alarms is claimed**.

The random numbers were also redrawn 200 times with the same remarks. The
improved rules caught 74.8% of scams on average (middle 95%: 63.3-85.0%),
against 50.3% (38.3-61.7%) for the original rules.

## By scam type: evaluation half

| Type | Original | Improved |
|---|---:|---:|
| Online job | 12/20 | 17/20 |
| Fake advertisement | 6/15 | 9/15 |
| Parcel or customs | 10/12 | 12/12 |
| Lottery or prize | 5/7 | 6/7 |
| Impersonation or account | 3/6 | 3/6 |

Scams with a revealing remark: 39/44 caught. Scams with a vague remark: 8/16.

## What each part adds: evaluation half, improved rules

| Rules used | Scams caught | False alarms |
|---|---:|---:|
| All rules | 47/60 | 11/60 |
| Any keyword match alone | 42/60 | 26/60 |
| No keywords | 28/60 | 8/60 |
| Without account age | 43/60 | 8/60 |
| Without first payment | 36/60 | 8/60 |
| Without unusual amount | 38/60 | 6/60 |
| Without velocity | 46/60 | 10/60 |

Combining rules matters: keywords alone would raise more than twice as many
false alarms and still catch fewer scams. The velocity rule adds little here.

## Rule changes

| Change | Reason |
|---|---|
| Accounts 31-90 days old score 10 (previously 0) | FIU-Nepal: 49% of suspicious accounts were reported within 90 days |
| New job, parcel and account-verification keywords, 25 points | Common fraud types in the police and FIU-Nepal figures |
| New advance-payment keywords, 20 points | Fake advertisements; scored lower because honest purchases use them |
| Secrecy words added to the urgency rule | FIU-Nepal warning sign |
| Plurals and Nepali endings added ("fees", "taxes", "शुल्कको") | Previously scored 0 |
| Fee keywords reduced from 25 to 20 | Development half: false alarms fell from 9 to 5, with one fewer scam caught |

The 40 and 70 thresholds were not changed.

## Remaining weaknesses

- Vague remarks: half of these scams are missed.
- Fake advertisements remain the weakest common type (9/15).
- 11 of 60 genuine payments (18.3%) still receive a warning.
- The results measure detection only. They do not show whether a warning or
  delay changes what a person decides.

## Speed and delay enforcement (RQ3)

**Method.** Two servers ran on one Windows 10 laptop, each with its own
temporary database. The baseline called `transfer_money` directly, as the
original wallet did. The secured server was the current application. The same
1,000 low-risk payments went to both, one at a time and in random order within
each pair. The time is measured from sending the request to receiving the reply.

| | Baseline | With security engine |
|---|---:|---:|
| Median | 11.96 ms | 13.20 ms |
| 95% of payments within | 16.30 ms | 18.35 ms |
| 99% of payments within | 22.78 ms | 24.13 ms |

The median extra time per payment was **1.15 ms** (95% interval 1.09-1.22 ms).
A second full run gave 1.14 ms. High-risk payments reached the warning in a
median of 13.55 ms (200 payments).

**Delay enforcement.** 20 high-risk payments were sent, and confirmation was
tried directly on the server at 0, 7 and 14 seconds, bypassing the screen. All
60 early attempts were refused, no balance changed before the wait ended, and
all 20 payments could be confirmed after 15 seconds.

**Friction for genuine payments.** In the evaluation half, 49 of 60 genuine
payments were not interrupted, 10 needed an extra confirmation, and 1 had the
15-second wait.

**Limits.** One laptop, one payment at a time, a small local database and no
internet delay. These figures show the cost of the security check, not the
speed of a real payment service under load.

Reproduce with `python -m experiments.latency` (about one minute). Times vary
slightly between runs.
