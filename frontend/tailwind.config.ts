import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./app/**/*.{js,ts,jsx,tsx}', './components/**/*.{js,ts,jsx,tsx}', './utils/**/*.{js,ts,jsx,tsx}'],
  safelist: [
    'border-emerald-200',
    'bg-emerald-50',
    'text-emerald-700',
    'text-emerald-900',
    'focus:border-emerald-300',
    'focus:ring-emerald-100',
    'bg-emerald-500',
    'border-amber-200',
    'bg-amber-50',
    'text-amber-700',
    'text-amber-900',
    'focus:border-amber-300',
    'focus:ring-amber-100',
    'bg-amber-500',
    'border-rose-200',
    'bg-rose-50',
    'text-rose-700',
    'text-rose-900',
    'focus:border-rose-300',
    'focus:ring-rose-100',
    'bg-rose-500',
  ],
  theme: {
    extend: {
      colors: {
        brand: '#0B3C5D',
        accent: '#F4A259',
        ink: '#1B1B1E'
      }
    },
  },
  plugins: [],
};

export default config;
