/**
 * Centralized Aurora Stadium Design Tokens & Dual-Theme Palette Registry
 * Single source of truth for JS-driven visualizations (Recharts, GSAP, Framer Motion).
 */

export const LIGHT_COLORS = {
  bgMain: '#F5F0FF',
  bgElevated: '#FFFFFF',
  bgSecondary: '#F8F4FF',
  bgSurfaceHover: '#EDE4FF',
  primary: '#7C3AED',
  primarySoft: '#6D28D9',
  accent: '#E34888',
  accentSoft: '#BE185D',
  cyberCyan: '#0EA5E9',
  premiumGold: '#F5B942',
  success: '#059669',
  danger: '#E11D48',
  textMain: '#35205F',
  textSecondary: '#533885',
  textMuted: '#6B5696',
  borderSubtle: 'rgba(124, 58, 237, 0.16)',
  borderCrisp: 'rgba(124, 58, 237, 0.12)',
  gridLine: 'rgba(124, 58, 237, 0.12)',
};

export const DARK_COLORS = {
  bgMain: '#080817',
  bgElevated: '#0F0E24',
  bgSecondary: '#171433',
  bgSurfaceHover: '#1F1B44',
  primary: '#A855F7',
  primarySoft: '#C084FC',
  accent: '#EC4899',
  accentSoft: '#F472B6',
  cyberCyan: '#00D4FF',
  premiumGold: '#FFB547',
  success: '#00E5A8',
  danger: '#FB7185',
  textMain: '#F5F3FF',
  textSecondary: '#C4B5FD',
  textMuted: '#9892B8',
  borderSubtle: 'rgba(168, 85, 247, 0.22)',
  borderCrisp: 'rgba(245, 243, 255, 0.10)',
  gridLine: 'rgba(196, 181, 253, 0.12)',
};

export const AURORA_COLORS = DARK_COLORS;

export function getThemeColors(theme = 'dark') {
  return theme === 'light' ? LIGHT_COLORS : DARK_COLORS;
}

export function getRechartsTooltipStyle(theme = 'dark') {
  const c = getThemeColors(theme);
  return {
    backgroundColor: c.bgElevated,
    border: `1px solid ${c.borderSubtle}`,
    borderRadius: '10px',
    color: c.textMain,
    fontSize: '12px',
    padding: '10px 14px',
    boxShadow:
      theme === 'light'
        ? '0 12px 28px rgba(124, 58, 237, 0.16)'
        : '0 12px 32px rgba(8, 8, 23, 0.78)',
  };
}

export const RECHARTS_TOOLTIP_STYLE = getRechartsTooltipStyle('dark');

export const CHART_PALETTE = [
  DARK_COLORS.cyberCyan,
  DARK_COLORS.primary,
  DARK_COLORS.accent,
  DARK_COLORS.premiumGold,
  DARK_COLORS.success,
];

export const FRANCHISE_META = {
  CSK: { code: 'CSK', name: 'Chennai Super Kings', short: 'Chennai', badgeBg: '#F5B942', badgeText: '#35205F', accent: '#F5B942', homeVenue: 'MA Chidambaram Stadium, Chennai' },
  MI:  { code: 'MI',  name: 'Mumbai Indians', short: 'Mumbai', badgeBg: '#0EA5E9', badgeText: '#FFFFFF', accent: '#0EA5E9', homeVenue: 'Wankhede Stadium, Mumbai' },
  RCB: { code: 'RCB', name: 'Royal Challengers Bengaluru', short: 'Bengaluru', badgeBg: '#E34888', badgeText: '#FFFFFF', accent: '#E34888', homeVenue: 'M Chinnaswamy Stadium, Bengaluru' },
  KKR: { code: 'KKR', name: 'Kolkata Knight Riders', short: 'Kolkata', badgeBg: '#7C3AED', badgeText: '#FFFFFF', accent: '#7C3AED', homeVenue: 'Eden Gardens, Kolkata' },
  SRH: { code: 'SRH', name: 'Sunrisers Hyderabad', short: 'Hyderabad', badgeBg: '#FB923C', badgeText: '#35205F', accent: '#FB923C', homeVenue: 'Rajiv Gandhi Intl Stadium, Hyderabad' },
  RR:  { code: 'RR',  name: 'Rajasthan Royals', short: 'Rajasthan', badgeBg: '#EC4899', badgeText: '#FFFFFF', accent: '#EC4899', homeVenue: 'Sawai Mansingh Stadium, Jaipur' },
  DC:  { code: 'DC',  name: 'Delhi Capitals', short: 'Delhi', badgeBg: '#0284C7', badgeText: '#FFFFFF', accent: '#0EA5E9', homeVenue: 'Arun Jaitley Stadium, Delhi' },
  PBKS:{ code: 'PBKS',name: 'Punjab Kings', short: 'Punjab', badgeBg: '#E11D48', badgeText: '#FFFFFF', accent: '#E34888', homeVenue: 'Maharaja Yadavindra Singh Stadium, Mullanpur' },
  GT:  { code: 'GT',  name: 'Gujarat Titans', short: 'Gujarat', badgeBg: '#0D9488', badgeText: '#FFFFFF', accent: '#14B8A6', homeVenue: 'Narendra Modi Stadium, Ahmedabad' },
  LSG: { code: 'LSG', name: 'Lucknow Super Giants', short: 'Lucknow', badgeBg: '#6366F1', badgeText: '#FFFFFF', accent: '#818CF8', homeVenue: 'BRSABV Ekana Cricket Stadium, Lucknow' },
};
