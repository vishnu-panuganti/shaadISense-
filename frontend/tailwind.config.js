/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#17202a',
        cream: '#fdf8f2',
       rose: '#b44768',
        emerald: '#1f8a70',
      },
    },
  },
  plugins: [],
}
