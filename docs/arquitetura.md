# Organização do código

O projeto usa funções para regras e transformações no pipeline Python e arquitetura em camadas na API Edge TypeScript. `storage/` contém persistência SQLite (fonte de verdade privada); `api-edge/` + `functions/api/v2/` expõem a API pública v2 (Hono + Zod OpenAPI + Swagger UI) sobre Cloudflare D1 (apenas 15 colunas derivadas, sem `description`); `site/` contém o painel Angular (standalone, signals, `OnPush` e Angular Material) que opera em modelo híbrido: consome os JSONs agregados estáticos da CDN (`/api/resumo.json`, `/api/areas.json`, `/api/tecnologias.json`) e consulta `/api/v2/vagas` no D1 com fallback automático para `/api/vagas-recentes.json`.

| Responsabilidade | Local |
| --- | --- |
| Argumentos e configuração da coleta | `main.py`, `scraper/config.py` |
| Coletores e interpretação de páginas | `scraper/sources/` |
| Transporte, tentativas e contadores HTTP | `scraper/http_client.py` |
| Coordenação das fontes e progresso no terminal | `scraper/pipeline.py`, `scraper/progress.py` |
| Qualidade da coleta e frescor | `scraper/quality.py`, `scripts/collection_health.py` |
| Retomada após interrupção | `scraper/checkpoints.py` |
| Identidade e deduplicação de vagas | `scraper/dedupe.py` |
| Regras, classificação e extração | `scraper/rules/`, classificadores e `scraper/skills.py` |
| Política de descrição e nome da empresa | `scraper/consolidation.py` |
| Pendências e resultados de enriquecimento | `scraper/enrichment_queries.py`, `scraper/enrichment.py` |
| SQLite, esquema e migrações | `storage/database.py`, `storage/schema.sql`, `storage/migrations.py` |
| Estados internos de enriquecimento | `storage/enrichment_state.py` |
| Validação e entrega de snapshots | `storage/snapshots.py`, `scripts/release_snapshot.py` |
| Exportação e publicação do Parquet | `scripts/export_kaggle.py` |
| Sync incremental derivado para Cloudflare D1 | `scripts/sync_d1.py`, `migrations/d1/`, `wrangler.toml` |
| API Edge v2 (Hono, OpenAPI/Swagger, camadas) | `api-edge/`, `functions/api/v2/[[route]].ts` |
| Dados do site, relatório e gráficos | `scripts/export_pages_data.py`, `scripts/report_db.py`, `scripts/export_readme_charts.py` |
| Interface Angular e montagem do Pages | `site/`, `scripts/build_pages.py` (copia `site/dist/tech-skills-br/browser`) |

Os scripts de importação e enriquecimento ainda coordenam parte das regras e da persistência. A separação é incremental; não foi criada uma camada genérica de serviços ou repositórios.

## Fontes e recortes

A rodada padrão consulta dez fontes: Gupy, LinkedIn, Vagas.com, trampos.co,
Sólides, GeekHunter, InfoJobs, Abler, Recrutei e Jobbol. Os termos e filtros
nativos ficam em `scraper/rules/coletores.yml`.

LinkedIn consulta janela dinâmica (`f_TPR`) com ordenação pelas mais recentes: quando o fluxo passa `--state-db`, rodadas seguintes a uma coleta saudável usam 8h (até 6,5h depois), 12h (até 10,5h) ou 24h (até 22h, incluindo o intervalo noturno). Se houver poucos `unfetched_terms` sem erro nem anomalia, a rodada seguinte prioriza esses termos e mantém janela mínima de 24h sem escalar para 48h/72h. Após erro ou anomalia de volume, a janela usa no mínimo 24h e amplia automaticamente para 48h (entre 22h e 46h desde a última rodada saudável, cobrindo um dia inteiro de falhas) ou até o teto seguro de 72h (acima de 46h), priorizando os termos não concluídos. A busca também para antecipadamente a paginação de um termo após duas páginas seguidas cujas vagas elegíveis já estejam no banco.
Sua lista `linkedin.termos_excluidos` omite `analista de integracoes junior`, mantendo `analista de integracao junior`, e `linkedin.grupos_or` combina sinônimos e nichos de menor volume em consultas booleanas `OR` (preservando os sinais de `validacao_de_termos` pela união dos membros). A lista global das outras fontes não muda.
No workflow `daily_scraper.yml`, a coleta (`collect`) roda em um runner próprio e entrega os CSVs e métricas por artefato ao job `scrape-and-update`, que executa consolidação e enriquecimento do LinkedIn (`--limit 40 --delay 2.0`) em outro runner/IP.
InfoJobs usa os últimos três dias. Abler e Recrutei usam a recência do sitemap
no modo diário. Na rodada padrão, a Gupy substitui as frases longas com
senioridade pelas consultas amplas de TI declaradas em `gupy.consultas`
(`coletores.yml`, perfil `tech-broad-v1`), deixando o recorte de nível de entrada
para o filtro de senioridade do pipeline; o coletor limita a paginação à janela
pública de 10.000 itens (`offset < 10.000`), interrompe ao atingir apenas
anúncios anteriores a `2026-01-01` e descarta vagas de fora do Brasil. Essas
janelas, os termos e os tetos de paginação limitam a cobertura; não garantem
observar todos os anúncios.

Cada fonte usa uma sessão HTTP própria em thread independente. Nas demais fontes,
ao receber HTTP 429 na coleta, apenas a fonte afetada faz até duas pausas de cooldown
de 5 minutos por sessão e tenta novamente; na terceira ocorrência (ou quando
o `Retry-After` excede o limite de 5 minutos), a sessão daquela fonte é
interrompida sem esperar mais. No LinkedIn (delay padrão de `2,0s`), o endpoint
`jobs-guest` apresenta `HTTP 429` intermitentes por página/requisição enquanto
outras consultas seguem respondendo `200`; por isso a sessão usa backoff curto e
só interrompe após 5 requisições consecutivas falharem em `429` (ou imediatamente
se o `Retry-After` exceder o limite), preservando as vagas já coletadas de cada
termo e avançando para o próximo. O enriquecimento do LinkedIn segue a mesma
tolerância de até 5 `HTTP 429` consecutivos. Bloqueios definitivos (`401`/`403`)
não são repetidos. Em caso de interrupção ou falha na maioria dos termos, a fonte
registra o erro e os termos pendentes (`unfetched_terms`), e as outras fontes
continuam normalmente.

Jobbol usa uma listagem JSON e lê JSON-LD ou HTML nas páginas públicas de detalhe.
A janela padrão é de três dias, com corte local antes de buscar a descrição.
A listagem pede ordem decrescente de data. Anúncios promovidos podem ficar
fora dessa ordem; uma vaga antiga não encerra a paginação. As quatro buscas
padrão cobrem TI, estágio, trainee e aprendiz. Requisitos técnicos da seção
Observações são preservados antes dos benefícios.

O identificador persistido da Jobbol continua sendo o `jobkey` da listagem.
O coletor usa o `link` informado pela API, conferindo HTTPS, domínio e
compatibilidade com `id_vaga`. Os detalhes podem usar
`candidatos.jobbol.com.br` ou `www.jobbol.com.br`. O parâmetro de cidade usa
`id_cidade` quando o link atual ainda não tem query. O detalhe precisa
confirmar o ID e o título da listagem. Assim, o endereço de consulta pode
usar o novo ID sem mudar a identidade do registro salvo. Buscas da mesma
rodada compartilham o resultado de cada detalhe, inclusive quando há falha.

Respostas `HTTP 410` pontuais no detalhe indicam anúncio já encerrado antes de
sair do cache da listagem e são ignoradas sem erro, mantendo o cache da rodada.
Se nenhum detalhe válido for obtido com ocorrência de `410`, ou se a taxa
atingir pelo menos 5 casos e 20% dos detalhes consultados, o coletor registra
erro. O mesmo critério de proteção vale para registros malformados pontuais na
listagem (sem `jobkey` numérico ou `CARGO` válido): casos isolados são ignorados
com aviso no log, mas a fonte falha se nenhum registro válido vier ou se a taxa
atingir pelo menos 5 casos e 20% da listagem. Respostas `HTTP 404` continuam
gerando erro.

Quando o link está ausente no formato legado, a consulta usa `/vaga/{jobkey}`.
Nesse caso, uma migração para `/vaga/{novo_id}-{slug}` exige também o histórico
de redirecionamento iniciado no endereço solicitado. Divergências geram
diagnóstico do identificador e da URL. Falhas HTTP registram a URL final e a
cadeia de redirecionamentos para permitir a investigação do caminho recebido.

Algumas vagas próprias publicam apenas a navegação no JSON-LD. Quando o
`JobPosting` está ausente, o coletor lê o título, a empresa e as seções de
atividades, requisitos, observações e benefícios no HTML da vaga. O ID da
URL canônica passa pelas mesmas verificações de identidade, título e
redirecionamento. A leitura fica restrita ao corpo do anúncio. Os requisitos
das observações são posicionados antes dos benefícios para a extração de
habilidades. O anúncio lido segue para os filtros normais de TI e nível.

O filtro de relevância combina título e descrição nos casos ambíguos de
Administração e Engenharia. Apoio administrativo com EPIs e plotagens,
suporte a lubrificantes e desenho de chicotes não entram por mencionar TI,
suporte técnico ou um curso de Eletrônica. Atividades de software, redes e
firmware nos mesmos cursos continuam sujeitas às regras técnicas existentes.

A lista `anunciantes_intermediarios`, em `coletores.yml`, vale para todas as
fontes. Ela compara nomes inteiros, sem distinguir caixa ou acentos. O fluxo
comum aplica o filtro antes do enriquecimento e da exportação. Uma menção ou
link de portal na descrição não causa exclusão.

O filtro mantém anúncios coletados na própria fonte. Só exclui republicações
quando a fonte própria também está selecionada. Por exemplo, uma vaga da Abler
na Jobbol é excluída quando Abler participa da rodada. Uma rodada apenas de
Jobbol mantém esse anúncio. A regra não remove o histórico nem garante cobertura
igual entre portais. Os logs e o relatório da coleta informam os descartes.

## Contratos de persistência

- Banco explícito tem precedência sobre a configuração do ambiente.
- Leitores e comandos de manutenção exigem base existente. Criar uma base é responsabilidade da inicialização/importação.
- Conexões habilitam chaves estrangeiras. Uma alteração por vaga no enriquecimento é confirmada inteira ou desfeita.
- Reextração global tem uma transação única, opção de prévia e sincronização por diferenças.
- Ausência de texto novo não autoriza apagar uma descrição válida. Skills são extraídas do texto preservado, incluindo o título conforme a regra atual.
- Checkpoints guardam registros completos e só são confirmados após a gravação durável da saída. Arquivos inválidos são preservados e geram erro.

## Deduplicação

A coleta usa evidências em ordem de força. Primeiro compara `source + external_id`,
URL exata e o identificador da vaga contido no link. A comparação textual é um
fallback conservador: ela só reúne fontes diferentes quando título e empresa são
compatíveis, a cidade é a mesma e as datas de publicação estão separadas por até
sete dias. Local ou data ausente não autoriza a fusão.

Marcas de duas letras, como MV, FI e EY, identificam empresas. Termos curtos
genéricos, como TI e RH, não identificam. IDs diferentes da mesma fonte nunca são
reunidos apenas por texto; isso preserva vagas distintas com o mesmo título em
cidades diferentes.

## Estados de enriquecimento

`enrich_encerrada` é um campo legado: indica que o fluxo deixou o item como resolvido. Pode ser verdadeiro tanto após sucesso quanto após indisponibilidade. **Não significa que a vaga deixou de aceitar candidaturas.** O contrato público do Parquet exporta 15 colunas derivadas, sem o texto bruto `description`.

O SQLite recebe quatro campos internos na migração de esquema:

| Campo | Significado |
| --- | --- |
| `enrichment_status` | `pending`, `legacy_resolved`, `succeeded`, `unavailable` ou `failed` |
| `enrichment_reason` | Motivo observado na tentativa |
| `enrichment_attempted_at` | Data da tentativa registrada |
| `advertisement_status` | Página de detalhes `unknown`, `available` ou `unavailable`; não mede candidaturas abertas |

Um registro antigo resolvido vira `legacy_resolved`, sem inventar motivo, data ou disponibilidade. Falha transitória preserva a última disponibilidade conhecida. A seleção de pendências mantém a política existente e o booleano legado; os campos novos ampliam o diagnóstico, não alteram silenciosamente a elegibilidade.

Migrações usam `PRAGMA user_version` e recusam versões de esquema desconhecidas. O banco da release preserva os campos internos. O CSV seed continua sendo uma exportação de compatibilidade; não substitui o SQLite para recuperar todo o histórico de tentativas.

`coleta_execucoes` guarda uma linha pequena por rodada válida. Ela contém contagens,
alertas e o resumo por fonte. Esse histórico permite detectar queda brusca de volume
e informar a data real da última coleta, sem duplicar vagas ou descrições.

## Publicação

O manifesto relaciona o hash da base anterior aos hashes do DB e CSV preparados. Os leitores recusam artefatos incompletos ou divergentes. A comparação antes do upload detecta uma base já desatualizada; ela **não é uma trava remota atômica**.

Os jobs que atualizam o banco, replicam o snapshot ou montam o site usam o grupo `vagas-snapshot-latest`, sem cancelar a execução ativa. A publicação no Pages usa outro grupo, `vagas-pages-deploy`, compartilhado pelos três workflows que publicam o site. Um novo deploy cancela o deploy anterior, sem cancelar a coleta, o enriquecimento ou a atualização do banco. Assim, uma espera no ambiente do Pages não mantém o banco bloqueado. Antes do deploy, o job compara o hash do artefato com o snapshot da release e ignora um artefato antigo se a base já mudou. Os grupos não são filas duráveis de todas as solicitações: o GitHub pode substituir uma execução pendente. Publicações locais precisam ser coordenadas separadamente.

A release `latest` com o corpus bruto (`vagas.db`, `vagas.csv` e `snapshot.json`) é mantida no repositório privado configurado em `SNAPSHOT_REPO` (autenticado via `SNAPSHOT_REPO_TOKEN`) e publicada antes das réplicas derivadas. A exportação gera um único Parquet derivado (15 colunas, sem `description`) para o Kaggle e o Hugging Face e sincroniza incrementalmente as mesmas 15 colunas derivadas (sem `description`) no banco Cloudflare D1 (`tech-skills-br-db`) via `.github/actions/sync-cloudflare-d1`. Os envios para réplicas são independentes (`continue-on-error: true`), sem bloquear a atualização do snapshot ou do site. Cada publicação Parquet confirma a revisão pelo SHA-256 do arquivo. O workflow **Publicar Snapshot no Kaggle e Hugging Face** permite repetir a entrega sem coleta. Os CSVs transferidos entre os jobs da coleta diária são empacotados e criptografados antes do upload de artefato temporário.

O Hugging Face usa a variável `HF_REPO_ID` no formato `usuário/dataset` e o secret `HF_TOKEN` com acesso de escrita ao dataset. Nas três rodadas, a rotina usa Git LFS, verifica se o snapshot ainda é o atual (no repositório privado `SNAPSHOT_REPO`) e substitui o único commit da branch `main` com `--force-with-lease`. As versões citáveis usam tags fixas. A opção `hugging-face-v2026.10.27` publica a tag de 10.099 vagas a partir do `vagas.parquet` derivado (15 colunas, sem `description`) da release pública `v2026.10.27`. O corpus bruto completo (`vagas.db`) permanece sob acesso controlado mediante solicitação acadêmica e assinatura de NDA (`272207@unifio.edu.br`).

## Métricas e interface

As localidades usam o normalizador comum na coleta, na importação e na exportação JSON. Quando o estado está explícito, o formato é `Cidade, UF`, inclusive para estados escritos por extenso. País redundante é removido somente quando a UF foi identificada. Sem UF, a cidade e o país informado são preservados. Não inferimos estado pelo nome da cidade ou pelo polo. Variações de local remoto viram `Remoto` e de abrangência nacional viram `Brasil`, sem mudar a classificação de modalidade.

O site Angular usa `AnalyticsService` (Core) e `ConsentDialog` (Privacidade) com as mesmas regras LGPD/GA4: o Google Analytics só é ativado no endereço publicado e após o aceite do visitante; a escolha vale por 180 dias; o botão Privacidade permite rever a escolha; ao revogar, os cookies `tsbr_*` são removidos e a página é recarregada; a escolha é sincronizada entre abas. Os eventos próprios registram abas e cliques em links via diretiva `AnalyticsLink`, sem enviar texto de buscas ou dados de anúncios. Localhost não envia estatísticas. A medição de acessos é separada do banco e das métricas de coleta.

O corpo do commit diário e o relatório Markdown destacam as vagas novas que ainda
estão na base e entraram naquele dia. Os dois recebem a mesma data do workflow.
A contagem usa `created_at`, convertido de UTC para
Brasília (UTC-3). Atualizações de vagas antigas não contam como novas. A data de
publicação do anúncio não define esse total. Coleta, importação e enriquecimento
da última rodada aparecem separados do acumulado diário.

O gráfico mantém o histórico por **data de publicação**, por decisão do responsável. As colunas contam vagas publicadas nessa data; a linha conta as habilidades distintas atualmente relacionadas a essas vagas. Não é um registro de eventos de coleta ou extração. A atualização dos JSONs tem data de geração própria.

O timestamp dos CSVs e a referência das datas relativas usam Brasília (UTC-3).
Datas explícitas dos portais são preservadas. O gráfico não avança além do dia
da rodada, mesmo quando algum anúncio informa uma data de publicação futura.

Senioridade e região ausentes não são convertidas em Júnior ou Brasil. A inferência de modalidade segue as regras por fonte descritas abaixo. Denominador zero produz percentual zero sem alterar a contagem publicada.

No LinkedIn, uma cidade informa localização, não modalidade. Na coleta automática
(HTML público, sem login), o rótulo oficial muitas vezes não aparece; nesses casos,
o sistema aceita apenas sinais explícitos no título ou na descrição (`workplace_declared = 0`)
ou salva `Não informado`. Atividades como suporte remoto e presencial não definem
o regime do trabalhador.

Para recuperar os rótulos oficiais exibidos apenas na página autenticada, a modalidade
das vagas do LinkedIn é atualizada periodicamente por um script executado localmente
pelo mantenedor (fora do repositório), que requer login em uma conta do LinkedIn:

- Seleciona vagas do LinkedIn ainda sem rótulo oficial (`workplace_declared = 0`), priorizando `Não informado` e depois revisando as inferidas por texto.
- Quando encontra o rótulo oficial (`Presencial`, `Híbrido` ou `Remoto`), grava em `workplace_type` e marca `workplace_declared = 1`, sobrescrevendo qualquer inferência anterior divergente.
- Quando a página autenticada não traz rótulo oficial, o banco principal não é alterado (preserva-se a inferência por texto ou `Não informado`, mantendo `workplace_declared = 0`) e a vaga é marcada em um controle local para não ser consultada de novo.
- Ao final, o `vagas.db` atualizado é publicado na release para atualizar o painel e os datasets.

`workplace_declared` distingue o campo oficial de uma inferência. Correções manuais
conferidas por vaga ficam em `workplace_overrides.yml`.

Esse tratamento conservador da cidade é específico do LinkedIn. Nas demais
fontes, o fallback geral ainda pode inferir Presencial a partir de uma cidade.
Essa inferência não equivale a uma confirmação do portal.

Avisos do Vagas.com sobre candidaturas de cidades próximas viram
`Cidade / UF e Região`. Um aviso de candidaturas nacionais não muda o local
de trabalho para Brasil nem define modalidade remota.

O frontend Angular interpola os dados dos anúncios como texto (sem `innerHTML`) e aceita apenas links HTTP(S) via `safeExternalUrl` + sanitização do Angular. A estrutura segue features standalone (`core/`, `shared/`, `layout/`, `features/`), estado com signals, `OnPush`, `@if`/`@for`/`@defer` por aba e Angular Material (sem Router, abas por signal). O build usa `site/public/api/` para os JSON gerados e `site/dist/tech-skills-br/browser` como saída. Os testes de componentes/serviços usam Vitest (TestBed/jsdom); a conferência visual é feita em navegador real.

### Detalhes dos anúncios e API v2 (híbrido com fallback)

O painel opera em modelo híbrido (`--perfil hibrido` em `scripts/export_pages_data.py` e
`scripts/build_pages.py`, preservando `--perfil completo` para compatibilidade):

- **CDN estática (0 leituras no D1):** `api/resumo.json`, `api/areas.json` e `api/tecnologias.json` alimentam as abas **Resumo**, **Skills** e **Áreas**; `api/vagas-recentes.json` (janela móvel dos últimos 30 dias em Brasília) permanece publicado como contingência.
- **API Edge v2 (`/api/v2/*` em Cloudflare Pages Functions + D1):** empacotada em `_site/_worker.js` com `_routes.json` restrito a `/api/v2/*`. Expõe `GET /api/v2/vagas` (paginação server-side, busca textual FTS5 e filtros combinados em toda a base histórica), `GET /api/v2/vagas/{id}`, `GET /api/v2/filtros`, `GET /api/v2/health`, `GET /api/v2/openapi.json` e Swagger UI em `/api/v2/docs`.
- **Fallback automático:** o explorador consulta `api/v2/vagas` (com debounce de 300 ms na busca textual) apenas ao abrir a aba pela primeira vez; se a API v2 retornar erro (`429`, `5xx`, indisponibilidade ou ambiente local sem Worker), o `VagasStore` recai automaticamente para `api/vagas-recentes.json` + filtro em memória e exibe aviso discreto de modo de contingência. Uma falha em ambos oferece nova tentativa na própria aba, sem bloquear os rankings e resumos.

A tabela carrega 50 linhas por página e acrescenta a página seguinte ao se aproximar do
fim da rolagem ou pelo botão “Mostrar mais vagas”. Mudar um filtro reinicia as linhas e a rolagem.

Um único `dialog` apresenta os dados da vaga. No computador, o hover abre um
painel sem X, posicionado sem cobrir o título. Clique, teclado ou toque abrem
um modal com X, Escape e fechamento pelo fundo. Os dados já vêm na resposta da listagem;
abrir os detalhes não faz uma consulta ao portal.

O painel mostra metadados derivados, habilidades e link de origem, nunca o texto bruto da descrição.
A seta de link direto permanece na última coluna, depois de Local / Mod., inclusive no celular.

### Gráficos e percentuais

O mapa de calor usa as dez áreas com mais anúncios e as quinze habilidades
mais citadas em toda a base. Os rankings são recalculados automaticamente.
Cada célula divide os anúncios com a habilidade pelo total de anúncios da
área, inclusive os sem habilidades. Zero aparece como `0,0%`.

O SVG tem mais altura e fontes maiores para manter a leitura na largura
limitada do README. Aumentar apenas a largura do arquivo faz o GitHub reduzir
também os textos.

O terceiro gráfico seleciona as vinte habilidades mais citadas e ordena esse
conjunto pela presença média em todas as áreas. As colunas mostram essa média;
a linha mostra a quantidade de vagas com a habilidade. A base inclui vagas
sem habilidades e áreas sem menção entram com zero. Cada escala usa seu maior
valor, uma margem e divisões automáticas. O percentual não passa de 100%.

O ranking geral de habilidades usa anúncios com ao menos uma habilidade.
O explorador por área usa anúncios daquela área com habilidades. Esses
denominadores são diferentes do mapa de calor. Uma vaga pode ter vários
vínculos, então os percentuais de habilidades não precisam somar 100%.

O quadrinho **Skill com maior presença** usa outro indicador: calcula a média
dos percentuais de presença da habilidade em cada área. Todas as áreas têm
o mesmo peso. A base inclui vagas sem habilidades e áreas sem menção entram
com zero. Empates usam a quantidade de áreas com menção, depois o nome.
O texto mostra “Presença média por área: X,X%”, com uma casa decimal.
Não é o percentual da base inteira. A cobertura em quantidade de áreas fica
na explicação ao passar o ponteiro e no notebook, mas não é o critério principal
do ranking. O notebook preserva o ranking de citações e apresenta também o
ranking por presença entre áreas.

O notebook também calcula os três gráficos do README com o dataset vinculado
à execução. Mantém as tabelas e os gráficos anteriores; não carrega imagens
prontas do site.

### Calendário e formatos

As três rodadas publicadas atualizam o banco e os JSON. O dataset recebe nova
versão quando os dados mudam. Relatório e gráficos são atualizados na rodada 3,
às 19:16 de Brasília, ou em uma coleta tratada como manual.

O notebook automático é reenviado apenas na rodada 3 com origem cron e
dataset confirmado. A coleta manual não dispara esse notebook. Há um workflow
separado para publicá-lo. Seu código permanece versionado em
`notebooks/kaggle/`; não é editado a cada execução.

O Kaggle e o Hugging Face recebem o mesmo `vagas.parquet`, com uma linha por anúncio e 15 colunas derivadas (sem `description`).
`skills` é texto separado por `; `, não uma lista aninhada. `published_date`
é data, `enrich_encerrada` é booleano e os vocabulários controlados usam
codificação de categorias. `external_id` continua texto para aceitar IDs
numéricos, UUIDs e outros códigos.

`gerado_em` informa a geração dos JSON; `ultima_coleta` informa a última
coleta completa válida registrada. Uma manutenção ou exportação não renova,
por si só, o frescor.

## Validação

Testes de falha usam clientes simulados e SQLite temporário. Há cenários de rollback, retomada, confirmação de publicação, categorias e nulos no Parquet, além de execução das células do notebook com dados pequenos. As instruções estão no [guia local](execucao-rapida.md).

Os testes automatizados verificam o comportamento das regras. A medição da extração usa 370 anúncios da release `v2026.10.27`. O micro-F1 e os dados por vaga estão na [validação da extração](validacao/validacao.md).

A conferência manual do escopo de TI e da cobertura do catálogo encontrou 11 anúncios com erro, ou 2,97% da amostra. O método e as fichas estão na [revisão manual](validacao/revisao-manual.md).

Termos fora do vocabulário e rótulos oficiais ausentes continuam sendo limites do processamento. A descrição obtida é salva sem truncamento; falhas de acesso podem impedir a recuperação do conteúdo completo da fonte. Os detalhes estão em [Escopo e Limitações](https://github.com/diasgarcia/tech-skills-br/wiki/Escopo-e-Limitacoes).

A coleta automática também verifica fonte zerada, queda em relação às rodadas
anteriores, modalidade inválida, URL inválida, data futura, excesso de fallback e
empresa ausente. Alertas altos de dados inválidos impedem a publicação daquele snapshot.
A queda de volume usa a última rodada anterior da mesma fonte e perfil, sem
erro de consulta nessa fonte. Menos de 10% do volume anterior gera alerta alto;
10% ou mais não gera alerta de queda. Não há média de várias rodadas.
Abler e Recrutei ficam fora das regras de zero e queda: elas consultam uma janela
móvel de 24 horas, portanto a redução pode ser normal mesmo sem falha do portal.

Uma falha registrada em uma fonte permite publicar os resultados válidos das
outras fontes como coleta parcial. O importador preserva as vagas anteriores da
fonte que falhou. O Actions mostra um aviso. Depois das etapas de publicação,
um job final encerra a rodada como falha. Esse erro não desfaz os dados salvos
nem as entregas concluídas. A rodada não renova o frescor da última coleta
completa. Fonte zerada sem erro e queda anormal de volume seguem o mesmo fluxo
parcial: o aviso informa a fonte e os valores observados, as publicações são
tentadas e o erro fica no job final. Esses alertas mantêm a severidade alta,
mas não são registradas como coleta completa. Resultados de fontes sem erro de
consulta podem servir de referência mesmo quando a rodada anterior foi parcial.
Coleta totalmente vazia, modalidade fora do vocabulário e outros alertas altos
continuam bloqueando a publicação antes da importação.

Testes locais não demonstram disponibilidade dos portais nem sucesso de uma publicação real. Não execute coleta, migração na base de trabalho ou publicação como efeito colateral de uma revisão.
