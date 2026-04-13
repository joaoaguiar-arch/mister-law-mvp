from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from mister_law.agents.editorial_voice import EditorialVoiceAgent
from mister_law.agents.legal_article_miner import LegalArticleMinerAgent
from mister_law.agents.product_composer import ProductComposerAgent
from mister_law.agents.qa_consistency import QAConsistencyAgent
from mister_law.agents.question_parser_agent import QuestionParserAgent
from mister_law.config import (
    ArticleMinerConfig,
    EditorialConfig,
    PipelineConfig,
    ProductConfig,
    QAConfig,
)
from mister_law.contracts import QuestionCanonical, StyleProfileJoao
from mister_law.models import PageText


class MVPAgentsTests(unittest.TestCase):
    def test_question_parser_oab_profile(self) -> None:
        parser = QuestionParserAgent(PipelineConfig())
        sample = """
        (OAB/Exame XXXIX)
        O advogado Joao avalia o caso e assinale a afirmativa correta.
        (A) Alternativa A.
        (B) Alternativa B.
        (C) Alternativa C.
        (D) Alternativa D.
        A: Comentario sobre a A.
        B: Comentario sobre a B.
        "C" otirabaG
        """.strip()
        pages = [PageText(page_number=1, raw_text=sample, source="test")]
        records = parser.parse_pages(pages)
        self.assertEqual(len(records), 1)
        record = records[0]
        self.assertEqual(record.gabarito, "C")
        self.assertEqual(record.E, "")
        self.assertTrue(record.A.startswith("Alternativa"))
        self.assertTrue(record.comentario)

    def test_qa_detects_duplicates(self) -> None:
        qa = QAConsistencyAgent(QAConfig(min_confidence=0.4))
        base = QuestionCanonical(
            enunciado="Texto igual com enunciado suficientemente longo para validacao QA.",
            A="A1",
            B="B1",
            C="C1",
            D="D1",
            E="",
            gabarito="A",
            comentario="Comentario",
            area="Direito Civil",
            artigo="art. 5",
            confidence=0.8,
        )
        duplicate = QuestionCanonical(
            enunciado="Texto igual com enunciado suficientemente longo para validacao QA.",
            A="A2",
            B="B2",
            C="C2",
            D="D2",
            E="",
            gabarito="B",
            comentario="Comentario",
            area="Direito Civil",
            artigo="art. 6",
            confidence=0.8,
        )
        approved, report = qa.validate([base, duplicate])
        self.assertEqual(report.total_records, 2)
        self.assertEqual(report.duplicate_records, 1)
        self.assertEqual(len(approved), 1)

    def test_article_miner_generates_incidence(self) -> None:
        miner = LegalArticleMinerAgent(
            ArticleMinerConfig(max_remote_fetches=0, request_timeout_seconds=1)
        )
        records = [
            QuestionCanonical(
                enunciado="Nos termos do art. 5 do EOAB, assinale.",
                A="A",
                B="B",
                C="C",
                D="D",
                E="",
                gabarito="A",
                comentario="Fundamento no art. 5 do EOAB.",
                area="Etica Profissional",
                artigo="",
                confidence=0.9,
            )
        ]
        enriched, incidences = miner.enrich_and_measure(records)
        self.assertEqual(len(enriched), 1)
        self.assertTrue(enriched[0].artigo.startswith("art."))
        self.assertEqual(len(incidences), 1)
        self.assertEqual(incidences[0].qtd_ocorrencias, 2)

    def test_editorial_rewrite_policy(self) -> None:
        agent = EditorialVoiceAgent(EditorialConfig(dr_name="Dr. Joao", max_commentary_chars=280))
        profile = StyleProfileJoao(
            formalidade_alta=True,
            conectores_alvo={"nesse sentido": 10, "assim": 4},
            densidade_normativa_alvo=0.03,
            periodo_medio_palavras=26.0,
            termos_juridicos_referencia=300,
            notas_estilo="Perfil formal",
        )
        record = QuestionCanonical(
            enunciado="Enunciado com base juridica.",
            A="A",
            B="B",
            C="C",
            D="D",
            E="",
            gabarito="D",
            comentario="D: Correta nos termos do artigo citado em razao da excecao legal.",
            area="Direito Civil",
            artigo="art. 5",
            confidence=0.8,
        )
        rewritten = agent.rewrite_records([record], profile)[0]
        self.assertIn("Fonte: base oficial FGV e legislacao Planalto.", rewritten.comentario)
        self.assertLessEqual(len(rewritten.comentario), 280)

    def test_product_composer_outputs_docx_pdf(self) -> None:
        composer = ProductComposerAgent(ProductConfig(packs_per_run=1))
        profile = StyleProfileJoao(
            formalidade_alta=True,
            conectores_alvo={"portanto": 2},
            densidade_normativa_alvo=0.02,
            periodo_medio_palavras=24.0,
            termos_juridicos_referencia=100,
            notas_estilo="ok",
        )
        record = QuestionCanonical(
            enunciado="Analise o caso pratico e assinale a correta.",
            A="Alt A",
            B="Alt B",
            C="Alt C",
            D="Alt D",
            E="",
            gabarito="B",
            comentario="Comentario estrategico.",
            area="Processo Civil",
            artigo="art. 321",
            confidence=0.9,
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            packs = composer.compose(
                records=[record],
                incidences=[],
                style_profile=profile,
                dr_name="Dr. Joao",
                output_dir=temp_dir,
            )
            self.assertEqual(len(packs), 1)
            docx_path = Path(packs[0].assets_word_pdf["docx"])
            pdf_path = Path(packs[0].assets_word_pdf["pdf"])
            self.assertTrue(docx_path.exists())
            self.assertTrue(pdf_path.exists())


if __name__ == "__main__":
    unittest.main()
