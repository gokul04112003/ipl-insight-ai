import { FRANCHISE_META } from '../../theme/auroraTheme';

export default function TeamCrest({ code, size = 'md' }) {
  const meta = FRANCHISE_META[code] || {
    code: code || 'IPL',
    badgeBg: '#A855F7',
    badgeText: '#F5F3FF',
    name: code || 'IPL Franchise',
  };

  const sizeClasses = {
    sm: 'h-7 w-7 text-[10px] rounded-md',
    md: 'h-9 w-9 text-xs rounded-lg',
    lg: 'h-12 w-12 text-sm rounded-xl',
  }[size] || 'h-9 w-9 text-xs rounded-lg';

  return (
    <span
      className={`inline-flex shrink-0 items-center justify-center font-display font-bold tracking-wider uppercase ${sizeClasses}`}
      style={{
        backgroundColor: meta.badgeBg,
        color: meta.badgeText,
      }}
      aria-label={meta.name}
    >
      {meta.code}
    </span>
  );
}
