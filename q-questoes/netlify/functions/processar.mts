import type { Context } from "@netlify/functions";
import JSZip from "jszip";
import pdfParse from "pdf-parse";

type Questao = {
  enunciado: string;
  alternativas: string[];
  correta: number;
  explicacao: string;
  planalto: string;
  fgv: string;
};

export default async (req: Request, _context: Context) => {
  if (req.method !== "POST") {
    return new Response(JSON.stringify({ error: "Method not allowed" }), {
      status: 405,
      headers: { "Content-Type": "application/json" },
    });
  }

  const formData = await req.formData();
  const file = formData.get("file");

  if (!(file instanceof File)) {
    return new Response(JSON.stringify({ error: "Missing zip file in form field 'file'." }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }

  const buffer = Buffer.from(await file.arrayBuffer());
  const zip = await JSZip.loadAsync(buffer);

  const questoes: Questao[] = [];
  let count = 0;

  for (const filename of Object.keys(zip.files)) {
    if (!filename.toLowerCase().endsWith(".pdf")) continue;

    const pdfBuffer = await zip.files[filename].async("nodebuffer");
    const data = await pdfParse(pdfBuffer);
    const texto = (data.text || "").replace(/\s+/g, " ").trim();
    const baseEnunciado = texto.slice(0, 200) || "Questao baseada no PDF enviado";

    for (let i = 0; i < 20; i += 1) {
      questoes.push({
        enunciado: baseEnunciado,
        alternativas: [
          "Alternativa A",
          "Alternativa B",
          "Alternativa C",
          "Alternativa D",
        ],
        correta: 1,
        explicacao:
          "Base legal simulada (Planalto): Art. 5o da Constituicao Federal. " +
          "A resposta correta esta alinhada ao principio constitucional identificado no texto do PDF.",
        planalto: "https://www.planalto.gov.br/ccivil_03/constituicao/constituicao.htm",
        fgv: "https://conhecimento.fgv.br",
      });

      count += 1;
      if (count >= 100) break;
    }

    if (count >= 100) break;
  }

  return new Response(JSON.stringify(questoes), {
    headers: { "Content-Type": "application/json" },
  });
};
