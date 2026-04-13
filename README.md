# Mister Law

Professional legal intelligence pipeline for extracting OAB-style questions from complex PDFs, enriching legal signals, and producing commercial-ready study products.

## Why This Project Exists

Mister Law is designed to compete at a professional level in legal education publishing. It combines robust PDF parsing, legal analytics, editorial rewriting, and product generation into one operational system.

Core goals:

1. Extract legal questions from noisy, large PDFs.
2. Reconstruct question structure with editorial precision.
3. Detect answer keys, including reversed markers like `otirabaG`.
4. Classify legal area and identify relevant `art.` citations.
5. Generate structured datasets for analytics and growth strategy.
6. Publish premium DOCX/PDF products with ABNT + Visual Law direction.

## 8-Agent Architecture

1. `Agent 1 - Orchestrator`: scheduling, retries, audit logs, run versioning.
2. `Agent 2 - FGV Collector`: official source indexing and trace normalization.
3. `Agent 3 - Question Parser`: question reconstruction and canonical schema output.
4. `Agent 4 - QA & Consistency`: structural validation, deduplication, confidence checks.
5. `Agent 5 - Legal Article Miner`: legal article extraction and incidence analytics.
6. `Agent 6 - Editorial Voice`: rewrite engine aligned with Dr. Joao's style profile.
7. `Agent 7 - Product Composer`: DOCX/PDF packs for commercial distribution.
8. `Agent 8 - Growth Intelligence`: landing-page briefs and paid-traffic creative matrix.

## Canonical Contracts

- `QuestionCanonical`: `enunciado, A, B, C, D, E, gabarito, comentario, area, artigo`
- `ArticleIncidence`: article frequency by legal area and exam context
- `SourceTrace`: provenance metadata for legal and editorial traceability
- `StyleProfileJoao`: style metrics and cohesion constraints
- `ProductPack`: product metadata and generated assets
- `LandingBrief`: growth and conversion-oriented campaign framing

## Quick Start

```bash
python -m venv .venv
source .venv/bin/activate  # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

Run tests:

```bash
pytest
```

## CLI Usage

Simple extraction:

```bash
python -m mister_law.cli extract "path/to/file.pdf" --output-dir outputs --preview
```

Full MVP run:

```bash
python -m mister_law.cli run-mvp \
  --oab-pdf "C:/.../Como Passar na OAB 1ª Fase 5 000 Questoes Comentadas.pdf" \
  --tcc-pdf "C:/.../TCC - JOAO PEDRO - COM ATUALIZACOES FINAIS PDF.pdf" \
  --legal-dict-pdf "C:/.../Dicionario Juridico.pdf" \
  --pt-dict-pdf "C:/.../dicionario-pt.pdf" \
  --output-dir outputs \
  --pilot-size 200 \
  --dr-name "Dr. Joao"
```

Hourly loop with automatic 12h checkpoint:

```bash
python scripts/ops/hourly_mvp_loop.py \
  --project-root . \
  --output-root outputs \
  --end-at "2026-04-08 08:00:00" \
  --timezone "America/Sao_Paulo" \
  --pilot-base 200 \
  --pilot-step 10 \
  --pilot-max 260 \
  --max-retries 2 \
  --timeout-seconds 3300 \
  --checkpoint-hours 12
```

## Output Artifacts Per Run

- `datasets/question_canonical.(jsonl|csv|parquet)`
- `datasets/question_internal.jsonl`
- `reports/qa_report.json`
- `reports/article_incidence.json`
- `reports/style_profile_joao.json`
- `reports/landing_brief.json`
- `reports/compliance_report.json`
- `reports/packs_manifest.json`
- `reports/audit.jsonl`
- `products/<subject>/*.docx` and `*.pdf`

## Engineering Standards

- GitHub Actions CI for lint, type-check, and tests
- Dependabot for dependency hygiene
- CodeQL for static security analysis
- CODEOWNERS + PR templates for high-signal reviews

## Commercial Positioning

Mister Law is built as a global-ready legal content engine:

- data-driven editorial quality
- scalable product operations
- reproducible legal analytics
- growth-integrated publishing workflow
