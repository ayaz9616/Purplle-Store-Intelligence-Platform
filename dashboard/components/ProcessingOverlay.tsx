'use client';

import { useEffect, useState } from 'react';

export function ProcessingOverlay({
  visible,
  taskStatus,
  taskMessage,
  taskStage,
  taskProgress,
  taskEtaSeconds,
}: {
  visible: boolean;
  taskStatus: 'pending' | 'running' | 'completed' | 'failed' | null;
  taskMessage: string | null;
  taskStage: string | null;
  taskProgress: number | null;
  taskEtaSeconds: number | null;
}) {
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    if (!visible) {
      setMounted(false);
      return;
    }

    const timer = window.setTimeout(() => setMounted(true), 20);
    return () => window.clearTimeout(timer);
  }, [visible]);

  if (!visible) return null;

  const statusLabel = taskStatus ? taskStatus.toUpperCase() : 'RUNNING';
  const processSteps = [
    { label: 'Processing CCTV clips', active: true },
    { label: 'Building visitor sessions', active: taskStatus !== 'pending' },
    { label: 'Generating dashboard insights', active: taskStatus === 'running' || taskStatus === 'completed' },
  ];

  return (
    <div className={`processing-overlay ${mounted ? 'mounted' : ''}`} role="status" aria-live="polite" aria-label="Processing">
      <div className="processing-card">
        <div className="processing-spinner" aria-hidden="true" />
        <div className="processing-copy">
          <div className="processing-kicker">Processing</div>
          <h3>Working on your dashboard</h3>
          <p>{taskMessage ?? 'Updating analytics and refreshing the latest store story.'}</p>
          <div className="processing-estimate">Estimated time: 1-2 minutes</div>
          {taskStage ? <div className="processing-stage">{taskStage}</div> : null}
          <div className="processing-flow" aria-label="Processing steps">
            {processSteps.map((step) => (
              <div key={step.label} className={`processing-flow-step ${step.active ? 'active' : ''}`}>
                <span className="processing-flow-dot" aria-hidden="true" />
                <span>{step.label}</span>
              </div>
            ))}
          </div>
          <div className="processing-meta">
            <span>{statusLabel}</span>
          </div>
        </div>
      </div>

      <div className="processing-backdrop" />

      <style jsx>{`
        .processing-overlay {
          position: fixed;
          inset: 0;
          z-index: 99999;
          display: grid;
          place-items: center;
          padding: 20px;
          opacity: 0;
          transform: translateY(6px);
          transition: opacity 180ms ease, transform 180ms ease;
        }
        .processing-overlay.mounted {
          opacity: 1;
          transform: translateY(0);
        }
        .processing-backdrop {
          position: absolute;
          inset: 0;
          background: rgba(15, 23, 42, 0.22);
          backdrop-filter: blur(10px);
        }
        .processing-card {
          position: relative;
          z-index: 1;
          width: min(420px, 100%);
          display: grid;
          justify-items: center;
          gap: 1rem;
          padding: 2rem 1.5rem;
          border-radius: 24px;
          background: rgba(255, 255, 255, 0.82);
          border: 1px solid rgba(148, 163, 184, 0.22);
          box-shadow: 0 24px 80px rgba(15, 23, 42, 0.22);
          backdrop-filter: blur(16px);
          text-align: center;
        }
        .processing-spinner {
          width: 58px;
          height: 58px;
          border-radius: 999px;
          border: 5px solid rgba(109, 40, 217, 0.14);
          border-top-color: #6d28d9;
          border-right-color: #0ea5e9;
          animation: spin 850ms linear infinite;
        }
        .processing-copy {
          display: grid;
          gap: 0.45rem;
        }
        .processing-kicker {
          color: #6d28d9;
          font-size: 0.74rem;
          font-weight: 800;
          text-transform: uppercase;
          letter-spacing: 0.14em;
        }
        .processing-copy h3 {
          margin: 0;
          color: #0f172a;
          font-size: 1.15rem;
          letter-spacing: -0.03em;
        }
        .processing-copy p {
          margin: 0;
          color: #475569;
          line-height: 1.55;
        }
        .processing-estimate {
          display: inline-flex;
          justify-content: center;
          padding: 0.42rem 0.75rem;
          border-radius: 999px;
          background: rgba(14, 165, 233, 0.10);
          color: #075985;
          font-size: 0.84rem;
          font-weight: 700;
        }
        .processing-stage {
          display: inline-flex;
          justify-content: center;
          padding: 0.45rem 0.75rem;
          border-radius: 999px;
          background: rgba(109, 40, 217, 0.10);
          color: #4c1d95;
          font-size: 0.84rem;
          font-weight: 700;
        }
        .processing-meta {
          display: flex;
          flex-wrap: wrap;
          justify-content: center;
          gap: 0.5rem;
          margin-top: 0.35rem;
        }
        .processing-meta span {
          padding: 0.4rem 0.65rem;
          border-radius: 999px;
          background: rgba(15, 23, 42, 0.05);
          color: #334155;
          font-size: 0.8rem;
          font-weight: 700;
        }
        .processing-flow {
          display: grid;
          gap: 0.55rem;
          width: 100%;
          margin-top: 0.1rem;
          padding: 0.65rem 0.8rem;
          border-radius: 16px;
          background: rgba(15, 23, 42, 0.04);
          border: 1px solid rgba(148, 163, 184, 0.16);
          text-align: left;
        }
        .processing-flow-step {
          display: flex;
          align-items: center;
          gap: 0.55rem;
          color: #64748b;
          font-size: 0.83rem;
          font-weight: 600;
        }
        .processing-flow-step.active {
          color: #0f172a;
        }
        .processing-flow-dot {
          width: 8px;
          height: 8px;
          border-radius: 999px;
          background: #cbd5e1;
          flex: none;
        }
        .processing-flow-step.active .processing-flow-dot {
          background: linear-gradient(135deg, #6d28d9, #0ea5e9);
          box-shadow: 0 0 0 4px rgba(109, 40, 217, 0.08);
          animation: pulse 1.2s ease-in-out infinite;
        }
        @keyframes spin {
          from {
            transform: rotate(0deg);
          }
          to {
            transform: rotate(360deg);
          }
        }
        @keyframes pulse {
          0%,
          100% {
            transform: scale(1);
          }
          50% {
            transform: scale(1.2);
          }
        }
      `}</style>
    </div>
  );
}
