const TONE_MAP = {
  primary:
    'bg-[#EDE9FE] text-[#5B21B6] border-[#7C3AED]/35 dark:bg-[#A855F7]/20 dark:text-[#E9D5FF] dark:border-[#A855F7]/40',
  accent:
    'bg-[#FCE7F3] text-[#9D174D] border-[#E34888]/35 dark:bg-[#EC4899]/20 dark:text-[#FBCFE8] dark:border-[#EC4899]/40',
  cyan:
    'bg-[#E0F2FE] text-[#0369A1] border-[#0EA5E9]/35 dark:bg-[#00D4FF]/15 dark:text-[#BAE6FD] dark:border-[#00D4FF]/38',
  gold:
    'bg-[#FEF3C7] text-[#92400E] border-[#F5B942]/45 dark:bg-[#FFB547]/15 dark:text-[#FDE68A] dark:border-[#FFB547]/40',
  success:
    'bg-[#D1FAE5] text-[#065F46] border-[#059669]/35 dark:bg-[#00E5A8]/15 dark:text-[#A7F3D0] dark:border-[#00E5A8]/38',
  neutral:
    'bg-[#F3ECFF] text-[#35205F] border-[#7C3AED]/20 dark:bg-[#171433] dark:text-[#C4B5FD] dark:border-white/12',
};

export default function Badge({ children, tone = 'neutral', className = '' }) {
  const styles = TONE_MAP[tone] || TONE_MAP.neutral;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold tracking-wide ${styles} ${className}`}
    >
      {children}
    </span>
  );
}
