import { defineConfig } from 'astro/config';
import vercel from '@astrojs/vercel';

// La tienda se despliega en Vercel con renderizado por página: el catálogo es
// estático (prerender) y las rutas de checkout/confirmación se renderizan en
// el servidor. La URL de la pasarela de DistribuRed se inyecta por variable de
// entorno (PUBLIC_API_BASE para el navegador, API_BASE para el servidor).
export default defineConfig({
  output: 'static',
  adapter: vercel(),
  server: { port: 4321 },
});
