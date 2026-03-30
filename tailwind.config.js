/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./main.js",
  ],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: '#1A202C',
          light: '#2D3748',
          dark: '#171923',
        },
        teal: {
          DEFAULT: '#38B2AC',
          light: '#4FD1C5',
          dark: '#2C7A7B',
        },
      },
      borderRadius: {
        'xl': '12px',
        '2xl': '16px',
        '3xl': '24px',
      },
    },
  },
  plugins: [],
}
