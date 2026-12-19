# Wallet Security Engine

A rule-based transaction risk assessment engine for digital
wallets, developed to investigate the use of mandatory
payment delays as a defence against advance-fee fraud.

## About

The engine evaluates transaction information before payment
execution. Transactions identified as high-risk are subjected
to a mandatory warning delay, giving users an opportunity
to reconsider the payment.

Development and evaluation take place within a simulated
wallet environment using synthetic transaction data.

## Project Structure

    backend/      Wallet API and transaction processing
    frontend/     Wallet interface
    engine/       Risk assessment and decision logic
    datasets/     Development and evaluation datasets
    experiments/  Controlled experiments
    results/      Evaluation outputs
    docs/         Technical documentation

## Development

Work in progress.
