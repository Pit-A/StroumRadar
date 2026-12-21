import adapter from '@sveltejs/adapter-static';

/** @type {import('@sveltejs/kit').Config} */
const config = {
  kit: {
    adapter: adapter({
      pages: 'build',
      assets: 'build',
      fallback: undefined,
      precompress: false,
      strict: true
    }),
    paths: {
      // Set by the deploy workflow for project sites (/<repo>); empty for
      // user/organisation sites (<user>.github.io).
      base: process.env.BASE_PATH || ''
    }
  }
};

export default config;
