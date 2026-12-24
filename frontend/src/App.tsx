
import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import './App.css'
import './PaymentWarning.css'

interface User {
  id: number
  username: string
}

interface Balance {
  id: number
  balance_paisa: number
}

interface Transaction {
  id: number
  amount_paisa: number
  remarks: string
  created_at: string
  sender: string
  recipient: string
  direction: 'sent' | 'received'
}

interface RiskFinding {
  rule_id: string
  description: string
  points: number
}

interface PaymentResponse {
  status: 'completed' | 'pending' | 'cancelled' | 'expired'
  transaction_id?: number
  payment_id?: string
  recipient_username?: string
  amount_paisa: number
  risk_score: number
  risk_level: 'low' | 'medium' | 'high'
  findings: RiskFinding[]
  delay_seconds?: number
  ready_at_ms?: number
  expires_at_ms?: number
}

interface PendingPayment {
  payment_id: string
  recipient_username: string
  amount_paisa: number
  risk_score: number
  risk_level: 'medium' | 'high'
  findings: RiskFinding[]
  delay_seconds: number
  localDeadline: number
}

async function api<T>(
  path: string,
  token = '',
  method = 'GET',
  body?: object,
): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    cache: 'no-store',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  })

  const data = await response.json()

  if (!response.ok) {
    throw new Error(
      typeof data.detail === 'string'
        ? data.detail
        : 'Please check the submitted information.',
    )
  }

  return data
}

function formatCurrency(paisa: number) {
  return `Rs. ${(paisa / 100).toLocaleString('en-NP', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

function parseAmount(value: string) {
  const cleaned = value.trim()

  if (!/^\d+(\.\d{1,2})?$/.test(cleaned)) {
    throw new Error('Enter a valid amount.')
  }

  const [rupees, paisa = ''] = cleaned.split('.')

  const total =
    Number(rupees) * 100 +
    Number(paisa.padEnd(2, '0'))

  if (!Number.isSafeInteger(total) ||
      total <= 0 ||
      total > 10 ** 12) {
    throw new Error('Invalid payment amount.')
  }

  return total
}

function App() {
  const [token, setToken] = useState('')
  const [user, setUser] = useState<User | null>(null)
  const [balance, setBalance] = useState(0)
  const [transactions, setTransactions] = useState<Transaction[]>([])

  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [recipient, setRecipient] = useState('')
  const [amount, setAmount] = useState('')
  const [remarks, setRemarks] = useState('')

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')

  const [pending, setPending] =
    useState<PendingPayment | null>(null)

  const [remainingMs, setRemainingMs] = useState(0)

  const remainingSeconds = Math.ceil(remainingMs / 1000)

  useEffect(() => {
    if (!pending || pending.delay_seconds === 0) {
      return
    }

    const timer = window.setInterval(() => {
      setRemainingMs(
        Math.max(
          0,
          pending.localDeadline - performance.now(),
        ),
      )
    }, 100)

    return () => window.clearInterval(timer)
  }, [pending])

  async function refreshWallet(session: string) {
    const [wallet, history] = await Promise.all([
      api<Balance>('/wallet/balance', session),
      api<Transaction[]>('/wallet/history', session),
    ])

    setBalance(wallet.balance_paisa)
    setTransactions(history)
  }

  function clearPaymentForm() {
    setRecipient('')
    setAmount('')
    setRemarks('')
    setPending(null)
    setRemainingMs(0)
  }

  async function completePayment() {
    clearPaymentForm()
    setMessage('Payment completed successfully.')

    try {
      await refreshWallet(token)
    } catch {
      setError(
        'Payment completed, but the wallet display could not refresh.',
      )
    }
  }

  async function handleLogin(event: FormEvent) {
    event.preventDefault()

    if (busy) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await api<{ access_token: string }>(
        '/auth/login',
        '',
        'POST',
        { username, password },
      )

      const profile = await api<User>(
        '/auth/me',
        result.access_token,
      )

      await refreshWallet(result.access_token)

      clearPaymentForm()
      setUser(profile)
      setToken(result.access_token)
      setPassword('')
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Login failed.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleTransfer(event: FormEvent) {
    event.preventDefault()

    if (busy || pending) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await api<PaymentResponse>(
        '/wallet/transfer',
        token,
        'POST',
        {
          recipient_username: recipient,
          amount_paisa: parseAmount(amount),
          remarks,
        },
      )

      if (result.status === 'completed') {
        await completePayment()
        return
      }

      if (
        result.status === 'pending' &&
        result.payment_id &&
        (
          result.risk_level === 'medium' ||
          result.risk_level === 'high'
        )
      ) {
        const delay = result.delay_seconds ?? 0

        setRemainingMs(delay * 1000)

        setPending({
          payment_id: result.payment_id,
          recipient_username:
            result.recipient_username ?? recipient,
          amount_paisa: result.amount_paisa,
          risk_score: result.risk_score,
          risk_level: result.risk_level,
          findings: result.findings,
          delay_seconds: delay,
          localDeadline:
            performance.now() + delay * 1000,
        })

        return
      }

      throw new Error('Unexpected payment status.')

    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Payment failed.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleConfirmPayment() {
    if (!pending || busy || remainingMs > 0) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await api<PaymentResponse>(
        `/wallet/payments/${pending.payment_id}/confirm`,
        token,
        'POST',
      )

      if (result.status === 'completed') {
        await completePayment()
      } else if (result.status === 'expired') {
        clearPaymentForm()
        setError('Payment expired. Please initiate a new payment.')
      } else {
        throw new Error('Unexpected confirmation status.')
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Payment confirmation failed.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleCancelPayment() {
    if (!pending || busy) return

    setBusy(true)
    setError('')
    setMessage('')

    try {
      const result = await api<PaymentResponse>(
        `/wallet/payments/${pending.payment_id}/cancel`,
        token,
        'POST',
      )

      if (result.status === 'cancelled') {
        clearPaymentForm()
        setMessage('Payment cancelled. No funds were transferred.')
      } else if (result.status === 'expired') {
        clearPaymentForm()
        setMessage('Payment expired. No funds were transferred.')
      } else {
        throw new Error('Unexpected cancellation status.')
      }
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Payment cancellation failed.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleLogout() {
    if (busy) return

    setBusy(true)

    try {
      await api('/auth/logout', token, 'POST')
      setError('')
    } catch {
      setError(
        'Local session cleared. Server logout could not be confirmed.',
      )
    } finally {
      setToken('')
      setUser(null)
      setBalance(0)
      setTransactions([])
      setPassword('')
      setMessage('')
      clearPaymentForm()
      setBusy(false)
    }
  }

  if (!user) {
    return (
      <main className="login-page">
        <section className="login-brand">
          <div className="brand-logo">W</div>
          <h1>Wallet</h1>
          <p>Digital payment simulation</p>
        </section>

        <section className="login-card">
          <span className="eyebrow">RESEARCH ENVIRONMENT</span>
          <h2>Welcome back</h2>
          <p className="muted">
            Sign in to access your simulated wallet.
          </p>

          <form onSubmit={handleLogin}>
            <label htmlFor="username">Username</label>
            <input
              id="username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              autoComplete="username"
              placeholder="Enter username"
              required
            />

            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              autoComplete="current-password"
              placeholder="Enter password"
              required
            />

            {error && (
              <p className="error" role="alert">{error}</p>
            )}

            <button
              className="primary-button"
              disabled={busy}
            >
              {busy ? 'Signing in...' : 'Sign in'}
            </button>
          </form>

          <p className="simulation-note">
            Simulation only. No real money is processed.
          </p>
        </section>
      </main>
    )
  }

  return (
    <div className="dashboard">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-logo small">W</div>
          <strong>Wallet</strong>
        </div>

        <nav>
          <a href="#overview" className="nav-item">Overview</a>
          <a href="#transfer" className="nav-item">Send money</a>
          <a href="#history" className="nav-item">Transactions</a>
        </nav>

        <button
          className="logout-button"
          onClick={handleLogout}
          disabled={busy}
        >
          Sign out
        </button>
      </aside>

      <main className="main-content" id="overview">
        <header className="dashboard-header">
          <div>
            <p className="muted">Your wallet</p>
            <h1>Hello, {user.username}</h1>
          </div>

          <span className="simulation-badge">
            Simulation
          </span>
        </header>

        <div className="wallet-grid">
          <section className="balance-card">
            <p>Available balance</p>
            <h2>{formatCurrency(balance)}</h2>
            <span>NPR · Virtual funds</span>

            <div className="wallet-security-label">
              <span className="security-status-dot" />
              Transaction security active
            </div>
          </section>

          <section className="panel" id="transfer">
            <h2>Send money</h2>

            {pending ? (
              <section
                className={`security-warning ${pending.risk_level}`}
                aria-labelledby="warning-title"
              >
                <div className="warning-heading">
                  <span
                    className="warning-symbol"
                    aria-hidden="true"
                  >
                    !
                  </span>

                  <div>
                    <h3 id="warning-title">
                      Review this payment
                    </h3>
                    <p>Potential scam indicators detected.</p>
                  </div>
                </div>

                <div className="warning-payment-summary">
                  <div>
                    <span>Recipient</span>
                    <strong>{pending.recipient_username}</strong>
                  </div>

                  <div>
                    <span>Amount</span>
                    <strong>
                      {formatCurrency(pending.amount_paisa)}
                    </strong>
                  </div>

                  <div>
                    <span>Risk classification</span>
                    <strong className="risk-label">
                      {pending.risk_level.toUpperCase()}
                    </strong>
                  </div>
                </div>

                <div className="warning-reasons">
                  <h4>Why you're seeing this warning</h4>

                  <ul>
                    {pending.findings.map((finding) => (
                      <li key={finding.rule_id}>
                        {finding.description}
                      </li>
                    ))}
                  </ul>
                </div>

                <p className="warning-advice">
                  If someone has requested an advance payment
                  for a prize, job, refund or other promised
                  benefit, verify the request independently
                  before continuing.
                </p>

                {pending.delay_seconds > 0 && (
                  <div className="delay-container">
                    <p>
                      {remainingSeconds > 0
                        ? 'Time before confirmation is available'
                        : 'Minimum waiting period completed'}
                    </p>

                    <div
                      className="delay-countdown"
                      aria-label={`${remainingSeconds} seconds remaining`}
                    >
                      00:{String(remainingSeconds).padStart(2, '0')}
                    </div>

                    <div
                      className="delay-progress"
                      role="progressbar"
                      aria-valuemin={0}
                      aria-valuemax={pending.delay_seconds}
                      aria-valuenow={remainingSeconds}
                      aria-label="Remaining warning delay"
                    >
                      <div
                        className="delay-progress-fill"
                        style={{
                          width: `${
                            remainingMs /
                            (pending.delay_seconds * 1000) * 100
                          }%`,
                        }}
                      />
                    </div>
                  </div>
                )}

                {error && (
                  <p className="error" role="alert">
                    {error}
                  </p>
                )}

                <div className="warning-actions">
                  <button
                    type="button"
                    className="primary-button"
                    disabled={busy || remainingMs > 0}
                    onClick={handleConfirmPayment}
                  >
                    {busy
                      ? 'Processing...'
                      : remainingSeconds > 0
                        ? `Confirm in ${remainingSeconds}s`
                        : 'Confirm payment'}
                  </button>

                  <button
                    type="button"
                    className="cancel-payment-button"
                    onClick={handleCancelPayment}
                    disabled={busy}
                  >
                    Cancel payment
                  </button>
                </div>

                <p className="warning-footer">
                  No funds have been transferred yet.
                </p>
              </section>
            ) : (
              <form onSubmit={handleTransfer}>
                <label htmlFor="recipient">
                  Recipient username
                </label>

                <input
                  id="recipient"
                  value={recipient}
                  onChange={(e) => setRecipient(e.target.value)}
                  placeholder="e.g. demo_recipient"
                  disabled={busy}
                  required
                />

                <label htmlFor="amount">Amount (NPR)</label>

                <input
                  id="amount"
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  inputMode="decimal"
                  placeholder="0.00"
                  disabled={busy}
                  required
                />

                <label htmlFor="remarks">Payment remarks</label>

                <input
                  id="remarks"
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder="Optional"
                  maxLength={250}
                  disabled={busy}
                />

                {error && (
                  <p className="error" role="alert">{error}</p>
                )}

                {message && (
                  <p className="success" role="status">
                    {message}
                  </p>
                )}

                <button
                  className="primary-button"
                  disabled={busy}
                >
                  {busy ? 'Assessing payment...' : 'Send money'}
                </button>
              </form>
            )}
          </section>
        </div>

        <section
          className="panel history-panel"
          id="history"
        >
          <h2>Transaction history</h2>

          {transactions.length === 0 ? (
            <div className="empty-state">
              No transactions yet.
            </div>
          ) : (
            transactions.map((transaction) => (
              <div
                className="transaction-row"
                key={transaction.id}
              >
                <div
                  className={
                    `transaction-icon ${transaction.direction}`
                  }
                >
                  {transaction.direction === 'sent' ? '↗' : '↙'}
                </div>

                <div className="transaction-info">
                  <strong>
                    {transaction.direction === 'sent'
                      ? transaction.recipient
                      : transaction.sender}
                  </strong>

                  <span>
                    {transaction.remarks || 'Wallet transfer'}
                  </span>

                  <small>{transaction.created_at} UTC</small>
                </div>

                <strong
                  className={
                    `transaction-amount ${transaction.direction}`
                  }
                >
                  {transaction.direction === 'sent' ? '−' : '+'}

                  {formatCurrency(transaction.amount_paisa)}
                </strong>
              </div>
            ))
          )}
        </section>
      </main>
    </div>
  )
}

export default App
