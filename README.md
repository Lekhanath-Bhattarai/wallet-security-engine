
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
![Tests](https://img.shields.io/badge/Baseline%20Tests-42%20Passed-success)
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
- Server-managed session tokens
- Virtual wallet balances in NPR
- Atomic transaction processing
- Transaction history
- REST API with interactive documentation
- Responsive React interface
- Automated backend testing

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

The current baseline implementation separates the
presentation, application and data layers.

```mermaid
flowchart TD
    A[React + TypeScript] --> B[FastAPI]
    B --> C[Authentication Service]
    B --> D[Wallet Service]
    C --> E[(SQLite)]
    D --> E

    style A fill:#164e63,color:#fff
    style B fill:#17634f,color:#fff
    style E fill:#334155,color:#fff
```

The rule-based security engine will be developed as an
independent component and integrated into the transaction
processing flow during the next development phase.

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
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── database.py
│   │   ├── auth.py
│   │   ├── wallet.py
│   │   └── seed.py
│   └── tests/
│
├── frontend/
│   ├── src/
│   ├── public/
│   └── package.json
│
├── requirements.txt
├── .gitignore
└── README.md
```

Additional modules for risk assessment, synthetic datasets
and experimental evaluation will be introduced as the
research progresses.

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

### Baseline Test Results

| Component | Tests Passed |
|:----------|-------------:|
| API health check | 1 |
| Database integrity | 8 |
| Authentication | 8 |
| Wallet operations | 12 |
| API integration | 10 |
| Demonstration data | 3 |
| **Total** | **42** |

Results recorded for the initial baseline release.
These results represent functional testing, not fraud
detection effectiveness.

## Development Roadmap

- [x] Development environment
- [x] Database architecture
- [x] Authentication and session management
- [x] Wallet transaction processing
- [x] REST API integration
- [x] Baseline wallet interface
- [ ] Rule-based security engine
- [ ] Mandatory warning delay mechanism
- [ ] Security decision audit logging
- [ ] Synthetic evaluation datasets
- [ ] Experimental evaluation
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
