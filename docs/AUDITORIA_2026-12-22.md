# Auditoria da consolidação de dados — 22/12/2026

Escopo: dados coletados até 19/12/2026 (gastos e vereadores, até 17/12), o warehouse local, o site no ar e as fontes oficiais consultadas em 22/12. Nenhum dado ou código foi alterado; este arquivo é a única mudança no repositório.

## Resumo

- **Faltas estão certas.** Os 22 PDFs mensais, baixados de novo, dão os mesmos registros do banco, sem nenhuma diferença.
- **Votações estão incompletas.** Faltam 8 votações de projetos e emendas anteriores à última coleta (279 registros de voto). A causa provável é a paginação do portal, que repete linhas entre páginas.
- **O ranking de leis por partido está errado.** O PP aparece em 1º, com 12 leis. Seis delas são de quando Marcos Felipi estava no Cidadania. Pela filiação na data, o PP tem 6 e o MDB lidera, com 9.
- **O site chama de "matéria rejeitada" votações de veto.** Das 30 rejeitadas, 12 são sobre vetos.
- **Boa parte dos números do pedido não é a que o site publica.** Ver a próxima seção.

## Correções feitas depois da auditoria (22/12/2026)

- **A1, A3 e A4 corrigidos**, com testes, no código e nos dados locais; o site no ar só muda na próxima publicação. Até 19/12 há 76 votações válidas: 36 aprovadas, 21 rejeitadas e 19 sobre vetos. O restante deste documento descreve a situação anterior.
- A1 ficou diferente do sugerido: reler a listagem não recupera nada, porque ela perde sempre as mesmas votações. A coleta agora consulta a página de cada número ausente.
- **A6 corrigido**, com testes. O caso era pior do que o descrito: a situação vinha da última listagem em que cada pessoa apareceu, então a coleta de 22/12 daria 38 em exercício, não 36. Agora são 35, com Rafael Fleck licenciado e o MDB com 3. A regra usa o "Substituindo" da própria listagem; um afastamento aberto em conflito com ela só gera aviso.
- Achado novo, também corrigido: 16 votações de veto e 1 de mensagem retificativa eram contadas como emenda.

## Números do pedido × números publicados

| Item | No pedido | No site ou no banco | Situação |
|---|---|---|---|
| Registros de efetividade | 1.509 "faltas" | 1.509 registros | O total confere, o rótulo não: inclui 609 de licença e 412 de justificativa |
| Não justificadas / justificadas | 195 / 1.314 | 488 linhas de falta (410 em plenário, 78 em comissão) | Não reproduz |
| Faltas em sessão | — | 469 no período; 253 em 2026 | Há dias com mais de uma sessão |
| Proposições | 2.259 | 2.259 | Confere |
| PLL / IND / PDL / PR / PELO | 1.057 / 561 / 219 / 167 / 90 | 1.245 / 121 / 0 / 241 / 10 | Não reproduz. A busca oficial por PDL de 2025 e 2026 volta vazia |
| Viraram lei | 206 | 445 (336 de 2025, 109 de 2026) | Não reproduz |
| Gastos de gabinete | R$ 5.214.583,37 até set/2026 | R$ 1.952.075,08 até dez/2026 (R$ 717.900,55 em 2026) | Não reproduz |
| Indenização de transporte | R$ 1.022.935,20 | R$ 1.297.914,07, **dentro** do total | Não reproduz |
| Média por gabinete/mês | R$ 6.111,64 | Não é publicada. Em 2026 seria R$ 1.705 (421 gabinetes-mês) | Não reproduz |
| Votações / projetos / votos | 85 / 65 / 2.464 | 71 / 48 / 2.464 | Só os votos conferem |
| Cadeiras / pessoas / partidos | 38 / 42 / 14 | 35 cadeiras; 38 é a listagem com 3 licenciados; 83 pessoas em `dim_vereador` | Não reproduz |
| Concordância entre partidos; soma 39 | citadas | Não existem no site nem no código | Não se aplica |

Os valores de gastos do pedido também não aparecem no histórico do git. Não sei de onde vieram os números que não reproduzem. A auditoria usa os números realmente publicados.

## Achados

### A1. Faltam 8 votações nominais — muda número publicado e ranking

- **Evidência:** a listagem oficial (`votacoes?filtro=nominais`), lida duas vezes por 14 páginas, trouxe 280 linhas e só 259 votações distintas nas duas leituras. As linhas repetidas empurram outras para fora. Ausentes do banco: 18884, 18885, 18889, 18892 (04/11), 18972 (02/12), 19042 (14/12), 19069 e 19076 (16/12). Todas têm CSV oficial. A 19076 nem apareceu na listagem: só foi achada pela lacuna na numeração.
- **Causa provável:** ordenação instável do portal entre votações da mesma data. O coletor (`src/cmpa/sources/votacoes.py`) confia em uma única leitura, e uma votação perdida não gera erro.
- **Publicado × conferido:** 71 × 79 votações; 2.464 × 2.743 votos.
- **Correção:** repetir a leitura até o conjunto de IDs estabilizar, consultar as lacunas de ID dentro de cada sessão e avisar quando a página repetir votações.
- **Teste:** fixture com duas páginas que repetem uma linha e omitem outra; a coleta deve recuperar a omitida ou falhar.

### A2. Produção do ano inteiro vai para o último partido — muda ranking

- **Evidência:** `mart_producao_legislativa.sql` escolhe o partido por `ultima_data_no_ano`. Marcos Felipi foi do Cidadania até 31/03/2026 e está no PP desde 01/04. Faltas e gastos são atribuídos mês a mês e estão certos em 2026.

| Partido, 2026 | Publicado (proposições / leis) | Pela filiação na data |
|---|---|---|
| PP | 87 / **12** (1º em leis) | 80 / **6** |
| Cidadania | 0 / 0 | 7 / 6 |
| MDB | 96 / 9 | 96 / **9** (1º em leis) |

- **Correção:** resolver o partido pela data de protocolo de cada proposição, antes de agregar.
- **Teste:** quem muda de partido no meio do ano deve ter as proposições divididas entre as duas siglas.

### A3. Vetos contados como matéria rejeitada — muda número publicado

- **Evidência:** `dim_votacao.sql` classifica só pelo texto do resultado. São 12 votações de veto em "rejeitado" e 1 em "aprovado" (18803). A própria página diz que vetos ficam em "Outro desfecho".
- **Publicado × conferido, nas 71:** aprovadas 35 × 34; rejeitadas 30 × 18. Com as 8 que faltam e sem as 3 inválidas (A4): 36 aprovadas, 21 rejeitadas e 19 sobre vetos.
- **Correção:** criar a categoria "veto" a partir do título.
- **Teste:** nenhum título com "VETO" pode ter `resultado_categoria` aprovado ou rejeitado.

### A4. Chamada de quórum e votações nulas entram como voto — muda número publicado

- **Evidência:** a votação 18749 tem resultado "CHAMNADA PARA OD": 25 presenças viraram 25 votos "sim". As 18835 e 18950 são "VOTAÇÃO NULA".
- **Efeito:** a participação geral é 76,1%; sem as três e com as 8 que faltam, 76,7%. A mediana vai de 79% para 80%. Hamilton Sossmeier passa de 63% para 57%.
- **Correção:** excluir as três das contagens de participação e de votos.
- **Teste:** resultado fora da lista conhecida (aprovado, rejeitado, veto) falha ou fica de fora.

### A5. Troca de partido falsa — muda número publicado

- **Evidência:** `/partidos` publica "Maristela Maffei, PCdoB → PT, 11/03/2026". Em 09/03 os anais trazem as duas siglas, e a lista oficial de presença daquele mesmo dia já traz PT. É erro de transcrição.
- **Correção:** exigir confirmação da lista de presença ou da votação antes de abrir um novo período de filiação.
- **Teste:** período de filiação com menos de 7 dias, vindo só dos anais, gera aviso.

### A6. "Em exercício" pode incluir quem está licenciado — muda número publicado

- **Evidência:** Rafael Fleck aparece como "Titular", mas está licenciado desde 18/11/2026 (relatório de novembro e `seed_afastamentos.csv`). A listagem da Câmara o mantém entre os titulares junto do suplente, Idenir Cecchim. Alexandre Bobadra votou em 16/12 e não estava na listagem coletada em 17/12.
- **Publicado × conferido:** o total de 35 bate por compensação. O MDB aparece com 4 em exercício e deveria ter 3.
- **Risco próximo:** em 22/12 a listagem oficial mostra 36 nomes em exercício. A próxima coleta publicaria 36 vereadores numa Câmara de 35.
- **Correção:** tratar como licenciado quem é citado em "Substituindo X" ou tem afastamento aberto.
- **Teste:** no máximo 35 em exercício, e nenhum deles com afastamento aberto.

### A7. Participação de quem preside — só apresentação

- **Evidência:** Moisés Barboza aparece em penúltimo, com 37%. Os relatórios de 2026 o tratam como presidente. Ele tem 24 "Não votou" e 15 "Representação externa" em 71 registros.
- **Limite:** não confirmei a regra do voto do presidente, porque o Regimento oficial responde 403. Ele votou em 26 votações, nenhuma empatada, então votar só em caso de empate não explica os números.
- **Correção:** avisar na página que a presidência afeta a participação. Avaliar também tirar "justificado" e "representação externa" do denominador, já que o site diz que não são faltas.
- **Teste:** justificativa e representação externa não reduzem a participação, se essa regra for adotada.

### A8. Coautoria dentro do mesmo partido conta mais de uma vez — muda ranking

- **Evidência:** em 2026 o PL tem 100 autorias e 84 proposições distintas; o PP, pela filiação na data, 80 e 69; o Novo, 39 e 34. A metodologia explica a regra, mas o gráfico se chama "Proposições por partido".
- **Efeito:** o PL sai do 2º para o 4º lugar.
- **Correção:** contar proposições distintas por partido ou mudar o título para "autorias".
- **Teste:** o total do partido é igual ao número de proposições distintas.

### A9. Ano anterior à primeira evidência herda o partido atual — só apresentação

- **Evidência:** as filiações começam em agosto de 2025. De janeiro a julho de 2025, Marcos Felipi sai como PP em `mart_efetividade_vereador` e `mart_gastos_vereador`. As páginas de partido usam só 2026; o erro fica nos Parquets públicos.
- **Correção:** estender o primeiro partido conhecido para trás.
- **Teste:** antes da primeira evidência vale o primeiro partido, não o atual.

### A10. Dois estornos divergem do portal — muda número publicado, efeito pequeno

- **José Freitas, 03/2025:** o estorno 401812 (R$ 2.323,05) não tem categoria e some no join por categoria. O site publica R$ 8.784,90, igual ao portal; a soma dos lançamentos dá R$ 6.461,85.
- **Atena, 08/2026:** a fonte tem um estorno de R$ 20 duplicado. O site publica R$ 1.794,40 no ano; o portal, R$ 1.831,30. Ela continua com o menor gasto positivo.
- **Correção:** adotar um critério único. O mais simples é usar o total do portal e mostrar a diferença.
- **Teste:** `total_mes_vereador` = `gastos_mes_portal`, com lista de exceções conhecidas.

### A11. Possíveis lacunas em leis e pessoas — só apresentação

- O PLCE 3/2026 está arquivado e aprovado, com redação final, mas sem o documento da lei. Pode ser uma lei a menos na conta; não confirmei.
- As Leis "13.538/26" e "13.539/26" (PLE 9 e 10/2026) fogem da sequência. Parece erro de digitação da Câmara.
- Zuleica da Silva Di Franco tem perfil de vereadora, mas só aparece como autora do processo 142788. Não encontrei registro de mandato.
- **Correção:** revisar os três à mão. **Teste:** pessoa sem presença, voto, gasto ou efetividade gera aviso.

## O que foi conferido e está certo

**Identidade.** Não achei pessoa duplicada nem duas pessoas fundidas entre as 83; a busca por semelhança só apontou homônimos parciais. Nenhum mês passa de 35 cadeiras devidas (varia de 33,2 a 35,0). Suplentes de passagem ficam fora dos destaques de faltas.

**Faltas.** Li os PDFs como imagem, sem o parser. Os 15 casos conferem:

| Vereador | 03/2025 | 11/2025 | 11/2026 |
|---|---|---|---|
| Giovane Byl (mais faltas) | ext. 12 e 26 | nada | ord. 4, 9, 11, 16, 18, 23, 25; ext. 4, 11, 18 (duas); comissão 18 |
| Idenir Cecchim (suplente) | comissão 11 | nada | licença 30 |
| Marcos Felipi (trocou de partido) | comissão 12 e 26 | justificativa 16 a 18 (via adendo) | licença 16 a 19 |
| Natasha Ferreira (intermediária) | ext. 12 | licença 17 a 20 | licença 18 a 20 |
| Gilson Padeiro (zero em 2026) | comissão 26 | nada | nada |

- Os 9 adendos batem com a seed.
- A categoria ambígua é "Representação Externa/Justificativa": o PDF junta as duas numa coluna, e o site segue o PDF. Não dá para separá-las.
- Só um dia tem falta e justificativa juntas (Jessé Sangalli, 25/11/2026), e uma nota do relatório explica. Só um dia tem licença e justificativa (Jonas Reis, 30/11/2026). Cada sessão entra em uma situação só.
- Das 253 faltas de 2026, 180 são em sessões extraordinárias. O art. 227 prevê desconto pela Ordem do Dia de segundas e quartas. Vale mostrar os dois tipos separados.

**Gastos.** Dos 842 gabinetes-mês, 840 batem com o total da API; os outros dois estão em A10. Nenhum lançamento repete ID. Há 137 grupos de débitos iguais no mesmo mês (R$ 7.482,42), quase todos cópias com IDs diferentes: não há prova de erro. Amostra de 2026 contra a API em 22/12:

| Gabinete | Publicado | API | Resultado |
|---|---:|---:|---|
| Alexandre Bublitz | 15.549,37 | 15.549,37 | Confere em todas as categorias |
| José Freitas | 52.694,72 | 52.714,87 | R$ 20,15 de reprografia, diferença posterior à coleta |
| Atena | 1.794,40 | 1.831,30 | Ver A10 |

- O ranking não é normalizado por meses de mandato, mas a ordem dos sete primeiros não muda quando se divide pelos meses com cota.
- O "uso médio da cota" (14,8%) só conta meses com débito. Com todos os meses seria 12,4%. O rótulo avisa.
- Nenhum mês passa de 1.900 km.

**Proposições.** Não há número repetido. Na exportação oficial de PLL não falta nenhum no banco, exceto cinco protocolados depois da coleta (561 a 565/2026). "Virou lei" exige documento de Lei ou Lei Complementar na ficha; resoluções ficam de fora. Em 11 fichas abertas, autor, tipo, link e norma conferem. A situação mudou em uma, o PLL 277/2025, depois da coleta. O status da Câmara é pouco confiável: há leis publicadas em processos ainda "PARA PARECER".

**Votações.** Não há voto duplicado, e ausência não vira abstenção (199 ausentes, 331 "não votou", 16 abstenções). As contagens batem com a listagem em todas as votações comparadas.

**Concordância entre partidos (não publicada).** Se for publicada, a amostra por par vai de 1 a 67 votações, com mediana de 59. Dos 77 pares, 14 têm menos de 30: os 11 do Cidadania (uma votação só) e PDT com PODE (24), PSDB (28) e PCdoB (29). Os demais pares do PDT têm de 31 a 33 e margem de 10 a 17 pontos. Sugiro não publicar abaixo de 30.

## Testes

| Suíte | Resultado |
|---|---|
| pytest | 173 passaram |
| Dashboard (`node --test`) | 131 passaram |
| dbt (cópia do warehouse) | 475 passaram, 1 aviso: 6 meses de gasto fora do padrão |

As suítes conferem o parser e a coerência interna. Nenhuma cobre: coleta completa diante de paginação instável (A1), partido na data da proposição (A2), classificação de vetos e votações inválidas (A3, A4), filiações falsas (A5), limite de 35 em exercício (A6), contagem distinta por partido (A8), partido antes da primeira evidência (A9) ou total igual ao do portal (A10).

## Veredito por domínio

| Domínio | Veredito | Justificativa |
|---|---|---|
| Faltas | **Sólido** | Reextração idêntica nos 22 PDFs e 15 de 15 casos conferidos a olho. |
| Gastos | **Sólido com ressalvas** | 840 de 842 meses batem com a API; restam dois estornos sem critério único. |
| Proposições | **Sólido com ressalvas** | Os registros conferem, mas o ranking por partido está errado. |
| Votações | **Não confiável** | Faltam 8 de 79 votações, e vetos e chamadas entram na conta errada. |
| Identidade | **Sólido com ressalvas** | Pessoas bem resolvidas; há uma troca de partido falsa e um licenciado como titular. |

Ordem sugerida: A1, A2, A3 com A4, A6 (antes da próxima coleta) e A5.

## Limites desta auditoria

- A votação 18926 (requerimento de licença, sem número de processo) fica fora do escopo declarado e o CSV oficial dela responde erro 500. Não a contei entre as 8.
- Não li o Regimento nem comparei com um cadastro oficial histórico: a Câmara publica só a listagem atual.
- Comparei a numeração com a exportação oficial só para PLL. Nos outros tipos, verifiquei apenas as lacunas.
- Os gastos de 2025 foram conferidos contra o total informado nos arquivos já coletados, não contra uma nova consulta.

## Anexo — pessoas, período e condição

"Titular" é quem está na Tabela I (a principal) dos relatórios, menos os cinco suplentes que também aparecem nela: Idenir Cecchim, Alexandre Bobadra, Luky Vieira, Tovi e Barbara Penna. A filiação só tem evidência a partir de agosto de 2025. O período vai até novembro de 2026 e não inclui janeiro de 2026, que não tem relatório. José Vendruscollo votou em 09/12/2026, mês ainda sem relatório.

| Pessoa | Partido(s) observados | Condição | Primeiro mês | Último mês | Meses com sessão no mandato | Sessões no mandato |
|---|---|---|---|---|---:|---:|
| Aldacir Oliboni | PT | titular | 01/2025 | 11/2026 | 22 | 249 |
| Alexandre Bublitz | PT | titular | 01/2025 | 11/2026 | 22 | 249 |
| Atena | PSOL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Carlo Carotenuto | REPUBLICANOS | titular | 01/2025 | 11/2026 | 22 | 249 |
| Cláudia Araújo | PSD | titular | 01/2025 | 11/2026 | 22 | 249 |
| Comandante Nádia | PL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Coronel Ustra | PL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Erick Dênil | PCdoB | titular | 01/2025 | 11/2026 | 22 | 249 |
| Gilson Padeiro | PSDB | titular | 01/2025 | 11/2026 | 22 | 249 |
| Giovani Culau e Coletivo | PCdoB | titular | 01/2025 | 11/2026 | 22 | 249 |
| Grazi Oliveira | PSOL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Hamilton Sossmeier | PODE | titular | 01/2025 | 11/2026 | 22 | 249 |
| Idenir Cecchim | MDB | suplente (listagem oficial) | 01/2025 | 11/2026 | 22 | 249 |
| Jessé Sangalli | PL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Jonas Reis | PT | titular | 01/2025 | 11/2026 | 22 | 249 |
| José Freitas | REPUBLICANOS | titular | 01/2025 | 11/2026 | 22 | 249 |
| Juliana de Souza | PT | titular | 01/2025 | 11/2026 | 22 | 249 |
| Karen Santos | PSOL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Marcelo Bernardi | PSDB | titular | 01/2025 | 11/2026 | 22 | 249 |
| Marcos Felipi | CIDADANIA → PP | titular | 01/2025 | 11/2026 | 22 | 249 |
| Mariana Lescano | PP | titular | 01/2025 | 11/2026 | 22 | 249 |
| Mauro Pinheiro | PP | titular | 01/2025 | 11/2026 | 22 | 249 |
| Moisés Barboza | PSDB | titular | 01/2025 | 11/2026 | 22 | 249 |
| Márcio Bins Ely | PDT | titular | 01/2025 | 11/2026 | 22 | 249 |
| Natasha Ferreira | PT | titular | 01/2025 | 11/2026 | 22 | 249 |
| Pedro Ruas | PSOL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Psicóloga Tanise Sabino | MDB | titular | 01/2025 | 11/2026 | 22 | 249 |
| Ramiro Rosário | NOVO | titular | 01/2025 | 11/2026 | 22 | 249 |
| Roberto Robaina | PSOL | titular | 01/2025 | 11/2026 | 22 | 249 |
| Tiago Albrecht | NOVO | titular | 01/2025 | 11/2026 | 22 | 249 |
| Vera Armando | PP | titular | 01/2025 | 11/2026 | 22 | 249 |
| Giovane Byl | PODE | titular | 01/2025 | 11/2026 | 22 | 248 |
| Fernanda Barth | PL | titular | 01/2025 | 11/2026 | 17 | 178 |
| Gilvani o Gringo | REPUBLICANOS | titular | 01/2025 | 12/2025 | 12 | 132 |
| Rafael Fleck | MDB | titular | 01/2025 | 11/2026 | 12 | 132 |
| Professor Vitorino | MDB | titular | 02/2026 | 11/2026 | 10 | 117 |
| Professor Tovi | REPUBLICANOS | suplente e tabela I | 01/2025 | 11/2026 | 10 | 108 |
| Alexandre Bobadra | PL | suplente e tabela I | 05/2025 | 07/2026 | 10 | 77 |
| Luky Vieira | REPUBLICANOS | suplente e tabela I | 05/2025 | 07/2026 | 9 | 35 |
| Paulo Brack | PSOL | suplente | 05/2025 | 08/2026 | 7 | 32 |
| Matheus Schilling | NOVO | suplente | 10/2025 | 07/2026 | 2 | 23 |
| Jane Pilar | PT | suplente (listagem oficial) | 01/2025 | 11/2026 | 7 | 18 |
| Júlia Bueno Zardo | NOVO | suplente | 04/2026 | 04/2026 | 1 | 15 |
| Marcelo Sgarbossa | REDE | suplente | 01/2025 | 05/2026 | 6 | 13 |
| Cassiá Carpes | CIDADANIA | suplente | 02/2026 | 05/2026 | 3 | 12 |
| Matheus Xavier | PSDB | suplente (listagem oficial) | 02/2025 | 10/2026 | 5 | 9 |
| Fabiano Rheinheimer | não informado | suplente | 02/2025 | 04/2025 | 3 | 7 |
| Coletivo Cuca Congo | PCdoB | suplente | 11/2025 | 09/2026 | 4 | 6 |
| Mari Pimentel | não informado | suplente | 03/2025 | 06/2025 | 2 | 6 |
| Paulo Figueiró Sobrinho | PL | suplente | 11/2025 | 11/2026 | 2 | 6 |
| Yuri Ferrer | PDT | suplente | 05/2025 | 10/2025 | 3 | 6 |
| Dani Morethson | não informado | suplente | 06/2025 | 07/2025 | 2 | 5 |
| Maristela Maffei | PCdoB → PT | suplente | 03/2026 | 03/2026 | 1 | 5 |
| Abgail Pereira | PCdoB | suplente | 03/2025 | 03/2026 | 2 | 4 |
| Amanda Rodrigues | PDT | suplente | 03/2026 | 03/2026 | 1 | 4 |
| André Luiz de Mello Machado | não informado | suplente | 01/2025 | 01/2025 | 1 | 4 |
| Aninha do IAPI | CIDADANIA | suplente | 11/2026 | 11/2026 | 1 | 4 |
| Beta Fontana | não informado | suplente | 03/2025 | 03/2025 | 1 | 4 |
| Cinthia Bordini | PV | suplente | 03/2026 | 03/2026 | 1 | 4 |
| Jackson Carvalho | REPUBLICANOS | suplente | 04/2026 | 04/2026 | 1 | 4 |
| Luiz Jacomini | PDT | suplente | 11/2025 | 12/2025 | 2 | 4 |
| Luís Fernando Rosa | PDT | suplente | 08/2026 | 08/2026 | 1 | 4 |
| Suci Sarandi | MDB | suplente | 01/2025 | 01/2025 | 1 | 4 |
| Déia Nagelstein | REPUBLICANOS | suplente | 03/2025 | 07/2026 | 2 | 3 |
| Fernanda Leite | MDB | suplente | 07/2026 | 07/2026 | 1 | 3 |
| Josiane França | PT | suplente | 11/2026 | 11/2026 | 1 | 3 |
| Lidonei da Rosa Santos | PT | suplente | 11/2026 | 11/2026 | 1 | 3 |
| Luciano Marcantônio | não informado | suplente | 10/2025 | 10/2025 | 1 | 3 |
| Mônica Leal | não informado | suplente | 04/2025 | 05/2025 | 1 | 3 |
| Prof. Alex Fraga | PSOL | suplente | 07/2026 | 07/2026 | 1 | 3 |
| Alessandro Boneca | PDT | suplente | 05/2026 | 05/2026 | 1 | 2 |
| Brunno Mattos | não informado | suplente | 08/2025 | 08/2025 | 1 | 2 |
| Débora Garcia | não informado | suplente | 03/2025 | 03/2025 | 1 | 2 |
| Everton Gimenis | PT | suplente | 05/2026 | 05/2026 | 1 | 2 |
| Márcio Chagas | PT | suplente | 11/2025 | 11/2025 | 1 | 2 |
| Pérola Sampaio | PT | suplente | 11/2025 | 11/2025 | 1 | 2 |
| Tina Noronha | NOVO | suplente | 08/2025 | 08/2025 | 1 | 2 |
| Arlei Romeiro | não informado | suplente | 04/2025 | 04/2025 | 1 | 1 |
| Barbara Penna | PP | suplente (Tabela I) | 11/2026 | 11/2026 | 1 | 1 |
| Fran Rodrigues | não informado | suplente | 01/2025 | 01/2025 | 1 | 1 |
| Marcos Todt | PSOL | suplente | 06/2026 | 06/2026 | 1 | 1 |
| José Vendruscollo | não informado | fora dos relatórios | — | — | — | — |
| Zuleica da Silva Di Franco | não informado | fora dos relatórios | — | — | — | — |
