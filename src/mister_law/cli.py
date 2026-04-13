from __future__ import annotations

import argparse
import json
from pathlib import Path

from mister_law.agents import MVPOrchestrator, RunInputs
from mister_law.apps import StudyAppBuilder
from mister_law.pipeline import ExtractionPipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mister-law",
        description="Pipeline juridico editorial + ecossistema MVP de agentes.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    extract = subparsers.add_parser("extract", help="Executa extracao simples em um PDF.")
    extract.add_argument("pdf_path", help="Caminho do PDF de entrada.")
    extract.add_argument(
        "--output-dir",
        default="outputs",
        help="Diretorio para salvar o dataset.",
    )
    extract.add_argument(
        "--preview",
        action="store_true",
        help="Imprime no terminal os primeiros registros extraidos.",
    )
    extract.add_argument(
        "--preview-limit",
        type=int,
        default=2,
        help="Quantidade de registros no preview.",
    )

    mvp = subparsers.add_parser(
        "run-mvp",
        help="Executa o ecossistema MVP Dr. Joao (8 agentes).",
    )
    mvp.add_argument("--oab-pdf", required=True, help="PDF base de questoes OAB.")
    mvp.add_argument("--tcc-pdf", required=True, help="Monografia modelo de estilo.")
    mvp.add_argument(
        "--legal-dict-pdf",
        required=True,
        help="Dicionario juridico para base lexical.",
    )
    mvp.add_argument(
        "--pt-dict-pdf",
        required=True,
        help="Dicionario de portugues para normalizacao lexical.",
    )
    mvp.add_argument(
        "--output-dir",
        default="outputs",
        help="Diretorio raiz de artefatos.",
    )
    mvp.add_argument(
        "--pilot-size",
        type=int,
        default=200,
        help="Quantidade alvo de questoes no piloto.",
    )
    mvp.add_argument(
        "--dr-name",
        default="Dr. Joao",
        help="Nome autoral aplicado nos materiais.",
    )

    app = subparsers.add_parser(
        "build-study-app",
        help="Gera aplicação web interativa (quiz, flashcards e mapa mental).",
    )
    app.add_argument(
        "--dataset-jsonl",
        required=True,
        help="Caminho para question_canonical.jsonl",
    )
    app.add_argument(
        "--output-dir",
        required=True,
        help="Diretório de saída da aplicação.",
    )
    app.add_argument(
        "--title",
        default="Dr. Joao - OAB 1a Fase",
        help="Título comercial da aplicação.",
    )
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "extract":
        pipeline = ExtractionPipeline()
        result = pipeline.extract_to_dataset(
            pdf_path=Path(args.pdf_path),
            output_dir=Path(args.output_dir),
        )
        print(f"Registros extraidos: {result['records']}")
        print(f"JSONL: {result['jsonl']}")
        print(f"CSV: {result['csv']}")

        if args.preview:
            records = pipeline.extract(args.pdf_path)
            for idx, record in enumerate(records[: args.preview_limit], start=1):
                print(f"\n--- Questao {idx} ---")
                print(json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
        return

    if args.command == "run-mvp":
        orchestrator = MVPOrchestrator()
        artifacts = orchestrator.run(
            RunInputs(
                oab_pdf_path=args.oab_pdf,
                tcc_pdf_path=args.tcc_pdf,
                legal_dictionary_pdf_path=args.legal_dict_pdf,
                pt_dictionary_pdf_path=args.pt_dict_pdf,
                output_dir=args.output_dir,
                pilot_size=args.pilot_size,
                dr_name=args.dr_name,
            )
        )
        print("MVP executado com sucesso.")
        print(json.dumps(artifacts.to_dict(), ensure_ascii=False, indent=2))
        return

    if args.command == "build-study-app":
        builder = StudyAppBuilder()
        artifacts = builder.build(
            dataset_jsonl=args.dataset_jsonl,
            output_dir=args.output_dir,
            app_title=args.title,
        )
        print("Aplicação de estudo gerada com sucesso.")
        print(json.dumps(artifacts.to_dict(), ensure_ascii=False, indent=2))
        return


if __name__ == "__main__":
    main()
