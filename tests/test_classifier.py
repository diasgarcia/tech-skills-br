import pytest

from scraper.classifier import AreaClassifier, classify_jobs, filter_tech
from scraper.models import Job


@pytest.fixture(scope="module")
def clf():
    return AreaClassifier.from_file()


@pytest.mark.parametrize(
    "title,expected",
    [
        ("Desenvolvedor Front-End Júnior", "Frontend"),
        ("Desenvolvedor React Jr", "Frontend"),
        ("Desenvolvedor Back-End Java Júnior", "Backend"),
        ("Engenheiro de Dados Júnior", "Data"),
        ("Analista de Dados Jr", "Data"),
        ("Estágio em Business Intelligence", "Data"),
        ("Desenvolvedor Mobile Flutter Júnior", "Mobile"),
        ("Desenvolvedor Android Jr", "Mobile"),
        ("Analista DevOps Júnior", "DevOps"),
        ("Estágio em Quality Assurance", "QA"),
        ("Analista de Testes Júnior", "QA"),
        ("Desenvolvedor Fullstack Júnior", "Fullstack"),
        ("Estágio em Segurança da Informação", "Segurança"),
        ("Administrador de Banco de Dados (DBA) Júnior", "Data"),
        ("Analista de RPA Júnior", "Backend"),
        ("Analista de Telecom Júnior", "Infraestrutura / Redes"),
        ("Desenvolvedor de Jogos Júnior", "Engenharia de Software"),
        ("Analista de Integração de Sistemas Júnior", "Engenharia de Software"),
        ("Mainframe Tester Júnior", "QA"),
        ("Engenheiro de Software Embarcado Júnior", "Hardware / Eletrônica"),
        ("Desenvolvedor de Sistemas Embarcados Júnior", "Hardware / Eletrônica"),
        ("Suporte de Aplicações Júnior", "Suporte Técnico"),
    ],
)
def test_classifica_pelo_titulo(clf, title, expected):
    result = clf.classify(title)

    assert result.area == expected


@pytest.mark.parametrize(
    "title,expected",
    [
        ("DBA Júnior", "Data"),
        ("Analista de RPA Júnior", "Backend"),
        ("Analista de Telecom Júnior", "Infraestrutura / Redes"),
        ("Desenvolvedor de Jogos Júnior", "Engenharia de Software"),
        ("Desenvolvedor Mainframe Júnior", "Engenharia de Software"),
        ("Desenvolvedor Embarcados Júnior", "Hardware / Eletrônica"),
        ("Estágio em Tecnologia Embarcada", "Hardware / Eletrônica"),
        ("Estágio em Tecnologias Embarcadas", "Hardware / Eletrônica"),
        ("Suporte de Aplicações Júnior", "Suporte Técnico"),
        ("Analista de Sustentação de Sistemas Júnior", "Suporte Técnico"),
        ("Assistente de Sustentação de Sistemas", "Suporte Técnico"),
        ("Estagiário(a) de Sustentação de Sistemas Corporativos", "Suporte Técnico"),
        ("Analista de Sustentação de Aplicações Júnior", "Suporte Técnico"),
        ("Analista de Integração de Sistemas Júnior", "Engenharia de Software"),
    ],
)
def test_funcoes_aprovadas_na_issue_23_passam_sem_descricao(clf, title, expected):
    accepted = clf.is_tech(title)
    result = clf.classify(title)

    assert accepted is True
    assert result.area == expected
    assert result.title_strong is True
    assert result.title_score > clf.min_score


@pytest.mark.parametrize("phrase", ["sustentação de sistemas", "sustentação de aplicações"])
def test_sustentacao_so_na_descricao_nao_cria_sinal_de_suporte(clf, phrase):
    title = "Desenvolvedor Backend Júnior"
    description = f"Desenvolver serviços em Java e Spring Boot. Participar da {phrase}."

    scores = {score.area: score for score in clf.score_all(title, description)}
    result = clf.classify(title, description)

    assert result.area == "Backend"
    assert "Suporte Técnico" not in scores


def test_backend_no_titulo_vence_sustentacao_generica(clf):
    result = clf.classify("Desenvolvedor Backend Júnior - Sustentação de Sistemas")

    assert result.area == "Backend"


@pytest.mark.parametrize(
    "title", ["Analista de Sustentação Ambiental Júnior", "Analista de Sustentação Operacional Júnior"]
)
def test_sustentacao_sem_sistemas_ou_aplicacoes_nao_implica_ti(clf, title):
    accepted = clf.is_tech(title)
    result = clf.classify(title)

    assert accepted is False
    assert result.area == clf.fallback_area


def test_titulo_vale_mais_que_descricao(clf):
    result = clf.classify(
        "Desenvolvedor Front-End Júnior",
        "Nosso ambiente roda em AWS com Kubernetes e Docker.",
    )
    assert result.area == "Frontend"


def test_descricao_decide_quando_titulo_e_generico(clf):
    result = clf.classify(
        "Desenvolvedor Júnior",
        "Vaga para atuar com pipelines de ETL, SQL, Airflow e data warehouse.",
    )
    assert result.area == "Data"


def test_integracao_na_descricao_classifica_titulo_generico(clf):
    result = clf.classify(
        "Analista de TI Jr",
        "Configurar e validar integrações entre sistemas, APIs e logs.",
    )
    assert result.area == "Engenharia de Software"


def test_titulo_dominante_vence_ruido_da_descricao(clf):
    result = clf.classify(
        "Estágio em Governança de TI",
        "Apoiar a governanca, tratar dados cadastrais e zelar pela protecao "
        "de dados conforme a LGPD, com apoio de planilhas e relatorios.",
    )
    assert result.area != "Data"


def test_titulo_dominante_escolhe_entre_areas_do_titulo(clf):
    result = clf.classify(
        "Estágio em desenvolvimento Android - Kotlin/Java",
        "Trabalhamos com SQL, dados e relatorios de BI no dia a dia.",
    )
    assert result.area == "Mobile"


def test_keyword_fraca_isolada_na_descricao_nao_define_area(clf):
    result = clf.classify("Estagiário de Escritório em TI", "Organizar dados.")
    assert result.area == clf.fallback_area


def test_titulo_sem_sinal_cai_no_fallback(clf):
    result = clf.classify("Jovem Aprendiz Administrativo")
    assert result.area == clf.fallback_area
    assert result.score == 0.0


def test_keyword_nao_casa_parcialmente(clf):
    scores = {s.area: s.score for s in clf.score_all("Vaga em Goiania")}
    assert scores.get("DevOps", 0) == 0
    assert scores.get("Backend", 0) == 0


def test_classify_jobs_preenche_campos():
    jobs = [Job(source="t", external_id="1", title="Engenheiro de Dados Júnior")]
    classify_jobs(jobs)
    assert jobs[0].area == "Data"
    assert jobs[0].area_score > 0
    assert "engenheiro de dados" in jobs[0].area_matches


@pytest.mark.parametrize(
    "title",
    [
        "Analista Contábil Jr",
        "Analista Fiscal Júnior",
        "Analista Administrativo Financeiro Jr.",
        "Analista Comercial Jr",
        "Jovem Aprendiz - Recepção",
        "Analista de Ouvidoria Junior",
        "Analista Administrativo I",
        "Analista de Middle Office Júnior",
    ],
)
def test_tech_gate_descarta_vagas_fora_de_tecnologia(clf, title):
    result = clf.is_tech(title)

    assert result is False


@pytest.mark.parametrize(
    "title",
    [
        "Estágio Syngenta 2026 - Holambra | Pesquisa e Desenvolvimento",
        "Estágio em Odontologia Digital",
        "ESTÁGIO SISTEMAS BIOMÉDICOS - BOS BANCO DE OLHOS",
        "Analista de Qualidade Júnior",
        "Programador de Carga Júnior",
        "Estágio em Pedagogia para Tecnologia Educacional",
        "Analista de Desenvolvimento de Negócios Jr",
        "Técnico de Segurança do Trabalho Júnior",
        "Programador de Logística de Vendas Jr",
        "Assistente Administrativo (Controle e Processos de TI)",
        "Pesquisador Tecnologia Farmacêutica Júnior",
        "Analista de Cultura e Desenvolvimento Júnior",
        "Analista de Gestão de Contratos Jr - Telecomunicações",
        "Aprendiz - Monitoração Redes Clientes",
        "Operador de Programação Logística I",
        "Auxiliar de Encanador de Redes (Serviços Comerciais)",
        "Encanadora de Redes Júnior",
    ],
)
def test_tech_gate_exclui_contextos_nao_tech(clf, title):
    result = clf.is_tech(title)

    assert result is False


@pytest.mark.parametrize(
    "description",
    [
        "",
        "Instalação de hidrômetros, manutenção de redes e conexões hidráulicas.",
        "Registrar ordens de serviço no software e prestar suporte técnico às equipes de campo.",
    ],
)
def test_tech_gate_descarta_encanador_mesmo_com_termos_tecnicos(clf, description):
    title = "Auxiliar de Encanador de Redes (Serviços Comerciais)"

    result = clf.is_tech(title, description)

    assert result is False


def test_tech_gate_mantem_redes_de_ti_em_empresa_de_saneamento(clf):
    title = "Analista de Redes Júnior - GS Inima Brasil"
    description = "Configurar roteadores e redes de computadores usadas pelas equipes de encanadores."

    result = clf.is_tech(title, description)

    assert result is True


@pytest.mark.parametrize(
    "description",
    [
        "",
        "Apoiar propostas comerciais, cotações e atendimento. Requisitos: "
        "Administração ou Sistemas de Informação, Pacote Office, CRM e ERP.",
        "A empresa desenvolve software, usa SQL e banco de dados. "
        "A função apoia o time de vendas com propostas e cotações.",
    ],
)
def test_tech_gate_bloqueia_suporte_administrativo_comercial(clf, description):
    title = "Estágio em Suporte Administrativo Comercial - Presencial Petrópolis"

    result = clf.is_tech(title, description)

    assert result is False


@pytest.mark.parametrize(
    "title",
    [
        "Inspetor de Qualidade N1 - Uberlândia/MG",
        "EXAMINADOR(A) I (INSPEÇÃO SOLDA N1)",
        "TÉCNICO ELETROMECÂNICO N1",
        "Técnico Químico JR - Engenharia e Tecnologia",
        "Analista de Desenvolvimento Farmacotécnico Júnior",
        "Sous Chef de Desenvolvimento Jr",
        "Psicólogo Júnior",
        "Psicóloga Júnior",
        "Estágio em Educação Física e Esporte",
        "Estágio para academia de musculação",
        "Assistente de SIF Nível 1",
        "Analista de Segurança de Alimentos Jr",
        "Estagiário de RH",
        "Estágio RH (Recrutamento e Seleção)",
        "Trainee RH Generalista | Desenvolvimento para Coordenação de RH",
        "Analista de Recrutamento e Seleção Junior",
        "Estágio em Comunicação e Marketing",
        "Pessoa Analista de PR Junior - Tecnologia",
        "Estágio Jurídico (Cível e Consumidor)",
        "Estagiário/a Jurídico | Tecnologia Privacidade e Proteção de Dados",
        "Estágio em Direito",
        "Assistente Jurídico-Operacional com Inteligência Artificial",
        "Estagiário Comercial - Travel Tech & Educação",
        "Analista Comercial Junior – Consultoria de TI",
        "Assistente Financeiro Sênior - Restaurante",
        "Analista Administrativo Financeiro Jr | Desenvolvimento Imobiliário",
        "Assistente administrativo para imobiliaria com conhecimento sistema nido",
        "Assistente Administrativo - Desenvolvimento Agronômico",
        "Trainee em Desenvolvimento Imobiliário",
        "Jovem Aprendiz | Desenvolvimento Imobiliário",
        "Jovem Aprendiz Administrativo | Desenvolvimento Imobiliário",
        "Estágio em Engenharia Desenvolvimento Cabines",
        "Trainee de Engenharia (Sistemas Mecânicos de Instalações)",
        "Assistente Técnico de Campo – Especialidade Mecânica",
        "CONDUTOR SISTEMAS MANUFATURA I",
        "Planejador Processo Jr - Programação de Ferramentas",
        "Programador de Produção Junior",
        "Operador Programação Logística I",
        "Analista de Transportes JR | Programação de Veículos",
        "Auxiliar de Sistema de Biogás",
        "Assistente de Projetos e Vendas",
        "Auxiliar de Qualidade (Satisfação do cliente) - Telecomunicações",
        "Estagiário de Projetos (Fábrica)",
        "Estágio Administrativo de Infraestrutura",
        "Estagiário na área de Engenharia de Produção",
    ],
)
def test_tech_gate_descarta_funcoes_nao_tech_observadas_em_outubro(clf, title):
    description = "A empresa usa banco de dados e presta suporte técnico."

    result = clf.is_tech(title, description)

    assert result is False


@pytest.mark.parametrize(
    "title,description",
    [
        ("Estágio em Suporte Administrativo", "Suporte em processos administrativos e pedidos de compra."),
        ("Analista de Suporte Administrativo JR", "Apoiar processos financeiros relacionados a pagamentos e contratos."),
        ("Analista de Suporte Operacional Júnior", "Atuar na preservação dos bens patrimoniais da empresa."),
        ("Analista de Engenharia Jr", "Elaborar projetos de centrais de gás e acompanhar instalações."),
        ("Analista de Programação Júnior", "Planejar estoques e programação de materiais para a produção."),
        ("Analista de Produto JR (Desenvolvimento em CAD)", "Projetar componentes para processos de usinagem."),
        ("Estágio em Comunicação | Tecnologia", "Apoiar a equipe de relações públicas na comunicação das marcas."),
        ("Controlador(a) Operação de Sistema I", "Operar o sistema elétrico de potência do estado."),
        ("Estágio em suporte à produção - Melhoria contínua", "Melhorar processos de usinagem e medir tempos de ciclo."),
        ("Estágio de Sistema de Gestão", "Apoiar rotinas do sistema de gestão industrial e reuniões de produção."),
        ("Estágio em Integrated Management System (Quality Assurance)", "Engenharia (todas as modalidades), Farmácia ou Química."),
        ("Analista de Sistema de Gestão Integrada I", "Realizar o gerenciamento dos resíduos da unidade."),
        ("Pessoa Auxiliar de Sistema Gestão Integrada", "Controlar informações relacionadas a produtos químicos."),
        ("Analista de Qualidade e Melhoria Contínua", "Realizar análises de fécula de mandioca no laboratório."),
        ("Estagiário na área de Qualidade", "Realizar testes das matérias-primas e acompanhar a fábrica."),
        ("Estagiário na área de Administração de Empresas", "Realizar publicação de anúncios nos marketplaces."),
        ("Estagiário na área de Arquitetura", "Pesquisar zoneamento e legislação urbana para terrenos."),
        ("Assistente Administrativo", "Registrar demandas da Assessoria Jurídica e organizar documentos."),
    ],
)
def test_tech_gate_descarta_contextos_nao_tech_observados_em_outubro(clf, title, description):
    result = clf.is_tech(title, description)

    assert result is False


@pytest.mark.parametrize(
    "title,description",
    [
        ("Analista de Suporte Administrativo JR - PCD", "Suporte a infraestrutura e periféricos, gestão de acessos e help desk nível 1."),
        ("Assistente administrativo de TI", "Configurar Wi-Fi, redes, computadores e dispositivos móveis."),
        ("Auxiliar Administrativo - Suporte Técnico", "Instalar drivers e equipamentos e prestar suporte remoto aos usuários do ERP."),
        ("Estágio em Suporte Operacional", "Monitorar redes de computadores, TCP/IP e GPON."),
        ("Assistente Fiscal de Tecnologia", "Parametrizar SAP Business One, configurar addons e testar melhorias para usuários."),
        ("Assistente de Sistemas da Controladoria Jurídica", "Administrar sistemas, desenvolver relatórios com SQL e automatizar rotinas com Python."),
        ("Assistente de Qualidade de Software | QA", "Executar testes de software e registrar defeitos."),
        ("Analista de Qualidade e Processos JR", "Criar dashboards em Power BI e automações no ServiceNow."),
        ("Analista em Sistemas de Saúde e Segurança I", "Integrar sistemas, tratar dados com SQL e desenvolver automações."),
        ("Auxiliar de Remanufatura", "Diagnosticar hardware e reparar equipamentos de tecnologia da informação."),
        ("Estágio Setor Patrimônio", "Atualizar firmware e testar equipamentos de redes de computadores."),
        ("Estágio em TI aplicada à Automação Industrial", "Criar APIs com Python, Node.js e interfaces React para CLPs."),
        ("Desenvolvedor de Sistemas de RH Júnior", "Desenvolver software de recrutamento com Python e SQL."),
        ("Estágio em Comunicação de Dados", "Configurar redes de computadores e roteadores TCP/IP."),
        ("Estágio em Desenvolvimento em CAD para Eletrônica", "Projetar placas de circuito impresso e hardware embarcado."),
    ],
)
def test_tech_gate_preserva_funcoes_tech_com_titulos_ambiguos(clf, title, description):
    result = clf.is_tech(title, description)

    assert result is True


@pytest.mark.parametrize(
    "title,description",
    [
        (
            "Estagiário na área de Administração",
            "Controlar estoques de materiais, equipamentos, EPIs e uniformes. "
            "Apoiar demandas administrativas relacionadas à área de Tecnologia da Informação.",
        ),
        (
            "Estagiário na área de Engenharia Mecânica",
            "Auxiliar no suporte técnico a produtos, lubrificantes e equipamentos. "
            "Organizar pipelines de projetos e usar o Pacote Office.",
        ),
        (
            "Estagiário na área de Engenharia Elétrica",
            "Desenvolvimento de chicotes, diagramas e modelamento 3D e 2D. "
            "Cursando Engenharia Eletrônica e conhecimento em AutoCAD.",
        ),
    ],
)
def test_tech_gate_exclui_contextos_nao_tech_da_recuperacao_jobbol(clf, title, description):
    result = clf.is_tech(title, description)

    assert result is False


@pytest.mark.parametrize(
    "title,description",
    [
        (
            "Estagiário na área de Administração",
            "Configurar redes de computadores, instalar sistemas operacionais e automatizar rotinas em Python.",
        ),
        (
            "Estagiário na área de Engenharia Mecânica",
            "Desenvolver firmware para sistemas embarcados e programar microcontroladores.",
        ),
        (
            "Estagiário na área de Engenharia Elétrica",
            "Desenvolver firmware para microcontroladores e projetar hardware embarcado.",
        ),
    ],
)
def test_tech_gate_preserva_ti_e_embarcados_nos_mesmos_cursos(clf, title, description):
    result = clf.is_tech(title, description)

    assert result is True


@pytest.mark.parametrize(
    "title,description",
    [
        (
            "Analista de Expansão de Redes Jr",
            "Prospecção e expansão comercial da carteira de clientes.",
        ),
        (
            "Analista de Implantação Júnior",
            "Atuação em corretora de seguros e envio do primeiro faturamento.",
        ),
        (
            "Auxiliar de Tecnologia da Informação",
            "Oportunidade administrativa com conhecimento de legislação marítima.",
        ),
        (
            "Instrutor de Nível Superior Jr - Automação Industrial",
            "Aplicar a metodologia SENAI e ministrar aulas e treinamentos.",
        ),
    ],
)
def test_tech_gate_exclui_titulo_ambiguo_pelo_contexto(clf, title, description):
    result = clf.is_tech(title, description)

    assert result is False


@pytest.mark.parametrize(
    "title,description",
    [
        (
            "Analista de Expansão de Redes Jr",
            "Planejar enlaces, roteadores e redes de telecomunicações.",
        ),
        (
            "Analista de Implantação Júnior",
            "Implantar software ERP, configurar APIs e banco de dados.",
        ),
        (
            "Auxiliar de Tecnologia da Informação",
            "Prestar suporte técnico, configurar computadores e redes.",
        ),
    ],
)
def test_tech_gate_mantem_titulo_ambiguo_em_contexto_tech(clf, title, description):
    result = clf.is_tech(title, description)

    assert result is True


def test_tech_gate_ignora_palavra_generica_na_descricao(clf):
    result = clf.is_tech(
        "Analista Administrativo Junior",
        "Alimentar os sistemas da empresa e organizar os dados dos contratos.",
    )

    assert result is False


@pytest.mark.parametrize(
    "title",
    [
        "Desenvolvedor Júnior",
        "Técnico de Suporte Júnior",
        "Estágio em TI",
        "Analista de Sistemas Jr",
        "Estágio em Tecnologia",
        "Administrador de Banco de Dados (DBA) Júnior",
        "Analista de RPA Júnior",
        "Analista de Telecom Júnior",
        "Suporte de Aplicações Júnior",
    ],
)
def test_tech_gate_mantem_vagas_de_tecnologia(clf, title):
    result = clf.is_tech(title)

    assert result is True


def test_tech_gate_usa_a_descricao_quando_o_titulo_e_generico(clf):
    sem_descricao = clf.is_tech("Analista Júnior")
    com_descricao = clf.is_tech(
        "Analista Júnior", "Atuar com desenvolvimento de software em Python."
    )

    assert sem_descricao is False
    assert com_descricao is True


def test_suporte_tecnico_vai_para_area_propria(clf):
    titulos = ["Analista de Suporte Técnico Júnior", "Técnico de Suporte Júnior"]

    areas = [clf.classify(titulo).area for titulo in titulos]

    assert areas == ["Suporte Técnico", "Suporte Técnico"]


@pytest.mark.parametrize(
    "title,expected",
    [
        ("Analista de Suporte N1 Junior", "Service Desk / Help Desk"),
        ("Técnico de Suporte Júnior Nível 1", "Service Desk / Help Desk"),
        ("Jovem Aprendiz | Service Desk - Suporte de TI", "Service Desk / Help Desk"),
        ("Estagiário de TI – Infraestrutura", "Infraestrutura / Redes"),
        ("Estagiário de suporte técnico TI (Infraestrutura e Redes)", "Infraestrutura / Redes"),
        ("Técnico de Suporte Júnior VOLANTE", "Field Service / Hardware"),
        ("Técnico Suporte Júnior - Field Dedicado", "Field Service / Hardware"),
    ],
)
def test_titulo_especifico_vence_suporte_generico(clf, title, expected):
    result = clf.classify(title)

    assert result.area == expected


@pytest.mark.parametrize(
    "title",
    [
        "Estagiário(a) Atendimento Aos Estudantes",
        "Analista de Gestão de Saúde Jr",
        "Atendente de SAC",
        "Suporte Técnico - Cobrança/Retenção",
    ],
)
def test_tech_gate_descarta_nao_tech_do_suporte(clf, title):
    result = clf.is_tech(title)

    assert result is False


def test_seguranca_nao_dispara_com_a_palavra_solta(clf):
    result = clf.classify(
        "Analista de Suporte Técnico Júnior",
        "Seguir as normas de seguranca da empresa e atender chamados de suporte.",
    )
    assert result.area != "Segurança"


def test_filter_tech_separa_as_duas_listas():
    jobs = [
        Job(source="t", external_id="1", title="Desenvolvedor Júnior"),
        Job(source="t", external_id="2", title="Analista Contábil Jr"),
    ]
    tech, non_tech = filter_tech(jobs)
    assert [j.external_id for j in tech] == ["1"]
    assert [j.external_id for j in non_tech] == ["2"]


def test_keyword_contida_em_outra_nao_pontua_duas_vezes(clf):
    """'suporte tecnico' contém 'suporte' -- o mesmo trecho não pode somar duas vezes."""
    scores = {s.area: s.score for s in clf.score_all("Suporte Técnico Júnior")}
    # peso_alto (4.0) x title_boost (3.0) = 12, e não 15 (12 + 3 do 'suporte' contido).
    assert scores["Suporte Técnico"] == 12.0


def test_frases_que_so_se_sobrepoem_em_parte_ainda_somam(clf):
    """A regra é contenção, não sobreposição: duas frases fortes distintas contam."""
    scores = {s.area: s.score for s in clf.score_all("Analista de Suporte Técnico Jr")}
    # 'analista de suporte' e 'suporte tecnico' compartilham uma palavra, mas
    # nenhuma está contida na outra -- são dois sinais fortes de verdade.
    assert scores["Suporte Técnico"] == 24.0



def test_titulo_backend_com_suporte_nao_vira_suporte(clf):
    """Caso real de portal com tags: a soma em dobro fazia Suporte vencer Backend."""
    resultado = clf.classify(
        "DESENVOLVEDOR BACKEND JÚNIOR - SUSTENTAÇÃO E SUPORTE TÉCNICO",
        "Tecnologias: API, Node.js, SQL, PostgreSQL.",
    )
    assert resultado.area == "Backend"


def test_ocorrencias_separadas_ainda_pontuam(clf):
    """A regra só ignora trecho sobreposto, não repetição em lugares diferentes."""
    scores = {s.area: s.score for s in clf.score_all("Suporte", "Precisa de SQL e ETL.")}
    assert scores["Data"] > 0


def test_score_all_ordena_por_pontuacao(clf):
    ranked = clf.score_all("Desenvolvedor Fullstack React e Node Júnior")
    assert ranked[0].score >= ranked[-1].score
    assert ranked[0].area == "Fullstack"


@pytest.mark.parametrize(("titulo", "descricao", "esperado"), [
    ("Técnico de Campo Jr", "Executar manutenção de empilhadeiras.", False),
    ("Técnico de Campo Jr", "Prestar suporte técnico e configurar computadores.", True),
    ("Assistente RH - Help Desk", "Atender solicitações de férias e benefícios.", False),
    ("Analista de Suporte Júnior", "Realizar verificações cadastrais e documentais.", False),
    ("Analista de Suporte Júnior", "Diagnosticar incidentes de rede e orientar usuários.", True),
    ("Analista Telecom Júnior", "Avaliação de projetos executivos de civil, elétrica, ar condicionado.", False),
    ("Analista Telecom Júnior", "Monitorar ativos de rede e investigar falhas de conectividade.", True),
])
def test_escopo_considera_a_atividade_principal(clf, titulo, descricao, esperado):
    result = clf.is_tech(titulo, descricao)

    assert result is esperado


def test_devops_com_atividades_explicitas_de_conformidade_e_seguranca(clf):
    title = "DevOps JR"
    description = (
        "Apoiar a operação dos processos de conformidade e segurança da informação. "
        "Manter o inventário de controles PCI."
    )

    result = clf.classify(title, description)

    assert result.area == "Segurança"


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("PROFESSOR AUXILIAR I - ANÁLISE E DESENVOLVIMENTO DE SISTEMAS", "Ministrar aulas na graduação.", False),
        ("Programador de PCP Jr - Diadema", "Planejamento e controle de produção na fábrica.", False),
        ("Estagiário - Tecnologia Florestal | Diretoria Florestal", "Produção de celulose de eucalipto.", False),
        ("Analista de Suporte a Vendas Jr.", "Apoio à equipe comercial de veículos pesados.", False),
        ("ANALISTA SISTEMA QUALIDADE JR", "Gestão do sistema da qualidade ISO 9001.", False),
        ("Estagiário(a) de Pesquisa & Desenvolvimento", "Projetos de P&D industrial.", False),
        ("Estágio Administrativo em Sistemas de Gestão", "Governança e normas ISO.", False),
        ("Estagiário (a) | TMT (Tecnologia, Mídia e Telecomunicações)", "Escritório de advocacia.", False),
        ("ESTAGIÁRIO(A) DE FINANÇAS E CONTRATOS (GOVERNANÇA DE TI)", "Controle de contratos e orçamento.", False),
        ("ESTÁGIO TÉCNICO EM SISTEMAS AUDIOVISUAIS", "Suporte a estúdios de TV e áudio.", False),
        ("Estagiário - Desenvolvimento Técnico | Diretoria Comercial", "Apoio à equipe comercial.", False),
        (
            "Estagiário - Inovação e Tecnologia (Gerencia de Confiabilidade) | Diretoria Industrial",
            "Produzimos celulose de eucalipto com qualidade internacional.",
            False,
        ),
        (
            "Estagiário em Engenharia (Suporte) - SOLENIS",
            "Documentações técnicas relacionadas a equipamentos, máquinas e sistemas industriais.",
            False,
        ),
        (
            "SENAI | Programa Trainee – Instrutor(a) de Educação Profissional Técnica – Tecnologia da Informação",
            "Educação profissional técnica na indústria.",
            False,
        ),
        (
            "Junior QA Automation / Pesquisa + Desenvolvimento",
            "Automação de testes de software com Selenium, Cypress e APIs.",
            True,
        ),
    ],
)
def test_tech_gate_exclui_ruido_da_auditoria_gupy_e_preserva_qa(clf, title, description, expected):
    result = clf.is_tech(title, description)

    assert result is expected


@pytest.mark.parametrize(
    ("title", "description", "expected"),
    [
        ("MSO - Inspetor(a) de Solda N1 LP/PM Escalador - Offshore", "Caldeiraria e soldagem industrial.", False),
        ("Analista de Desenvolvimento de Embalagem Jr", "Normas ANVISA e BPF na indústria farmacêutica.", False),
        ("Analista de Sistemas de Gestão Integrado Júnior", "Normas ISO 9001, ISO 14001 e FMEA.", False),
        ("ESTAGIÁRIO(A) (DESENVOLVIMENTO DE PROJETOS DE IRRIGAÇÃO)", "Projetos de irrigação agrícola.", False),
        ("Advogado(a) Júnior | Cível e Consumerista | Setor de Telecomunicações", "Peças processuais e OAB ativa.", False),
        ("Enfermeiro I", "Assistência clínica e registro no COREN.", False),
        ("Eletricista de Redes I", "Redes de distribuição de energia elétrica e baixa tensão.", False),
        ("Controlador(a) Operador(a) do Sistema Elétrico I", "Manobras e linha viva.", False),
        ("PESSOA COMPRADORA JÚNIOR - FOCO EM TI, TELECOM E MARKETING", "Negociação com fornecedores e RFPs.", False),
        ("Analista de Qualidade JR", "Controle de qualidade, FSSC 22000 e microbiologia na indústria de lácteos.", False),
        ("Analista de Qualidade JR", "Testes automatizados com Cypress, Postman e Selenium.", True),
        ("Assistente Análise Técnica Jr", "Regulação de internações, guias hospitalares e registro no COREN.", False),
        ("Auxiliar Administrativo - Tecnologia/Informática", "Acompanhamento de faturamentos e lançamento de notas fiscais.", False),
        ("Assistente de Instalação – Sistemas de Segurança (CFTV)", "Instalação de cerca elétrica, automação de portões e alarme de intrusão.", False),
        ("Analista de Suporte N1", "Atendimento de chamados técnicos, Active Directory e redes de computadores.", True),
    ],
)
def test_tech_gate_exclui_ruido_da_auditoria_15k_e_preserva_ti(clf, title, description, expected):
    assert clf.is_tech(title, description) is expected
