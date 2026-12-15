import { AlertTriangle, RefreshCw } from 'lucide-react';

export default function ErrorBanner({ message, onRetry }) {
  if (!message) return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E11D48]/40 bg-[#FFF1F2] px-4 py-3 text-sm text-[#9F1239] dark:border-[#FB7185]/45 dark:bg-[#FB7185]/12 dark:text-[#FFE4E6]"
    >
      <div className="flex items-center gap-2.5">
        <AlertTriangle className="h-4 w-4 shrink-0 text-[#E11D48] dark:text-[#FB7185]" aria-hidden="true" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#E11D48]/40 bg-white px-3 py-1.5 text-xs font-semibold text-[#9F1239] transition hover:bg-[#FFE4E6] dark:border-[#FB7185]/50 dark:bg-[#080817]/60 dark:text-[#F5F3FF] dark:hover:bg-[#FB7185]/20"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Retry
        </button>
      )}
    </div>
  );
}
