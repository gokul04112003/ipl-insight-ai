import { CheckCircle2, Info, ShieldAlert } from 'lucide-react';
import Badge from '../common/Badge';

export default function ExplanationPanel({ prediction }) {
  if (!prediction) return null;

  const shapList = prediction.shap_contributions || [];
  const maxAbs = Math.max(0.01, ...shapList.map((s) => Math.abs(s.impact || 0)));

  return (
    <section aria-labelledby="explainability-heading" className="space-y-5">
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        {/* SHAP Contributions */}
        <div className="stadium-panel p-5 sm:p-6 lg:col-span-7">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 id="explainability-heading" className="font-display text-lg font-bold text-[var(--text-primary)]">
                SHAP Feature Attributions
              </h2>
              <p className="text-xs text-[var(--text-muted)]">
                Model feature contributions driving predicted performance &amp; franchise suitability
              </p>
            </div>
            <Badge tone="cyan">
              Confidence {Math.round(Number(prediction.confidence || 0) * 100)}%
            </Badge>
          </div>

          <ul className="mt-4 space-y-3">
            {shapList.map((item) => {
              const positive = item.impact >= 0;
              const widthPct = Math.min(100, Math.max(6, (Math.abs(item.impact) / maxAbs) * 100));
              return (
                <li key={item.feature} className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium text-[var(--text-primary)]">
                      {item.label}{' '}
                      <span className="font-mono text-[var(--text-muted)]">({item.value_display})</span>
                    </span>
                    <span
                      className={`font-mono font-semibold tabular-nums ${
                        positive ? 'text-[var(--brand-success)]' : 'text-[var(--brand-danger)]'
                      }`}
                    >
                      {positive ? '+' : ''}
                      {Number(item.impact).toFixed(3)}
                    </span>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-[var(--surface-inset)]">
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: `${widthPct}%`,
                        backgroundColor: positive ? 'var(--brand-success)' : 'var(--brand-danger)',
                      }}
                    />
                  </div>
                </li>
              );
            })}
          </ul>
        </div>

        {/* Squad Requirement, Recent Form & Strengths/Weaknesses */}
        <div className="stadium-panel flex flex-col justify-between gap-4 p-5 sm:p-6 lg:col-span-5">
          <div>
            <h3 className="font-display text-base font-bold text-[var(--text-primary)]">
              Squad &amp; Form Diagnostics
            </h3>
            <p className="mt-2 text-sm leading-relaxed text-[var(--text-secondary)]">
              {prediction.squad_requirement_analysis}
            </p>
            <p className="mt-2.5 text-sm leading-relaxed text-[var(--text-muted)]">
              {prediction.recent_form_analysis}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3 border-t border-[var(--border-hairline)] pt-4 sm:grid-cols-2 lg:grid-cols-1">
            <div>
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--brand-success)]">
                <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                Verified Strengths
              </h4>
              <ul className="mt-1.5 space-y-1 text-xs text-[var(--text-primary)]">
                {(prediction.strengths || []).map((s) => (
                  <li key={s}>· {s}</li>
                ))}
              </ul>
            </div>

            <div>
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-[var(--brand-gold-text)]">
                <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                Watchpoints
              </h4>
              <ul className="mt-1.5 space-y-1 text-xs text-[var(--text-secondary)]">
                {(prediction.weaknesses || []).map((w) => (
                  <li key={w}>· {w}</li>
                ))}
              </ul>
            </div>
          </div>
        </div>
      </div>

      {/* Explainable Recommendations Banner */}
      <div className="stadium-card flex items-start gap-3 p-4 sm:p-5">
        <Info className="mt-0.5 h-5 w-5 shrink-0 text-[var(--brand-cyan-text)]" aria-hidden="true" />
        <div>
          <h3 className="font-display text-sm font-bold text-[var(--text-primary)]">
            Scouting Recommendation Summary
          </h3>
          <p className="mt-1 text-sm leading-relaxed text-[var(--text-secondary)]">
            {prediction.recommendation_summary}
          </p>
        </div>
      </div>
    </section>
  );
}
