/** @type {import('@sveltejs/kit').Config} */
export default {
  kit: {
    prerender: {
      handleHttpError: ({ path, referrer, message }) => {
        if (
          path === '/poa-legal/dbt' ||
          path.startsWith('/poa-legal/dbt/') ||
          (referrer && referrer.startsWith('/poa-legal/dbt'))
        ) {
          return;
        }
        throw new Error(message);
      }
    }
  }
};
