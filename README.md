
<div align="center">
<img src="docs/images/banner.png" alt="Wallet Security Engine" width="100%"/>

# Wallet Security Engine

**Transaction risk assessment · Digital wallet security · Fraud intervention**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white)

![Version](https://img.shields.io/badge/Release-v0.1.0--baseline-2563eb)
![Tests](https://img.shields.io/badge/Tests-205%20Passed-success)
![Status](https://img.shields.io/badge/Status-In%20Development-orange)
![Environment](https://img.shields.io/badge/Environment-Simulation-grey)

---

Exploring rule-based transaction risk assessment and mandatory
warning delays as a security intervention against advance-fee
fraud in digital wallets.

[Overview](#overview) •
[Architecture](#architecture) •
[Getting Started](#getting-started) •
[Testing](#testing) •
[Evaluation](#evaluation) •
[Roadmap](#development-roadmap)

</div>

## Overview

Traditional authentication mechanisms verify the identity
of a user but cannot necessarily determine whether a payment
decision has been influenced by financial deception.

This project investigates an additional transaction-level
security intervention through a rule-based security engine
and mandatory warning delays.

Development and evaluation take place within a self-contained
digital wallet simulation using synthetic data.

## Current Features

- User registration and authentication
- Argon2id password hashing
- Login blocked for five minutes after five wrong passwords
- Server-managed session tokens
- Virtual wallet balances in NPR
- Atomic transaction processing
- Transaction history
- REST API with interactive documentation
- Responsive React interface
- Rule-based risk score (0-100) for every payment, with reasons shown
- Scam keyword checks in English, romanised Nepali and Nepali script
- Reads common disguises of scam words, such as `l0ttery` or `f.e.e`
- Warning and confirmation for medium-risk payments
- Mandatory 15-second delay for high-risk payments, enforced by the server
- Scam reporting, so that one victim's report warns the next person
- Security Centre with assessment history and pending payment recovery
- Automated backend testing

## How the Security Engine Works

Each payment is checked against six rules:

| Rule | Checks | Points |
|:-----|:-------|-------:|
| R1 | Age of the recipient account | 10, 20 or 40 |
| R2 | First payment to this recipient | 15 |
| R3 | Amount above three times the sender's recent average, adding up split payments to a new recipient | 25 |
| R4 | Several payments within 60 minutes | 20 |
| R5 | Scam-related words in the remarks | 15 to 25 per category |
| R6 | Recipient reported as a scam by other users | 25 or 45 |

The points are added together, up to 100:

| Score | Level | What happens |
|:------|:------|:-------------|
| 0-39 | Low | The payment completes immediately |
| 40-59 | Medium | A warning is shown and the user must confirm |
| 60-100 | High | A warning is shown and confirmation is blocked for 15 seconds |

Unconfirmed payments expire after five minutes.

## Application Preview

<div align="center">

### Wallet Dashboard

<img src="docs/images/wallet-dashboard.png" alt="Digital wallet dashboard" width="95%"/>

### Transaction History

<img src="docs/images/transaction-history.png" alt="Simulated transaction history" width="95%"/>

</div>

> Screenshots captured from the functional baseline release
> using fictional accounts and virtual funds.


## Architecture

The application separates the presentation, application,
security and data layers.

```mermaid
flowchart TD
    A[React + TypeScript] --> B[FastAPI]
    B --> C[Authentication Service]
    B --> D[Wallet Service]
    C --> E[(SQLite)]
    B --> F[Payment Service]
    F --> G[Rule-Based Security Engine]
    F --> D
    F --> H[Security Audit Log]
    D --> E
    F --> E
    H --> E

    style A fill:#164e63,color:#fff
    style B fill:#17634f,color:#fff
    style G fill:#9a3412,color:#fff
    style E fill:#334155,color:#fff
```

The security engine is an independent component with no
access to the database or the web framework.

## Technology Stack

| Layer | Technology |
|:------|:-----------|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| Database | SQLite |
| Authentication | Argon2id, server-managed sessions |
| API Documentation | OpenAPI, Swagger UI |
| Testing | Pytest |
| Version Control | Git, GitHub |

## Project Structure

```text
wallet-security-engine/
│
├── engine/          Risk rules, points and thresholds
├── backend/
│   ├── app/         API, wallet, payments and audit log
│   └── tests/       Automated tests
├── frontend/        React interface
├── datasets/        Synthetic payments and their generator
├── experiments/     Detection and speed experiments
├── results/         Recorded experiment output
├── docs/            Dataset and evaluation documentation
├── requirements.txt
└── README.md
```

## Getting Started

### Prerequisites

- Python 3.12
- Node.js
- npm
- Git

### 1. Clone the repository

```bash
git clone https://github.com/Lekhanath-Bhattarai/wallet-security-engine.git
cd wallet-security-engine
```

### 2. Configure the backend

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 3. Initialise the database

```powershell
python -m backend.app.database
python -m backend.app.seed
```

Set a disposable demonstration password when prompted.

### 4. Start the backend

```powershell
python -m uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000
```

### 5. Start the frontend

Open a separate terminal.

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

| Service | Address |
|:--------|:--------|
| Wallet interface | http://127.0.0.1:5173 |
| Backend API | http://127.0.0.1:8000 |
| API documentation | http://127.0.0.1:8000/docs |

## Testing

Execute the automated backend test suite from the
repository root:

```powershell
python -m pytest backend/tests -v
```

### Test Results

| Component | Tests Passed |
|:----------|-------------:|
| Risk engine | 71 |
| Payment metadata | 23 |
| Payments and delay | 20 |
| API integration | 23 |
| Wallet operations | 12 |
| Security audit log | 10 |
| Security Centre data | 9 |
| Scam reports | 5 |
| Database integrity | 8 |
| Authentication | 14 |
| Evaluation | 6 |
| Demonstration data | 3 |
| API health check | 1 |
| **Total** | **205** |

These results represent functional testing. Detection
effectiveness is measured separately below.

## Evaluation

Measured on 120 synthetic payments (60 scams and 60 genuine)
kept separate from the payments used to develop the rules.

| Measure | Result |
|:--------|-------:|
| Scams that received a warning | 47 of 60 (78.3%) |
| Scams that received the 15-second delay | 34 of 60 (56.7%) |
| Genuine payments that received a warning | 11 of 60 (18.3%) |
| Genuine payments that received the 15-second delay | 3 of 60 (5.0%) |
| Median extra time per payment | 0.84 ms |
| Early confirmations refused by the server | 60 of 60 |

The engine was also attacked with disguised words and split payments.
It now handles seven common disguises, but vague remarks and unusual
spellings can still avoid the keyword check.

The data is synthetic and no human participants were involved.
The results do not show whether a warning or delay changes what
a person decides.

See the [full results](docs/evaluation/results.md) and the
[dataset documentation](docs/evaluation/dataset.md).

## Development Roadmap

- [x] Development environment
- [x] Database architecture
- [x] Authentication and session management
- [x] Wallet transaction processing
- [x] REST API integration
- [x] Baseline wallet interface
- [x] Rule-based security engine
- [x] Mandatory warning delay mechanism
- [x] Security decision audit logging
- [x] Synthetic evaluation datasets
- [x] Experimental evaluation
- [ ] Final research documentation

## Releases

| Version | Description |
|:--------|:------------|
| `v0.1.0-baseline` | Functional simulated digital wallet |

## Research Context

Developed as part of the ST6047CEM Cyber Security Project.

**Research author:** Lekhanath Bhattarai

---

<div align="center">

**Research and development in progress.**

This application is a simulation and does not process
real money or connect to live payment providers.

</div>
