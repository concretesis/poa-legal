import { buildMailto } from './emailTemplates.js';
import { CONTACT_EMAIL, SITE_NAME, SITE_ORIGIN } from './site.js';

/** Link de e-mail com a página já preenchida. Só o endereço, sem os filtros escolhidos. */
export function buildErrorReport(pathname) {
	return buildMailto({
		to: CONTACT_EMAIL,
		subject: `Erro no ${SITE_NAME}`,
		body: `Página: ${SITE_ORIGIN}${pathname}\n\nO que está errado:\n\n\nLink do documento oficial, se tiver:\n`
	});
}
