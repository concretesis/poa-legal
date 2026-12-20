// Endereço público do site. Prévias de link precisam de endereço completo.
// Ao trocar de domínio, mude aqui e em Settings > Pages do repositório.
export const SITE_ORIGIN = 'https://poalegal.concretesis.dev';
export const SITE_NAME = 'POA Legal';

// E-mail público para avisos de erro, exibido no fim de todas as páginas.
// Vazio, o aviso não aparece no site.
export const CONTACT_EMAIL = 'contato@concretesis.dev';

// Dados estruturados (schema.org): liga o site à Concretesis para os buscadores. O @id é
// o mesmo usado em concretesis.dev.
export const siteJsonLd = {
	'@context': 'https://schema.org',
	'@type': 'WebSite',
	'@id': `${SITE_ORIGIN}/#website`,
	url: `${SITE_ORIGIN}/`,
	name: SITE_NAME,
	inLanguage: 'pt-BR',
	publisher: {
		'@type': 'Organization',
		'@id': 'https://concretesis.dev/#organization',
		name: 'Concretesis',
		url: 'https://concretesis.dev'
	}
};
