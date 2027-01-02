
import './SecurityCentre.css'

export interface RiskFinding {
  rule_id: string
  description: string
  points: number
}

export interface SecurityStatistics {
  total_assessed: number
  low_risk: number
  medium_risk: number
  high_risk: number
  mandatory_delays_required: number
  completed: number
  cancelled: number
  expired: number
  pending: number
}

export interface SecurityAssessment {
  id: number
  recipient_username: string
  amount_paisa: number
  risk_score: number
  risk_level: 'low' | 'medium' | 'high'
  status: 'completed' | 'cancelled' | 'expired' | 'pending'
  created_at_ms: number
  reported: boolean
  findings: RiskFinding[]
}

export interface SecurityOverview {
  statistics: SecurityStatistics
  assessments: SecurityAssessment[]
}

export interface RecoveredPayment {
  payment_id: string
  recipient_username: string
  amount_paisa: number
  risk_score: number
  risk_level: 'medium' | 'high'
  findings: RiskFinding[]
  delay_seconds: number
  remaining_ms: number
  expires_at_ms: number
  expires_in_ms: number
}

interface Props {
  overview: SecurityOverview | null
  pendingPayments: RecoveredPayment[]
  loading: boolean
  error: string
  reviewDisabled: boolean
  onRefresh: () => void
  onReview: (paymentId: string) => void
  onReport: (assessmentId: number, recipient: string) => void
}

function currency(paisa: number) {
  return `Rs. ${(paisa / 100).toLocaleString('en-NP', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`
}

// Always show Nepal time, whatever the device is set to.
function formatDate(value: number) {
  return new Date(value).toLocaleString('en-GB', {
    timeZone: 'Asia/Kathmandu',
    dateStyle: 'medium',
    timeStyle: 'short',
  })
}

// Shows the user's risk history. It only displays data from App.tsx and
// never changes a payment itself.
function SecurityCentre({
  overview,
  pendingPayments,
  loading,
  error,
  reviewDisabled,
  onRefresh,
  onReview,
  onReport,
}: Props) {
  const stats = overview?.statistics

  const total = stats?.total_assessed ?? 0

  function percentage(count: number) {
    return total > 0 ? (count / total) * 100 : 0
  }

  return (
    <section className="panel security-centre" id="security">
      <div className="security-centre-header">
        <div>
          <h2>Security Centre</h2>
          <p className="muted">
            Your transaction risk assessments and payment outcomes.
          </p>
        </div>

        <button
          className="security-refresh"
          onClick={onRefresh}
          disabled={loading}
        >
          {loading ? 'Refreshing...' : 'Refresh'}
        </button>
      </div>

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      <div className="security-metrics">
        <div className="security-metric">
          <span>Payments assessed</span>
          <strong>{stats?.total_assessed ?? '—'}</strong>
          <small>Recorded risk assessments</small>
        </div>

        <div className="security-metric metric-high">
          <span>High-risk payments</span>
          <strong>{stats?.high_risk ?? '—'}</strong>
          <small>Mandatory delays required</small>
        </div>

        <div className="security-metric metric-cancelled">
          <span>Payments cancelled</span>
          <strong>{stats?.cancelled ?? '—'}</strong>
          <small>Cancelled by the sender</small>
        </div>

        <div className="security-metric">
          <span>Completed payments</span>
          <strong>{stats?.completed ?? '—'}</strong>
          <small>Successfully transferred</small>
        </div>
      </div>

      <div className="security-subpanel">
        <h3>Risk distribution</h3>

        {total > 0 && stats ? (
          <>
            <div className="risk-distribution-bar">
              <div
                className="risk-segment low"
                style={{ width: `${percentage(stats.low_risk)}%` }}
              />

              <div
                className="risk-segment medium"
                style={{ width: `${percentage(stats.medium_risk)}%` }}
              />

              <div
                className="risk-segment high"
                style={{ width: `${percentage(stats.high_risk)}%` }}
              />
            </div>

            <div className="risk-legend">
              <div>
                <span className="risk-dot low" />
                <span>Low risk</span>
                <strong>
                  {stats.low_risk} ({percentage(stats.low_risk).toFixed(1)}%)
                </strong>
              </div>

              <div>
                <span className="risk-dot medium" />
                <span>Medium risk</span>
                <strong>
                  {stats.medium_risk} ({percentage(stats.medium_risk).toFixed(1)}%)
                </strong>
              </div>

              <div>
                <span className="risk-dot high" />
                <span>High risk</span>
                <strong>
                  {stats.high_risk} ({percentage(stats.high_risk).toFixed(1)}%)
                </strong>
              </div>
            </div>
          </>
        ) : (
          <p className="security-empty">
            No recorded assessments yet.
          </p>
        )}
      </div>

      <div className="security-subpanel">
        <h3>Pending payments</h3>

        {pendingPayments.length === 0 ? (
          <p className="security-empty">
            No unfinished payments.
          </p>
        ) : (
          pendingPayments.map((payment) => (
            <div
              className="pending-payment-row"
              key={payment.payment_id}
            >
              <div>
                <strong>{payment.recipient_username}</strong>

                <span>
                  {currency(payment.amount_paisa)}
                </span>

                <span className={`risk-badge ${payment.risk_level}`}>
                  {payment.risk_level} risk
                </span>

                <small>
                  Expires {formatDate(payment.expires_at_ms)} NPT
                </small>
              </div>

              <button
                className="security-refresh"
                disabled={reviewDisabled}
                onClick={() => onReview(payment.payment_id)}
              >
                Review payment
              </button>
            </div>
          ))
        )}
      </div>

      <div className="security-subpanel">
        <div className="assessment-heading">
          <h3>Security assessment history</h3>

          <span>
            {overview?.assessments.length ?? 0} recent records
          </span>
        </div>

        {!overview || overview.assessments.length === 0 ? (
          <p className="security-empty">
            New payment assessments will appear here.
          </p>
        ) : (
          overview.assessments.map((assessment) => (
            <details
              className="assessment-record"
              key={assessment.id}
            >
              <summary>
                <div className="assessment-payment">
                  <strong>{assessment.recipient_username}</strong>

                  <small>
                    {formatDate(assessment.created_at_ms)} NPT
                  </small>
                </div>

                <strong>{currency(assessment.amount_paisa)}</strong>

                <span className={`risk-badge ${assessment.risk_level}`}>
                  {assessment.risk_level}
                </span>

                <strong>{assessment.risk_score}/100</strong>

                <span className={`outcome-badge ${assessment.status}`}>
                  {assessment.status}
                </span>
              </summary>

              <div className="assessment-details">
                <h4>Risk assessment explanation</h4>

                {assessment.findings.length === 0 ? (
                  <p>No risk rules triggered.</p>
                ) : (
                  assessment.findings.map((finding) => (
                    <div
                      className="assessment-finding"
                      key={finding.rule_id}
                    >
                      <span>{finding.description}</span>
                      <strong>+{finding.points}</strong>
                    </div>
                  ))
                )}

                <button
                  type="button"
                  className="security-refresh report-button"
                  disabled={assessment.reported || reviewDisabled}
                  onClick={() => onReport(
                    assessment.id,
                    assessment.recipient_username,
                  )}
                >
                  {assessment.reported
                    ? 'Reported as scam'
                    : 'Report recipient as scam'}
                </button>
              </div>
            </details>
          ))
        )}
      </div>

      <p className="security-disclaimer">
        Risk classification indicates potential risk, not confirmed fraud.
        This view contains your own recorded payment assessments.
      </p>
    </section>
  )
}

export default SecurityCentre
