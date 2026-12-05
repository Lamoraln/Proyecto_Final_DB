import { defineConfig } from 'astro/config';
import vercel from '@astrojs/vercel';

// Catálogo y carrito leen el API en cada solicitud. El panel se genera estáticamente.
export default defineConfig({
  output: 'static',
  adapter: vercel(),
  server: { port: 4321 },
});
