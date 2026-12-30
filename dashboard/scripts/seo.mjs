// Acabamento para os buscadores, depois do "evidence build": idioma e título do HTML,
// sitemap.xml e robots.txt. O modelo de HTML do Evidence é fixo (lang="en") e o <title>
// dele repete o nome curto do menu, por isso o ajuste é feito aqui.
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join, sep } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CF_ANALYTICS_TOKEN, SITE_ORIGIN } from '../components/site.js';

// Telas internas do Evidence e documentação técnica: fora da busca.
const PRIVATE_SECTIONS = new Set(['api', 'dbt', 'explore', 'settings']);

export function routesFrom(files) {
	return files
		.filter((file) => file === 'index.html' || file.endsWith('/index.html'))
		.map((file) => `/${file.slice(0, -'index.html'.length)}`)
		.filter((route) => !PRIVATE_SECTIONS.has(route.split('/')[1]))
		.sort();
}

export function sitemapXml(origin, routes) {
	const urls = routes.map((route) => `  <url><loc>${origin}${route}</loc></url>`).join('\n');
	return `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls}\n</urlset>\n`;
}

export function robotsTxt(origin) {
	return `User-agent: *\nAllow: /\n\nSitemap: ${origin}/sitemap.xml\n`;
}

// Os gráficos só são desenhados no navegador; até lá, o Evidence deixa um "Loading..." oculto.
// A legenda visível de cada gráfico (ChartNote.svelte) aponta para a tabela com os números.
const LOADING = /<span class="sr-only"[^>]*>Loading\.\.\.<\/span>/g;

// No navegador, pages/+layout.svelte repete a troca do título depois da hidratação.
export function finishHtml(html) {
	if (!html.includes('<html lang="en">')) throw new Error('seo: <html lang="en"> não encontrado; o Evidence mudou o modelo?');
	const title = html.match(/<meta property="og:title" content="([^"]*)"/)?.[1];
	if (!title) throw new Error('seo: og:title não encontrado');
	return html
		.replace('<html lang="en">', '<html lang="pt-BR">')
		.replace(/<title>[^<]*<\/title>/, () => `<title>${title}</title>`)
		.replace(LOADING, '');
}

// Contador de visitas do Cloudflare. Entra só no build, para não contar o "npm run dev".
export function withAnalytics(html, token) {
	if (!token) return html;
	if (!/^[0-9a-f]{32}$/.test(token)) throw new Error('seo: token do Cloudflare Web Analytics inválido');
	const end = html.lastIndexOf('</body>');
	if (end < 0) throw new Error('seo: </body> não encontrado');
	const beacon = `<script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='${JSON.stringify({ token })}'></script>`;
	return html.slice(0, end) + beacon + html.slice(end);
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
	const buildDir = fileURLToPath(new URL('../build/', import.meta.url));
	const files = readdirSync(buildDir, { recursive: true }).map((file) => file.split(sep).join('/'));
	const routes = routesFrom(files);
	if (routes.length === 0) throw new Error('seo: nenhuma página em build/');

	for (const route of routes) {
		const file = join(buildDir, route, 'index.html');
		writeFileSync(file, withAnalytics(finishHtml(readFileSync(file, 'utf8')), CF_ANALYTICS_TOKEN));
	}
	writeFileSync(join(buildDir, 'sitemap.xml'), sitemapXml(SITE_ORIGIN, routes));
	writeFileSync(join(buildDir, 'robots.txt'), robotsTxt(SITE_ORIGIN));
	console.log(`seo: ${routes.length} páginas no sitemap`);
}
