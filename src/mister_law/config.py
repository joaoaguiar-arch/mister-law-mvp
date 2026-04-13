from dataclasses import dataclass, field


@dataclass(slots=True)
class PDFReadConfig:
    """Configurações de leitura de PDF com fallback entre backends."""

    preferred_backends: list[str] = field(
        default_factory=lambda: ["pymupdf", "pdfplumber", "pypdf"]
    )
    minimum_chars_per_page: int = 50


@dataclass(slots=True)
class DetectionConfig:
    """Configurações para detectar e validar questões."""

    require_all_alternatives: bool = True
    minimum_statement_chars: int = 40
    valid_alternatives: tuple[str, ...] = ("A", "B", "C", "D", "E")
    commentary_markers: tuple[str, ...] = (
        "comentário",
        "comentario",
        "fundamentação",
        "fundamentacao",
        "justificativa",
        "gabarito",
    )
    noise_markers: tuple[str, ...] = (
        "sumário",
        "sumario",
        "isbn",
        "todos os direitos reservados",
        "catalogação",
        "ficha catalográfica",
        "ficha catalografica",
    )


@dataclass(slots=True)
class PipelineConfig:
    pdf: PDFReadConfig = field(default_factory=PDFReadConfig)
    detection: DetectionConfig = field(default_factory=DetectionConfig)


@dataclass(slots=True)
class QAConfig:
    min_confidence: float = 0.65
    allow_empty_E: bool = True
    max_duplicate_ratio: float = 0.1


@dataclass(slots=True)
class ArticleMinerConfig:
    source_policy: str = "FGV + Planalto"
    request_timeout_seconds: int = 12
    max_remote_fetches: int = 80


@dataclass(slots=True)
class EditorialConfig:
    dr_name: str = "Dr. Joao"
    enforce_rewrite_policy: bool = True
    max_commentary_chars: int = 520


@dataclass(slots=True)
class ProductConfig:
    pilot_questions: int = 200
    packs_per_run: int = 1
    output_root: str = "outputs"
    difficulty_default: str = "intermediario"


@dataclass(slots=True)
class MVPConfig:
    pipeline: PipelineConfig = field(default_factory=PipelineConfig)
    qa: QAConfig = field(default_factory=QAConfig)
    article_miner: ArticleMinerConfig = field(default_factory=ArticleMinerConfig)
    editorial: EditorialConfig = field(default_factory=EditorialConfig)
    product: ProductConfig = field(default_factory=ProductConfig)
