/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        base: {
          950: '#07090f',
          900: '#0b0e17',
          850: '#0f1320',
          800: '#141a2b',
          700: '#1d2538',
          600: '#2a3450',
        },
        accent: {
          green: '#22c55e',
          cyan: '#22d3ee',
          blue: '#3b82f6',
          amber: '#f59e0b',
          red: '#ef4444',
          violet: '#a78bfa',
        },
      },
      fontFamily: {
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
        sans: ['Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
}
