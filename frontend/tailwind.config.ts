import type { Config } from 'tailwindcss';

const config: Config = {
  content: ['./app/**/*.{ts,tsx}', './components/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        base: '#07060b',
        card: '#12101a',
        edge: '#241f35',
        ink: '#f4f2fb',
        mute: '#9a93b5',
        grape: '#7c3aed',
        grape2: '#9d6bff',
        lime: '#a3e635',
      },
      borderRadius: { '3xl': '1.5rem' },
    },
  },
  plugins: [],
};
export default config;
