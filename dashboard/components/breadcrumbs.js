// Nomes das páginas na trilha ("Início › Votações"). A trilha do Evidence escreve
// "Home" em inglês e, conforme a navegação, usa o endereço sem acento.
export const PAGE_NAMES = {
	vereadores: 'Vereadores',
	partidos: 'Partidos',
	votacoes: 'Votações',
	escreva: 'Escreva para a Câmara',
	'como-funciona': 'Como funciona',
	sobre: 'Sobre e metodologia'
};

// Em um perfil, o último item é a lista: o nome já está no título da página.
export function buildTrail(pathname) {
	const [section, ...rest] = pathname.split('/').filter(Boolean);
	const name = PAGE_NAMES[section];
	if (!name) return [];
	return [
		{ name: 'Início', href: '/' },
		{ name, href: rest.length > 0 ? `/${section}` : null }
	];
}
