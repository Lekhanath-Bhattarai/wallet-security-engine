
import { useState } from 'react'
import type { FormEvent } from 'react'
import './App.css'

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
  const total = Number(rupees) * 100 +
    Number(paisa.padEnd(2, '0'))

  if (!Number.isSafeInteger(total) || total <= 0 || total > 10 ** 12) {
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

  async function refreshWallet(session: string) {
    const [wallet, history] = await Promise.all([
      api<Balance>('/wallet/balance', session),
      api<Transaction[]>('/wallet/history', session),
    ])

    setBalance(wallet.balance_paisa)
    setTransactions(history)
  }

  async function handleLogin(event: FormEvent) {
    event.preventDefault()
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
    setBusy(true)
    setError('')
    setMessage('')

    try {
      const amountPaisa = parseAmount(amount)

      await api('/wallet/transfer', token, 'POST', {
        recipient_username: recipient,
        amount_paisa: amountPaisa,
        remarks,
      })

      setMessage('Payment completed successfully.')
      setRecipient('')
      setAmount('')
      setRemarks('')

      try {
        await refreshWallet(token)
      } catch {
        setError(
          'Payment completed, but the wallet display could not refresh.',
        )
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Payment failed.',
      )
    } finally {
      setBusy(false)
    }
  }

  async function handleLogout() {
    setBusy(true)

    try {
      await api('/auth/logout', token, 'POST')
      setError('')
    } catch {
      setError('Local session cleared. Server logout could not be confirmed.')
    } finally {
      setToken('')
      setUser(null)
      setBalance(0)
      setTransactions([])
      setPassword('')
      setMessage('')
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

            {error && <p className="error" role="alert">{error}</p>}

            <button className="primary-button" disabled={busy}>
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
          <span className="simulation-badge">Simulation</span>
        </header>

        <div className="wallet-grid">
          <section className="balance-card">
            <p>Available balance</p>
            <h2>{formatCurrency(balance)}</h2>
            <span>NPR · Virtual funds</span>
          </section>

          <section className="panel" id="transfer">
            <h2>Send money</h2>

            <form onSubmit={handleTransfer}>
              <label htmlFor="recipient">Recipient username</label>
              <input
                id="recipient"
                value={recipient}
                onChange={(e) => setRecipient(e.target.value)}
                placeholder="e.g. demo_recipient"
                required
              />

              <label htmlFor="amount">Amount (NPR)</label>
              <input
                id="amount"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
                inputMode="decimal"
                placeholder="0.00"
                required
              />

              <label htmlFor="remarks">Payment remarks</label>
              <input
                id="remarks"
                value={remarks}
                onChange={(e) => setRemarks(e.target.value)}
                placeholder="Optional"
                maxLength={250}
              />

              {error && <p className="error" role="alert">{error}</p>}
              {message && <p className="success" role="status">{message}</p>}

              <button className="primary-button" disabled={busy}>
                {busy ? 'Processing...' : 'Send money'}
              </button>
            </form>
          </section>
        </div>

        <section className="panel history-panel" id="history">
          <h2>Transaction history</h2>

          {transactions.length === 0 ? (
            <div className="empty-state">
              No transactions yet.
            </div>
          ) : (
            transactions.map((transaction) => (
              <div className="transaction-row" key={transaction.id}>
                <div className={`transaction-icon ${transaction.direction}`}>
                  {transaction.direction === 'sent' ? '↗' : '↙'}
                </div>

                <div className="transaction-info">
                  <strong>
                    {transaction.direction === 'sent'
                      ? transaction.recipient
                      : transaction.sender}
                  </strong>
                  <span>{transaction.remarks || 'Wallet transfer'}</span>
                  <small>{transaction.created_at} UTC</small>
                </div>

                <strong className={`transaction-amount ${transaction.direction}`}>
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
