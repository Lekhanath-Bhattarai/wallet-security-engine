# Evaluation results (30 December 2026, second round 2 January 2027)

The first sections describe the first round. The delay then began at a score
of 70. It now begins at 60: see [Second round](#second-round-2-january-2027).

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

The 40 and 70 thresholds were not changed in this round.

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
| Median | 9.68 ms | 10.53 ms |
| 95% of payments within | 16.26 ms | 17.93 ms |
| 99% of payments within | 24.45 ms | 29.95 ms |

The median extra time per payment was **0.84 ms** (95% interval 0.80-0.91 ms),
measured on 2 January 2027 with the final engine, including the report check.
Other runs gave 1.15 and 1.14 ms (first-round engine), 0.75 ms (second-round
engine before reports) and 1.67 ms (final engine, while another heavy program
was running). The result depends on how busy the laptop is, so the safe
conclusion is that the check costs about 1 to 2 ms. High-risk payments reached
the warning in a median of 10.83 ms (200 payments).

**Delay enforcement.** 20 high-risk payments were sent, and confirmation was
tried directly on the server at 0, 7 and 14 seconds, bypassing the screen. All
60 early attempts were refused, no balance changed before the wait ended, and
all 20 payments could be confirmed after 15 seconds.

**Friction for genuine payments.** In the evaluation half, 49 of 60 genuine
payments were not interrupted, 8 needed an extra confirmation, and 3 had the
15-second wait (10 and 1 before the delay threshold was lowered).

**Limits.** One laptop, one payment at a time, a small local database and no
internet delay. These figures show the cost of the security check, not the
speed of a real payment service under load.

Reproduce with `python -m experiments.latency` (about one minute). Times vary
slightly between runs.

## Second round (2 January 2027)

The first round left three weaknesses: few scams received the delay, disguised
words were not read, and login attempts were unlimited.

### Delay threshold

The threshold was lowered from 70 to 60 using the development half, where it
delayed 34 of 60 scams instead of 22 and 1 genuine payment instead of 0. The
evaluation half was then measured again:

| Evaluation half | Delay from 70 | Delay from 60 |
|---|---:|---:|
| Scams delayed | 21/60 (35.0%) | 34/60 (56.7%) |
| 95% interval | 24.2-47.6% | 44.1-68.4% |
| Genuine payments delayed | 1/60 (1.7%) | 3/60 (5.0%) |
| 95% interval | 0.3-8.9% | 1.7-13.7% |

More scams are delayed, at the cost of more genuine payments delayed. Warnings
did not change: 47/60 scams and 11/60 genuine payments. This is the second use
of the evaluation half, so it is weaker evidence than a first use.

### Attacking the engine

**Disguised remarks.** The 35 evaluation scams with a readable scam word in
Latin letters were disguised in 11 ways. "Before" is the original word
matching. Both columns use the new delay threshold.

| Disguise | Warned before | Warned after |
|---|---:|---:|
| None | 32/35 | 32/35 |
| Numbers for letters (l0tt3ry) | 15/35 | 32/35 |
| Dots inside words (f.e.e) | 14/35 | 32/35 |
| Spaces inside words (f e e) | 14/35 | 32/35 |
| Invisible characters | 14/35 | 32/35 |
| Foreign look-alike letters | 14/35 | 32/35 |
| Repeated letters (feeeee) | 14/35 | 32/35 |
| Swapped letters (lotetry) | 21/35 | 30/35 |
| *Missing vowels (lttry)* | 14/35 | 15/35 |
| *Sound-alike spelling (fea)* | 23/35 | 23/35 |
| *Harmless or empty remark* | 14/35 | 14/35 |

The engine was changed with the first seven disguises in mind, so those rows
show that the fix works, not that it stops every trick. The rows in italics
were chosen before the fix and deliberately not handled: **they still work.**
When the remark reveals nothing, only the other rules remain, and they warn on
14 of 35.

The new matching changed no score among the 240 ordinary dataset payments.

**Split payments.** The 26 evaluation scams with an unusually large amount
were divided into equal parts sent a few minutes apart. The engine now adds up
payments to a recipient first paid within the last 24 hours.

| Parts | Warned before | Warned after | Money sent before a warning: before | after |
|---:|---:|---:|---:|---:|
| 2 | 22/26 | 24/26 | 15% | 12% |
| 3 | 20/26 | 26/26 | 28% | 18% |
| 5 | 19/26 | 26/26 | 30% | 15% |

Splitting still lets some money leave before the first warning. Waiting more
than 24 hours between parts would also avoid this check. An honest user who
pays a new shop many times in one day may receive a warning.

Reproduce with `python -m experiments.attack`.

### Why 13 scams were missed, and scam reports

| Reason | Missed scams |
|---|---:|
| Remark reveals nothing ("phone", "help", "as discussed") | 8 |
| One scam word, but otherwise like an honest first payment | 4 |
| Scam wording not in the keyword list | 1 |

Rows like the second look the same as honest ones: in the development half
"sofa advance payment" (genuine) also scores 35. Warning from 35 instead of 40
would catch 4 more development scams but raise false alarms from 5 to 12 of 60.
Adding words seen in these 13 payments would be fitting the rules to the test
data. Neither was done, so **the detection result is still 47/60**.

Instead, a user can now report the recipient of their own payment. One report
adds 25 points and reports from two people add 45. They expire after 90 days.

| Evaluation half | No report | One report | Two reports |
|---|---:|---:|---:|
| Scams warned | 47/60 | 60/60 | 60/60 |
| Scams delayed | 34/60 | 55/60 | 60/60 |
| Genuine payments warned, if falsely reported | 11/60 | 45/60 | 60/60 |
| Genuine payments delayed, if falsely reported | 3/60 | 15/60 | 45/60 |

These rows assume that the recipient has been reported. They show what the
rule does, not how often people would report, and must not be quoted as a
detection rate. The first victim is not protected, and a scammer can move to a
new account. False reports are a real risk: only someone with a recorded
payment to the account can report it, and each person counts once, but several
fake users could still cooperate. A real service would need staff to review
reports and a way to appeal.

### Login limit

Five wrong passwords now block a username for five minutes. Guesses sent at
the same moment cannot pass the limit, and an unknown username is treated the
same way. The weakness is that a stranger can briefly block someone else's
login by entering wrong passwords.
