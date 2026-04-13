from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class AgentSpec:
    number: int
    code: str
    title: str
    mission: str
    core_inputs: str
    core_outputs: str
    kpis: str
    critical_risks: str


AGENTS = [
    AgentSpec(
        1,
        "orchestrator",
        "Orchestrator",
        "Orquestrar ciclos, versionar artefatos, controlar filas, retries, watchdog e auditoria.",
        "Configuração do ciclo, estado do loop, resultados anteriores, SLAs de execução.",
        "Runs versionados, trilhas de auditoria, fila de ações corretivas e checkpoint executivo.",
        "Taxa de sucesso por ciclo, latência média, MTTR, execução sem sobreposição.",
        "Deadlock de jobs, retries infinitos, sobreposição de runs e perda de rastreabilidade.",
    ),
    AgentSpec(
        2,
        "fgv_collector",
        "FGV Collector",
        "Coletar provas e gabaritos oficiais por exame/caderno, com metadados confiáveis.",
        "URLs oficiais FGV, filtros de exame, cache de páginas, histórico de coleta.",
        "Índice estruturado de fontes, metadados por caderno e referência de origem.",
        "Cobertura de exames, taxa de atualização, taxa de erro HTTP, completude de metadados.",
        "Fonte não oficial, quebra de layout FGV, metadados incompletos e duplicidade de coleta.",
    ),
    AgentSpec(
        3,
        "question_parser",
        "Question Parser",
        "Reconstruir questões com precisão editorial: enunciado, alternativas, gabarito e comentário.",
        "PDF bruto, páginas OCR/texto, regras de ruído, padrões de questão OAB.",
        "QuestionCanonical validado com A-D obrigatórios e E opcional vazio no perfil atual.",
        "Precisão de parsing, taxa de vazamento em alternativas, confiança por questão.",
        "Quebra de segmentação, comentário misturado em alternativas, gabarito invertido não detectado.",
    ),
    AgentSpec(
        4,
        "qa_consistency",
        "QA & Consistency",
        "Validar integridade estrutural, remover duplicidades e medir confiabilidade dos blocos.",
        "QuestionCanonical interno, regras QA, thresholds de confiança e deduplicação.",
        "QA report por run, flags de rejeição, score de qualidade e recomendações de correção.",
        "QA approval %, taxa de duplicidade, falsos positivos e regressões por ciclo.",
        "Bloquear registros bons por regras rígidas demais ou aprovar ruído por regras fracas.",
    ),
    AgentSpec(
        5,
        "legal_article_miner",
        "Legal Article Miner",
        "Identificar artigos citados e vincular texto consolidado do Planalto com rastreabilidade.",
        "Enunciado/comentário, padrões 'art.', base de diplomas e URLs oficiais Planalto.",
        "ArticleIncidence, vínculo artigo-diploma, confirmação de trecho e taxa de incidência.",
        "Taxa de acerto diploma/artigo, cobertura de artigos, incidência por matéria.",
        "Falso mapeamento normativo, citação fora de contexto e snippet inconsistente.",
    ),
    AgentSpec(
        6,
        "editorial_voice",
        "Editorial Voice (Dr. João)",
        "Reescrever comentários com voz técnica-comercial, coesão e densidade normativa.",
        "Perfil de estilo (TCC), dicionários jurídicos e comentário bruto por questão.",
        "Comentário reescrito em padrão autoral, com clareza e orientação para prova.",
        "Aderência ao estilo, legibilidade, densidade normativa e consistência argumentativa.",
        "Texto genérico, perda de precisão jurídica e tom inconsistente com a marca pessoal.",
    ),
    AgentSpec(
        7,
        "product_composer",
        "Product Composer",
        "Compor cadernos comerciais em DOCX/PDF com ABNT pragmática e Visual Law.",
        "Questões aprovadas, incidência de artigos, perfil de estilo e estratégia de oferta.",
        "Packs por matéria com assets prontos para venda, impressão e distribuição digital.",
        "Quantidade de packs/run, escaneabilidade, retenção por bloco e tempo de produção.",
        "Material visualmente fraco, hierarquia ruim e baixa conversão em landing page.",
    ),
    AgentSpec(
        8,
        "growth_intelligence",
        "Growth Intelligence",
        "Gerar briefing de LP e criativos Meta Ads orientados por dados de incidência.",
        "Dados de produto, incidência por artigo/matéria, performance histórica de ofertas.",
        "LandingBrief, matriz de criativos e hipóteses de conversão por persona.",
        "CTR, CVR, CPL estimado, aderência da promessa e clareza de CTA.",
        "Promessa desconectada do produto, mensagens genéricas e baixo fit com avatar.",
    ),
    AgentSpec(
        9,
        "gabarito_reconciler",
        "Gabarito Reconciler",
        "Reconciliar questão parseada com gabarito oficial FGV por exame e caderno.",
        "Questões canônicas, bases oficiais de gabarito, chaves de matching e fuzzy match.",
        "Status de reconciliação por questão, divergências e trilha de decisão auditável.",
        "Taxa de reconciliação automática, divergências abertas e tempo de fechamento.",
        "Mismatch por texto truncado, chave frágil de correspondência e falso alinhamento.",
    ),
    AgentSpec(
        10,
        "planalto_sync_verifier",
        "Planalto Sync Verifier",
        "Verificar sincronismo da citação normativa com versão consolidada vigente no Planalto.",
        "Artigo minerado, diploma alvo, cache de trechos, hash e data de verificação.",
        "Registro de conformidade normativa, hash de trecho e URL oficial do diploma.",
        "Taxa de confirmação, drift normativo detectado e cobertura por diploma.",
        "Desatualização legal, snippet inconsistente e falta de auditoria temporal.",
    ),
    AgentSpec(
        11,
        "commercial_qa",
        "Commercial QA ABNT/Visual Law",
        "Auditar qualidade comercial e editorial dos cadernos antes da publicação.",
        "DOCX/PDF gerados, checklist ABNT pragmático e critérios de escaneabilidade.",
        "Score comercial, não conformidades e lista de correções prioritárias.",
        "Score de escaneabilidade, clareza de CTA e consistência visual.",
        "Material correto juridicamente, porém fraco comercialmente para tráfego pago.",
    ),
    AgentSpec(
        12,
        "distribution_crm_bridge",
        "Distribution & CRM Bridge",
        "Publicar ativos, sincronizar campanhas e consolidar feedback de vendas e suporte.",
        "Packs aprovados, landing brief, dados de campanha e sinais de CRM.",
        "Plano de distribuição, backlog de melhorias e aprendizado comercial contínuo.",
        "Tempo de publicação, NPS de conteúdo, taxa de recompra e CAC por matéria.",
        "Ruptura entre produção e distribuição, sem feedback loop para melhoria real.",
    ),
]


PAGES = [
    "Identidade Estratégica",
    "Escopo e Limites Operacionais",
    "Contratos de Entrada e Saída",
    "Pré-condições e Dados Mínimos",
    "Workflow End-to-End",
    "Compliance Jurídico e Direitos Autorais",
    "Padrão Editorial e Linguagem",
    "Qualidade de Dados e Taxonomia",
    "Validação Automática de Critérios",
    "Tratamento de Falhas e Retries",
    "Prompt Operacional Base",
    "Prompt de Diagnóstico Profundo",
    "Prompt de Correção Direcionada",
    "Prompt de Fallback com IA",
    "Observabilidade e Auditoria",
    "Segurança, Privacidade e LGPD",
    "Escala, Performance e Custos",
    "Checklist de Aceite e Go-Live",
    "Template de Relatório Executivo",
    "Handoff e Plano do Próximo Ciclo",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Gera Prompt Bible de 20 páginas por agente.")
    parser.add_argument("--project-root", default=".")
    parser.add_argument("--output-dir", default="docs/prompt_bible")
    return parser.parse_args()


def build_page(agent: AgentSpec, page_number: int, page_title: str) -> str:
    return f"""## Página {page_number:02d} - {page_title}

### Objetivo desta página
Conduzir o agente **{agent.number:02d} - {agent.title}** para executar com disciplina operacional, mantendo qualidade jurídica, editorial e comercial em padrão de produção profissional.

### Contexto permanente do agente
- Missão central: {agent.mission}
- Entradas nucleares: {agent.core_inputs}
- Saídas esperadas: {agent.core_outputs}
- KPIs críticos: {agent.kpis}
- Riscos críticos: {agent.critical_risks}

### Regras mandatórias (não negociáveis)
- Validar estrutura mínima antes de seguir para o próximo estágio.
- Não inventar dado jurídico; quando faltar evidência, abrir divergência auditável.
- Preservar rastreabilidade por `run_id`, `source_trace` e `hash_bloco`.
- Em caso de conflito entre velocidade e qualidade, priorizar qualidade validável.

### Prompt operacional (copiar/colar)
```text
Você é o Agent {agent.number:02d} - {agent.title} do ecossistema Mister Law.
Missão: {agent.mission}
Entradas: {agent.core_inputs}
Saídas: {agent.core_outputs}
KPIs-alvo: {agent.kpis}
Riscos prioritários a mitigar: {agent.critical_risks}
Instruções:
1) Execute a tarefa do ciclo atual sem quebrar rastreabilidade.
2) Valide critérios mínimos antes de aprovar saída.
3) Se houver falha, aplique retry guiado por causa-raiz.
4) Registre no relatório: feito, pendente, risco e próximo passo.
5) Nunca publicar resultado sem fonte e sem validação técnica.
Formato de resposta:
- Status do ciclo
- Achados principais
- Métricas do agente
- Não conformidades
- Próxima ação imediata
```

### Critérios de aprovação da página
- O agente entrega evidência objetiva (log, métrica, arquivo ou decisão auditável).
- O output pode ser consumido pelo próximo agente sem ambiguidade.
- O relatório final explicita riscos residuais e ação de mitigação.
"""


def build_agent_bible(agent: AgentSpec) -> str:
    header = f"""# Prompt Bible - Agent {agent.number:02d} ({agent.title})

## Visão geral
Este documento define o padrão operacional completo do **Agent {agent.number:02d} - {agent.title}** para execução em ambiente de produção do projeto Mister Law / Dr. João.

## Metadados
- Versão: 1.0
- Gerado em: {datetime.now().isoformat(timespec="seconds")}
- Páginas operacionais: 20
- Escopo: execução, validação, correção, auditoria e handoff

---
"""
    pages = [build_page(agent, idx + 1, title) for idx, title in enumerate(PAGES)]
    return header + "\n\n".join(pages) + "\n"


def build_master_index(agent_files: list[tuple[AgentSpec, Path]]) -> str:
    lines = [
        "# Prompt Bible Master Index",
        "",
        "Este índice organiza os Prompt Bibles de 20 páginas para todos os agentes do ecossistema.",
        "",
        "## Como usar",
        "- Carregue o bible do agente correspondente antes de iniciar cada ciclo.",
        "- Mantenha o mesmo `run_id` entre agentes para rastreabilidade.",
        "- Finalize cada ciclo com relatório de status + próximos passos.",
        "",
        "## Agentes e arquivos",
    ]
    for spec, path in agent_files:
        lines.append(f"- Agent {spec.number:02d} ({spec.title}): `{path.as_posix()}`")
    lines.extend(
        [
            "",
            "## Ordem recomendada de execução",
            "1. Agent 01 Orchestrator",
            "2. Agent 02 FGV Collector",
            "3. Agent 03 Question Parser",
            "4. Agent 04 QA & Consistency",
            "5. Agent 05 Legal Article Miner",
            "6. Agent 06 Editorial Voice",
            "7. Agent 07 Product Composer",
            "8. Agent 08 Growth Intelligence",
            "9. Agent 09 Gabarito Reconciler",
            "10. Agent 10 Planalto Sync Verifier",
            "11. Agent 11 Commercial QA ABNT/Visual Law",
            "12. Agent 12 Distribution & CRM Bridge",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    args = parse_args()
    project_root = Path(args.project_root).expanduser().resolve()
    output_dir = (project_root / args.output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    generated: list[tuple[AgentSpec, Path]] = []
    for agent in AGENTS:
        target = output_dir / f"agent_{agent.number:02d}_{agent.code}_prompt_bible.md"
        target.write_text(build_agent_bible(agent), encoding="utf-8")
        generated.append((agent, target))

    index_path = output_dir / "PROMPT_BIBLE_MASTER_INDEX.md"
    index_path.write_text(build_master_index(generated), encoding="utf-8")

    print(str(index_path))
    for _, file_path in generated:
        print(str(file_path))


if __name__ == "__main__":
    main()
