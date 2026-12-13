const postcssConfig = {
  // The default Turbopack build processes Tailwind with its dedicated loader.
  plugins: process.env.FIREPLOY_CPANEL_BUILD === "1" ? { "@tailwindcss/postcss": {} } : {},
};

export default postcssConfig;
