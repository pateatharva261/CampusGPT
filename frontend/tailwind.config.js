/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: { ink: '#09090B', surface: '#FAFAFA', line: '#E4E4E7', muted: '#626267' },
    },
  },
}
