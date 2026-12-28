import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, Check } from 'lucide-react'
import './pricing.css'

export interface PricingTier {
  id: string
  name: string
  monthlyInr: number
  yearlyInr: number
  audience: string
  features: string[]
  cta: string
  featured?: boolean
  badge?: string
}

const TIERS: PricingTier[] = [
  {
    id: 'free',
    name: 'Free',
    monthlyInr: 0,
    yearlyInr: 0,
    audience: 'Students and first-time users',
    features: [
      '5 optimization experiments/month',
      'Basic numerical verification',
      'Web workspace',
      'Standard execution queue',
    ],
    cta: 'Start Free',
  },
  {
    id: 'student',
    name: 'Student',
    monthlyInr: 299,
    yearlyInr: 2870,
    audience: 'Students and academic learners',
    features: [
      '30 experiments/month',
      'Multi-candidate generation',
      'VS Code integration',
      'Benchmark reports',
    ],
    cta: 'Choose Student',
  },
  {
    id: 'professional',
    name: 'Professional',
    monthlyInr: 999,
    yearlyInr: 9590,
    audience: 'Researchers and numerical engineers',
    features: [
      '100 experiments/month',
      'Advanced benchmark analytics',
      'MCP integration',
      'Priority execution',
      'Experiment history and exports',
    ],
    cta: 'Choose Professional',
    featured: true,
    badge: 'Recommended',
  },
  {
    id: 'team',
    name: 'Research Team',
    monthlyInr: 4999,
    yearlyInr: 47990,
    audience: 'Research labs and engineering teams',
    features: [
      '5 team members',
      '500 shared experiments/month',
      'Shared research workspace',
      'API and MCP access',
      'Centralized experiment reports',
    ],
    cta: 'Contact Team',
  },
]

function formatInr(amount: number): string {
  return `₹${amount.toLocaleString('en-IN')}`
}

export function PricingSection({
  onSelectPlan,
  embedded = false,
}: {
  onSelectPlan: (tier: PricingTier, billing: 'monthly' | 'yearly') => void
  embedded?: boolean
}) {
  const [billing, setBilling] = useState<'monthly' | 'yearly'>('monthly')
  const [inView, setInView] = useState(() => embedded || typeof IntersectionObserver === 'undefined')
  const sectionRef = useRef<HTMLElement | null>(null)
  const visible = embedded || inView

  useEffect(() => {
    if (embedded) return
    const el = sectionRef.current
    if (!el || typeof IntersectionObserver === 'undefined') return
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setInView(true)
          observer.disconnect()
        }
      },
      { threshold: 0.14 },
    )
    observer.observe(el)
    return () => observer.disconnect()
  }, [embedded])

  return (
    <section
      id="pricing"
      ref={sectionRef}
      className={`pricing-section ${embedded ? 'pricing-embedded' : ''} ${visible ? 'in-view' : ''}`}
    >
      <div className="pricing-inner">
        <div className="pricing-head">
          <div className="pricing-kicker">
            <i aria-hidden="true" />
            <span>MONTHLY PRICING</span>
          </div>
          <h2>Simple pricing for verified compute</h2>
          <p>
            Start free with deterministic numerical verification. Upgrade when you need
            multi-candidate optimization, VS Code, or MCP integration.
          </p>

          <div className="pricing-toggle-wrap">
            <div
              className="pricing-toggle"
              data-billing={billing}
              role="group"
              aria-label="Billing interval"
            >
              <span className="pricing-toggle-thumb" aria-hidden="true" />
              <button
                type="button"
                className={billing === 'monthly' ? 'active' : ''}
                aria-pressed={billing === 'monthly'}
                onClick={() => setBilling('monthly')}
              >
                Monthly
              </button>
              <button
                type="button"
                className={billing === 'yearly' ? 'active' : ''}
                aria-pressed={billing === 'yearly'}
                onClick={() => setBilling('yearly')}
              >
                Yearly
              </button>
            </div>
            <span className={`pricing-save-pill ${billing === 'yearly' ? 'visible' : ''}`}>
              Save ~20%
            </span>
          </div>
        </div>

        <div className="pricing-grid">
          {TIERS.map((tier, index) => {
            const amount = billing === 'monthly' ? tier.monthlyInr : tier.yearlyInr
            const period = billing === 'monthly' ? '/month' : '/year'
            const equivalent =
              billing === 'yearly' && tier.yearlyInr > 0
                ? `${formatInr(Math.round(tier.yearlyInr / 12))}/mo billed annually`
                : tier.monthlyInr === 0
                  ? 'Free forever'
                  : 'Billed monthly'

            return (
              <article
                key={tier.id}
                className={`pricing-card ${tier.featured ? 'featured' : ''}`}
                style={{ '--i': index } as React.CSSProperties}
              >
                {tier.badge && <span className="pricing-badge">{tier.badge}</span>}
                <div className="pricing-tier">{tier.name}</div>

                <div className="pricing-price-wrap" key={`${tier.id}-${billing}`}>
                  <span className="pricing-price">{formatInr(amount)}</span>
                  <span className="pricing-period">{period}</span>
                </div>
                <div className="pricing-subnote">{equivalent}</div>

                <p className="pricing-audience">{tier.audience}</p>

                <ul className="pricing-features">
                  {tier.features.map((feature) => (
                    <li key={feature}>
                      <span className="pricing-check" aria-hidden="true">
                        <Check size={10} strokeWidth={3} />
                      </span>
                      <span>{feature}</span>
                    </li>
                  ))}
                </ul>

                <button
                  type="button"
                  className="pricing-cta"
                  onClick={() => onSelectPlan(tier, billing)}
                >
                  <span>{tier.cta}</span>
                  <ArrowUpRight size={14} />
                </button>
              </article>
            )
          })}
        </div>

        <p className="pricing-footnote">
          Recommended launch pricing in INR · Plan billing is not yet active in this workspace preview.
        </p>
      </div>
    </section>
  )
}
