import assert from 'node:assert/strict';
import { test } from 'node:test';
import { finishHtml, withAnalytics, robotsTxt, routesFrom, sitemapXml } from '../scripts/seo.mjs';

const ORIGIN = 'https://exemplo.test';

test('sitemap lista as páginas públicas, com barra no fim, sem as telas internas do Evidence', () => {
	const routes = routesFrom([
		'index.html',
		'votacoes/index.html',
		'vereadores/index.html',
		'vereadores/abgail-pereira/index.html',
		'explore/console/index.html',
		'settings/index.html',
		'dbt/index.html',
		'404.html'
	]);
	assert.deepEqual(routes, ['/', '/vereadores/', '/vereadores/abgail-pereira/', '/votacoes/']);

	const xml = sitemapXml(ORIGIN, routes);
	assert.match(xml, /^<\?xml version="1.0" encoding="UTF-8"\?>\n<urlset /);
	assert.match(xml, /<loc>https:\/\/exemplo\.test\/vereadores\/abgail-pereira\/<\/loc>/);
	assert.equal(xml.match(/<url>/g).length, routes.length);
});

test('robots.txt libera o site e aponta o sitemap', () => {
	assert.equal(robotsTxt(ORIGIN), 'User-agent: *\nAllow: /\n\nSitemap: https://exemplo.test/sitemap.xml\n');
});

test('o HTML sai em português e com o título descritivo da prévia', () => {
	const html = finishHtml(
		'<!doctype html>\n<html lang="en">\n<head><title>Votações</title><meta property="og:title" content="Como votam | POA Legal"></head>'
	);
	assert.match(html, /<html lang="pt-BR">/);
	assert.match(html, /<title>Como votam \| POA Legal<\/title>/);
});

test('o "Loading..." oculto dos gráficos sai do HTML, sem outro texto no lugar', () => {
	const html = finishHtml('<html lang="en"><head><title>x</title><meta property="og:title" content="y"></head><div role="status"><span class="sr-only" data-svelte-h="a">Loading...</span></div>');
	assert.match(html, /<div role="status"><\/div>/);
});

test('HTML fora do formato esperado interrompe o build, em vez de publicar sem ajuste', () => {
	assert.throws(() => finishHtml('<html><head><title>x</title></head></html>'), /lang/);
	assert.throws(() => finishHtml('<html lang="en"><head><title>x</title></head></html>'), /og:title/);
});

test('o contador de visitas entra uma vez, no fim da página, só quando há token', () => {
	const page = '<html><body><p>x</p></body></html>';
	const token = 'a'.repeat(32);
	assert.equal(withAnalytics(page, ''), page);
	assert.equal(
		withAnalytics(page, token),
		`<html><body><p>x</p><script defer src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{"token":"${token}"}'></script></body></html>`
	);
});

test('token malformado ou HTML sem </body> interrompe o build', () => {
	assert.throws(() => withAnalytics('<body></body>', "x'><script>"), /token/);
	assert.throws(() => withAnalytics('<p>x</p>', 'a'.repeat(32)), /body/);
});
