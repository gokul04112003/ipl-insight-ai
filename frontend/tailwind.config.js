/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        aurora: {
          bg: '#080817',
          elevated: '#0F0E24',
          surface: '#171433',
          hover: '#1F1B44',
          primary: '#A855F7',
          accent: '#EC4899',
          cyan: '#00D4FF',
          gold: '#FFB547',
          success: '#00E5A8',
          text: '#F5F3FF',
          muted: '#9892B8',
        },
      },
      fontFamily: {
        display: ['Space Grotesk', 'system-ui', 'sans-serif'],
        sans: ['Instrument Sans', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
    },
  },
  plugins: [],
};
