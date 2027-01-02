"""Compare payment speed with and without the security engine (RQ3).

Run from the repository root:  python -m experiments.latency

Two real servers run on this computer, each with its own temporary database:
- baseline: /wallet/transfer calls transfer_money, as in v0.1.0-baseline
- secured:  the current application
The same payments go to both, one at a time, in random order within a pair.
The secured server is then asked to confirm risky payments too early.
"""

import csv
import json
import platform
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

RESULTS = Path(__file__).resolve().parents[1] / "results"
PASSWORD = "latency-test-only"
SENDERS = 20
WARM_UP = 40
PAIRS = 1000
RISKY = 200
EARLY_ATTEMPTS = (0, 7, 14)
SEED = 20261230


def serve(mode, port, db_path):
    import uvicorn

    from backend.app import main
    from backend.app.auth import password_hasher
    from backend.app.database import get_db, init_db
    from backend.app.wallet import transfer_money

    init_db(db_path)
    hashed = password_hasher.hash(PASSWORD)
    names = [f"sender_{n}" for n in range(SENDERS)] + ["old_shop", "new_user"]

    with get_db(db_path) as db:
        for name in names:
            age = "-0 days" if name == "new_user" else "-400 days"
            user = db.execute(
                "INSERT INTO users (username, password_hash, created_at) "
                "VALUES (?, ?, datetime('now', ?))",
                (name, hashed, age),
            )
            db.execute(
                "INSERT INTO wallets (user_id, balance_paisa) VALUES (?, ?)",
                (user.lastrowid, 10**10),
            )

        # Every sender already knows the shop, as in an ordinary payment.
        db.execute(
            """
            INSERT INTO transactions (
                sender_wallet_id, recipient_wallet_id,
                amount_paisa, created_at
            )
            SELECT w.id, shop.id, 50000, datetime('now', '-10 days')
            FROM wallets AS w
            JOIN users AS u ON u.id = w.user_id
            JOIN wallets AS shop ON shop.user_id = (
                SELECT id FROM users WHERE username = 'old_shop'
            )
            WHERE u.username LIKE 'sender%'
            """
        )

    if mode == "baseline":
        main.initiate_payment = transfer_money

    uvicorn.run(
        main.create_app(db_path),
        host="127.0.0.1",
        port=port,
        log_level="warning",
    )


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def connect(port, process):
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30)
    for _ in range(150):
        if process.poll() is not None:
            raise RuntimeError("Test server stopped")
        try:
            client.get("/health").raise_for_status()
            return client
        except httpx.TransportError:
            time.sleep(0.1)
    raise RuntimeError("Test server did not start")


def login(client):
    headers = []
    for number in range(SENDERS):
        response = client.post(
            "/auth/login",
            json={"username": f"sender_{number}", "password": PASSWORD},
        )
        response.raise_for_status()
        token = response.json()["access_token"]
        headers.append({"Authorization": f"Bearer {token}"})
    return headers


def pay(client, headers, recipient, remarks, expected):
    body = {
        "recipient_username": recipient,
        "amount_paisa": 50000,
        "remarks": remarks,
    }
    start = time.perf_counter()
    response = client.post("/wallet/transfer", headers=headers, json=body)
    elapsed = (time.perf_counter() - start) * 1000

    result = response.json()
    if response.status_code != 200 or result["status"] != expected:
        raise RuntimeError(f"Unexpected payment result: {result}")
    return elapsed, result


def summary(values):
    cuts = statistics.quantiles(values, n=100)
    return {
        "payments": len(values),
        "median_ms": round(statistics.median(values), 2),
        "mean_ms": round(statistics.mean(values), 2),
        "p95_ms": round(cuts[94], 2),
        "p99_ms": round(cuts[98], 2),
    }


def median_interval(values, rng):
    """95% bootstrap interval for the median."""
    medians = [
        statistics.median(rng.choices(values, k=len(values)))
        for _ in range(2000)
    ]
    cuts = statistics.quantiles(medians, n=40)
    return [round(cuts[0], 2), round(cuts[-1], 2)]


def check_delay(client, headers):
    """Try to confirm one risky payment early, then on time."""
    balance = client.get("/wallet/balance", headers=headers).json()
    _, payment = pay(
        client, headers, "new_user", "urgent job fee", "pending"
    )
    # Measured from the reply, so slightly after the server's own start time.
    start = time.perf_counter()
    url = f"/wallet/payments/{payment['payment_id']}/confirm"
    refused = 0

    for wait in EARLY_ATTEMPTS:
        time.sleep(max(0, start + wait - time.perf_counter()))
        refused += client.post(url, headers=headers).status_code == 400

    untouched = (
        client.get("/wallet/balance", headers=headers).json() == balance
    )
    time.sleep(max(0, start + 15.05 - time.perf_counter()))
    response = client.post(url, headers=headers)
    accepted = (
        response.status_code == 200
        and response.json()["status"] == "completed"
    )
    return refused, untouched, accepted


def main():
    rng = random.Random(SEED)
    processes, clients = {}, {}

    with tempfile.TemporaryDirectory() as folder:
        try:
            ports = {}
            for mode in ("baseline", "secured"):
                ports[mode] = free_port()
                processes[mode] = subprocess.Popen([
                    sys.executable, "-m", "experiments.latency", "serve",
                    mode, str(ports[mode]), str(Path(folder) / f"{mode}.db"),
                ])
            for mode, process in processes.items():
                clients[mode] = connect(ports[mode], process)
            headers = {mode: login(c) for mode, c in clients.items()}

            rows = []
            for number in range(WARM_UP + PAIRS):
                order = ["baseline", "secured"]
                rng.shuffle(order)
                row = {"pair": number - WARM_UP + 1, "first": order[0]}
                for mode in order:
                    row[f"{mode}_ms"], _ = pay(
                        clients[mode], headers[mode][number % SENDERS],
                        "old_shop", "groceries", "completed",
                    )
                if number >= WARM_UP:
                    rows.append(row)

            risky = [
                pay(
                    clients["secured"], headers["secured"][n % SENDERS],
                    "new_user", "urgent job fee", "pending",
                )[0]
                for n in range(RISKY)
            ]

            with ThreadPoolExecutor(SENDERS) as pool:
                delay = list(pool.map(
                    lambda h: check_delay(clients["secured"], h),
                    headers["secured"],
                ))
        finally:
            for client in clients.values():
                client.close()
            for process in processes.values():
                process.terminate()
                process.wait()

    extra = [row["secured_ms"] - row["baseline_ms"] for row in rows]
    report = {
        "environment": {
            "system": platform.platform(),
            "python": platform.python_version(),
            "processor": platform.processor(),
        },
        "low_risk_payment": {
            "baseline": summary([r["baseline_ms"] for r in rows]),
            "secured": summary([r["secured_ms"] for r in rows]),
            "extra_per_pair_median_ms": round(statistics.median(extra), 2),
            "extra_per_pair_median_95ci_ms": median_interval(extra, rng),
        },
        "high_risk_payment_until_warning": summary(risky),
        "delay_enforcement": {
            "payments": len(delay),
            "early_attempts": len(delay) * len(EARLY_ATTEMPTS),
            "early_attempts_refused": sum(d[0] for d in delay),
            "balances_unchanged_before_15s": sum(d[1] for d in delay),
            "confirmed_after_15s": sum(d[2] for d in delay),
        },
    }

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "latency_metrics.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    with (RESULTS / "latency_pairs.csv").open(
        "w", encoding="utf-8", newline=""
    ) as file:
        writer = csv.DictWriter(
            file,
            ["pair", "first", "baseline_ms", "secured_ms"],
            lineterminator="\n",
        )
        writer.writeheader()
        for row in rows:
            writer.writerow({
                **row,
                "baseline_ms": round(row["baseline_ms"], 3),
                "secured_ms": round(row["secured_ms"], 3),
            })
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "serve":
        serve(sys.argv[2], int(sys.argv[3]), Path(sys.argv[4]))
    else:
        main()
