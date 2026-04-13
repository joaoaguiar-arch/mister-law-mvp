from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path

from mister_law.config import ProductConfig
from mister_law.contracts import ArticleIncidence, ProductPack, QuestionCanonical, StyleProfileJoao


class ProductComposerAgent:
    """
    Agente 7 - composicao de pacote comercial em DOCX e PDF.
    """

    def __init__(self, config: ProductConfig) -> None:
        self.config = config

    def compose(
        self,
        *,
        records: list[QuestionCanonical],
        incidences: list[ArticleIncidence],
        style_profile: StyleProfileJoao,
        dr_name: str,
        output_dir: str | Path,
    ) -> list[ProductPack]:
        output_path = Path(output_dir).expanduser().resolve()
        output_path.mkdir(parents=True, exist_ok=True)
        grouped = self._group_by_matter(records)
        priority = self._priority_matters(grouped)

        packs: list[ProductPack] = []
        for matter in priority[: self.config.packs_per_run]:
            matter_records = grouped[matter]
            pack_dir = output_path / self._slug(matter)
            pack_dir.mkdir(parents=True, exist_ok=True)

            docx_path = pack_dir / f"{self._slug(matter)}.docx"
            pdf_path = pack_dir / f"{self._slug(matter)}.pdf"
            self._write_docx(docx_path, matter, matter_records, dr_name, style_profile)
            self._write_pdf(pdf_path, matter, matter_records, dr_name)

            coverage = self._article_coverage(matter, incidences)
            pack = ProductPack(
                materia=matter,
                faixa_temas=self._build_theme_range(matter_records),
                qtd_questoes=len(matter_records),
                nivel_dificuldade=self.config.difficulty_default,
                cobertura_artigos=coverage,
                assets_word_pdf={
                    "docx": str(docx_path),
                    "pdf": str(pdf_path),
                },
            )
            packs.append(pack)
        return packs

    @staticmethod
    def _group_by_matter(records: list[QuestionCanonical]) -> dict[str, list[QuestionCanonical]]:
        grouped: dict[str, list[QuestionCanonical]] = defaultdict(list)
        for record in records:
            matter = record.area or "Materia Geral"
            grouped[matter].append(record)
        return grouped

    @staticmethod
    def _priority_matters(grouped: dict[str, list[QuestionCanonical]]) -> list[str]:
        ranked = sorted(grouped.items(), key=lambda item: len(item[1]), reverse=True)
        return [matter for matter, _ in ranked]

    @staticmethod
    def _build_theme_range(records: list[QuestionCanonical]) -> list[str]:
        words: Counter[str] = Counter()
        for record in records:
            for token in record.enunciado.lower().split():
                if len(token) < 6:
                    continue
                words[token.strip(".,;:()[]{}")] += 1
        return [word for word, _ in words.most_common(6)]

    @staticmethod
    def _article_coverage(matter: str, incidences: list[ArticleIncidence]) -> list[str]:
        filtered = [inc for inc in incidences if inc.materia == matter]
        filtered.sort(key=lambda inc: inc.qtd_ocorrencias, reverse=True)
        return [f"{inc.artigo_norm} ({inc.diploma})" for inc in filtered[:8]]

    def _write_docx(
        self,
        target: Path,
        matter: str,
        records: list[QuestionCanonical],
        dr_name: str,
        style_profile: StyleProfileJoao,
    ) -> None:
        from docx import Document
        from docx.enum.text import WD_ALIGN_PARAGRAPH
        from docx.shared import Cm, Pt

        doc = Document()
        section = doc.sections[0]
        section.left_margin = Cm(3.0)
        section.right_margin = Cm(2.0)
        section.top_margin = Cm(3.0)
        section.bottom_margin = Cm(2.0)

        normal = doc.styles["Normal"]
        normal.font.name = "Times New Roman"
        normal.font.size = Pt(12)

        title = doc.add_paragraph(f"Caderno OAB 1a Fase - {matter}")
        title.runs[0].bold = True
        title.runs[0].font.size = Pt(16)
        title.alignment = WD_ALIGN_PARAGRAPH.CENTER

        subtitle = doc.add_paragraph(
            f"Autor editorial: {dr_name} | Estilo tecnico-comercial com Visual Law pragmatica"
        )
        subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER

        profile_text = (
            f"Perfil de estilo: periodo medio {style_profile.periodo_medio_palavras:.1f} palavras; "
            f"densidade normativa {style_profile.densidade_normativa_alvo:.4f}."
        )
        doc.add_paragraph(profile_text)
        doc.add_paragraph("")

        for idx, record in enumerate(records, start=1):
            q_title = doc.add_paragraph(f"Questao {idx}")
            q_title.runs[0].bold = True
            doc.add_paragraph(record.enunciado)
            for alt in ["A", "B", "C", "D"]:
                doc.add_paragraph(f"{alt}) {getattr(record, alt)}")

            gabarito_box = doc.add_paragraph(f"Gabarito estrategico: {record.gabarito or 'N/A'}")
            gabarito_box.runs[0].bold = True
            doc.add_paragraph(f"Fundamentacao: {record.comentario}")
            if record.artigo:
                doc.add_paragraph(f"Artigo-chave: {record.artigo}")
            doc.add_paragraph("-" * 40)

        doc.save(str(target))

    def _write_pdf(
        self,
        target: Path,
        matter: str,
        records: list[QuestionCanonical],
        dr_name: str,
    ) -> None:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import (
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
            TableStyle,
        )

        document = SimpleDocTemplate(
            str(target),
            pagesize=A4,
            leftMargin=3 * cm,
            rightMargin=2 * cm,
            topMargin=3 * cm,
            bottomMargin=2 * cm,
        )
        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "TitleLaw",
            parent=styles["Title"],
            fontName="Times-Roman",
            fontSize=18,
            leading=22,
            textColor=colors.HexColor("#1f3b5c"),
        )
        body_style = ParagraphStyle(
            "BodyLaw",
            parent=styles["BodyText"],
            fontName="Times-Roman",
            fontSize=11.5,
            leading=16,
        )

        story = [
            Paragraph(f"Caderno OAB 1a Fase - {matter}", title_style),
            Spacer(1, 0.3 * cm),
            Paragraph(f"Autor editorial: {dr_name}", body_style),
            Spacer(1, 0.5 * cm),
        ]

        for idx, record in enumerate(records, start=1):
            story.append(Paragraph(f"<b>Questao {idx}</b>", body_style))
            story.append(Paragraph(record.enunciado, body_style))
            for alt in ["A", "B", "C", "D"]:
                story.append(Paragraph(f"{alt}) {getattr(record, alt)}", body_style))

            highlight = Table(
                [[f"Gabarito: {record.gabarito or 'N/A'}", f"Artigo: {record.artigo or 'N/A'}"]],
                colWidths=[8 * cm, 8 * cm],
            )
            highlight.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (1, 0), colors.HexColor("#e9f2ff")),
                        ("TEXTCOLOR", (0, 0), (1, 0), colors.HexColor("#123254")),
                        ("FONTNAME", (0, 0), (1, 0), "Times-Bold"),
                        ("FONTSIZE", (0, 0), (1, 0), 10),
                        ("BOX", (0, 0), (1, 0), 0.5, colors.HexColor("#7aa5d8")),
                    ]
                )
            )
            story.append(highlight)
            story.append(Paragraph(f"Comentario: {record.comentario}", body_style))
            story.append(Spacer(1, 0.5 * cm))

        document.build(story)

    @staticmethod
    def _slug(value: str) -> str:
        slug = value.casefold()
        slug = (
            slug.replace(" ", "_")
            .replace("/", "_")
            .replace("\\", "_")
            .replace("-", "_")
            .replace("__", "_")
        )
        for mark in ["á", "à", "ã", "â"]:
            slug = slug.replace(mark, "a")
        for mark in ["é", "ê"]:
            slug = slug.replace(mark, "e")
        for mark in ["í"]:
            slug = slug.replace(mark, "i")
        for mark in ["ó", "ô", "õ"]:
            slug = slug.replace(mark, "o")
        for mark in ["ú", "ü"]:
            slug = slug.replace(mark, "u")
        slug = slug.replace("ç", "c")
        return slug.strip("_")
