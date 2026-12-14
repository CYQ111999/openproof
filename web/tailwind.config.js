export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        // Instrument Dark tokens. Keep these in sync with
        // openproof/runtime/design.py -- the HTML report and the workbench must
        // read as one product, so both files quote the same values.
        bg: '#06080b',
        surface: {
          DEFAULT: '#0a0e13',
          2: '#0e141b',
          3: '#131a23',
          4: '#182130',
        },
        line: {
          DEFAULT: 'rgba(150,172,200,.13)',
          soft: 'rgba(150,172,200,.065)',
          hard: 'rgba(150,172,200,.28)',
        },
        ink: { DEFAULT: '#e7edf6', 2: '#b7c4d6' },
        muted: '#7e8ca0',
        faint: '#6f7d93',
        accent: { DEFAULT: '#4ee0c8', soft: 'rgba(78,224,200,.12)' },
        pass: '#45d195',
        warn: '#f4bd50',
        fail: '#ff6b74',
        error: '#a99bf0',
        skip: '#8b98ab',
      },
      borderRadius: { xs: '3px', sm: '4px', md: '6px', lg: '10px' },
      fontFamily: {
        sans: [
          'ui-sans-serif', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto',
          'Helvetica Neue', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei',
          'sans-serif',
        ],
        mono: [
          'ui-monospace', 'SF Mono', 'Cascadia Mono', 'Menlo', 'Consolas',
          'Liberation Mono', 'Courier New', 'monospace',
        ],
      },
      fontSize: {
        '2xs': ['10px', '14px'],
        '3xs': ['9.5px', '13px'],
      },
      letterSpacing: { label: '0.14em' },
      transitionDuration: { DEFAULT: '120ms', 120: '120ms', 200: '200ms' },
      keyframes: {
        'fade-up': {
          from: { opacity: '0', transform: 'translateY(4px)' },
          to: { opacity: '1', transform: 'translateY(0)' },
        },
        'fade-in': { from: { opacity: '0' }, to: { opacity: '1' } },
        dash: { to: { strokeDashoffset: '-16' } },
      },
      animation: {
        'fade-up': 'fade-up 160ms ease-out both',
        'fade-in': 'fade-in 160ms ease-out both',
        dash: 'dash 1.2s linear infinite',
      },
    },
  },
  plugins: [],
}
