# Evaluation dataset

A synthetic dataset informed by published Nepali fraud reports. It contains no
real payments, people or accounts, and must not be described as real data.

## Why it is synthetic

No public dataset of real Nepali wallet payments, labelled as scam or genuine,
was found in a search on 30 December 2026. Existing Nepali scam-message
projects (Kavach, Thagi Check) also use synthetic text, and contain messages
rather than payment remarks. PaySim simulates an African mobile money service,
and no free-text remarks field was identified in it.

## Sources

| Source | Used for |
|---|---|
| FIU-Nepal, *Cyber Enabled Fraud: Strategic Analysis Report 2024* | Fraud types, recipient account age, urgent and confidential remarks |
| Valley Crime Investigation Office figures, in *The Annapurna Express* | How common each fraud type is in the Kathmandu Valley |
| Cyber Bureau figures for 2082/83, in *The Himalayan Times* | Background: scale of cybercrime complaints |

Links:
- https://nrb.org.np/fiu/strategic-analysis-report-of-fiu-nepal-2024
- https://theannapurnaexpress.com/story/51912
- https://thehimalayantimes.com/nepal/cybercrime-complaints-top-20000-in-nepal-but-only-155-arrests-made

The Valley office reported 963 online fraud complaints since July 2024. They
included online jobs 346, fake advertisements 215, parcels 111, OTP theft 95,
lottery 26 and hacked social media accounts 25. OTP theft is left out because
the victim does not make that payment.

## Contents

There are 240 payments: 120 scam and 120 genuine. Each half (development and
evaluation) has 60 of each.

| Scam type | Payments |
|---|---:|
| Online job | 40 |
| Fake advertisement | 30 |
| Parcel or customs | 24 |
| Lottery or prize | 14 |
| Impersonation or account | 12 |

Rare types have more payments than their real share, so that each can be
measured. The results also give a figure weighted by the police complaint mix,
using the hacked-account count for impersonation.

Remarks are in English, romanised Nepali, Nepali and mixed text. Two kinds of
hard case are included on purpose:
- **Vague scams (30):** remarks such as "personal" that reveal nothing.
- **Hard genuine payments (54):** remarks such as "college fee" that share
  words with scams.

## Labels

A payment is **scam** if its story is one of the fraud types above, and
**genuine** if it is an ordinary payment the sender intended. Labels were set
when the remark was written, before the rules were changed, and never use the
engine's score.

## Numbers

Each payment's numbers are drawn at random with a fixed seed (20261230).

| Field | Scam | Genuine | Basis |
|---|---|---|---|
| Recipient account age | 49% within 90 days, 25% 91-270, 26% older | 5% within 30 days, 10% 31-90, 85% older | Scam: FIU-Nepal. Genuine: assumption |
| First payment to recipient | 85% | 35% | Assumption |
| Unusually large amount | 40% | 8% | Assumption |
| Two or more payments in the last hour | 15% | 8% | Assumption |

FIU-Nepal measured account age when the account was *reported*, not when the
payment was made, so these ages are an approximation.

## Limits

- The assumptions affect the results directly. Results show how the rules
  behave under stated conditions, not how they would perform in a real wallet.
- The remarks and the rules were both drafted with AI assistance in the same
  piece of work. The evaluation half was not used to choose rules, but it is
  not fully independent, so results may be optimistic.
- The labels have not yet been checked by a second person.
- Half the payments are scams. In a real wallet scams are far rarer, so
  precision must not be quoted from this dataset.

## Reproduce

```powershell
python -m datasets.generate_dataset
python -m experiments.evaluate development
python -m experiments.evaluate evaluation
```
