from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class StudyAppArtifacts:
    output_dir: str
    index_html: str
    data_json: str

    def to_dict(self) -> dict[str, str]:
        return {
            "output_dir": self.output_dir,
            "index_html": self.index_html,
            "data_json": self.data_json,
        }


class StudyAppBuilder:
    """
    Gera uma aplicação web estática com:
    - Quiz comentado
    - Flashcards
    - Mapa mental (Mermaid) por área/artigo
    """

    LEAK_RE = re.compile(
        r"\b(?:correta|incorreta|corretas|incorretas|otirabag)\b",
        flags=re.IGNORECASE,
    )

    def build(
        self,
        *,
        dataset_jsonl: str | Path,
        output_dir: str | Path,
        app_title: str = "Dr. João - OAB 1ª Fase",
    ) -> StudyAppArtifacts:
        source_path = Path(dataset_jsonl).expanduser().resolve()
        if not source_path.exists():
            raise FileNotFoundError(f"Dataset não encontrado: {source_path}")

        target_dir = Path(output_dir).expanduser().resolve()
        target_dir.mkdir(parents=True, exist_ok=True)

        questions = self._load_questions(source_path)
        if not questions:
            raise RuntimeError("Nenhuma questão válida encontrada no dataset informado.")

        summary = self._build_summary(questions)
        mindmap = self._build_mindmap(questions)

        payload = {
            "meta": {
                "title": app_title,
                "generated_at": datetime.now().isoformat(timespec="seconds"),
                "source_dataset": str(source_path),
            },
            "summary": summary,
            "mindmap_mermaid": mindmap,
            "questions": questions,
        }

        data_path = target_dir / "app_data.json"
        data_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

        html = self._render_html(app_title=app_title)
        html = html.replace("__APP_DATA__", json.dumps(payload, ensure_ascii=False))
        html = html.replace("__APP_TITLE__", app_title)
        html = html.replace("__GENERATED_AT__", payload["meta"]["generated_at"])

        index_path = target_dir / "index.html"
        index_path.write_text(html, encoding="utf-8")

        return StudyAppArtifacts(
            output_dir=str(target_dir),
            index_html=str(index_path),
            data_json=str(data_path),
        )

    def _load_questions(self, dataset_path: Path) -> list[dict[str, Any]]:
        records: list[dict[str, Any]] = []
        with dataset_path.open("r", encoding="utf-8") as fh:
            for idx, line in enumerate(fh, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except Exception:
                    continue

                if not self._is_valid_question(row):
                    continue

                records.append(
                    {
                        "id": idx,
                        "enunciado": str(row.get("enunciado", "")).strip(),
                        "A": str(row.get("A", "")).strip(),
                        "B": str(row.get("B", "")).strip(),
                        "C": str(row.get("C", "")).strip(),
                        "D": str(row.get("D", "")).strip(),
                        "E": str(row.get("E", "")).strip(),
                        "gabarito": str(row.get("gabarito", "")).strip().upper(),
                        "comentario": str(row.get("comentario", "")).strip(),
                        "area": str(row.get("area", "Geral")).strip() or "Geral",
                        "artigo": str(row.get("artigo", "")).strip(),
                    }
                )
        return records

    def _is_valid_question(self, row: dict[str, Any]) -> bool:
        enunciado = str(row.get("enunciado", "")).strip()
        if len(enunciado) < 20:
            return False
        for alt in ("A", "B", "C", "D"):
            if not str(row.get(alt, "")).strip():
                return False
        gab = str(row.get("gabarito", "")).strip().upper()
        if gab not in {"A", "B", "C", "D", "E"}:
            return False
        return True

    def _build_summary(self, questions: list[dict[str, Any]]) -> dict[str, Any]:
        area_counter: Counter[str] = Counter()
        article_counter: Counter[str] = Counter()
        leak_count = 0
        for q in questions:
            area_counter.update([q["area"]])
            if q["artigo"]:
                article_counter.update([q["artigo"]])
            alts = [q["A"], q["B"], q["C"], q["D"]]
            if any(self.LEAK_RE.search(item or "") for item in alts):
                leak_count += 1

        return {
            "total_questions": len(questions),
            "areas": area_counter.most_common(15),
            "articles": article_counter.most_common(15),
            "alt_commentary_leak_rate_pct": round((leak_count / max(1, len(questions))) * 100, 2),
        }

    def _build_mindmap(self, questions: list[dict[str, Any]]) -> str:
        area_article_counter: dict[str, Counter[str]] = defaultdict(Counter)
        for q in questions:
            area = q["area"] or "Geral"
            article = q["artigo"] or "sem artigo"
            area_article_counter[area].update([article])

        lines = ["mindmap", "  root((OAB 1a Fase))"]
        for area, counter in sorted(
            area_article_counter.items(), key=lambda item: sum(item[1].values()), reverse=True
        )[:8]:
            area_label = self._clean_node_label(area)
            lines.append(f"    {area_label}")
            for article, qty in counter.most_common(6):
                article_label = self._clean_node_label(f"{article} ({qty})")
                lines.append(f"      {article_label}")
        return "\n".join(lines)

    @staticmethod
    def _clean_node_label(text: str) -> str:
        cleaned = text.replace('"', "'").replace("(", "-").replace(")", "")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if not cleaned:
            return "sem_dado"
        return cleaned

    @staticmethod
    def _render_html(*, app_title: str) -> str:
        return f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{app_title}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Merriweather:wght@400;700;900&family=Space+Grotesk:wght@400;500;700&display=swap" rel="stylesheet">
  <style>
    :root {{
      --bg-0: #09172b;
      --bg-1: #122844;
      --panel: #f6f2e9;
      --panel-2: #fffdf9;
      --ink: #1f2630;
      --ink-soft: #3f4b5c;
      --accent: #b56c1b;
      --accent-2: #0f6a64;
      --ok: #157347;
      --err: #a61b29;
      --shadow: 0 18px 40px rgba(9, 23, 43, 0.25);
      --radius: 18px;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Space Grotesk", "Segoe UI", sans-serif;
      color: var(--ink);
      background:
        radial-gradient(1200px 700px at -10% -20%, rgba(255, 199, 90, 0.12), transparent 60%),
        radial-gradient(900px 500px at 110% 0%, rgba(16, 173, 157, 0.1), transparent 55%),
        linear-gradient(150deg, var(--bg-0), var(--bg-1));
      min-height: 100vh;
    }}
    .wrap {{
      max-width: 1250px;
      margin: 0 auto;
      padding: 24px;
      animation: rise .6s ease both;
    }}
    .hero {{
      display: grid;
      grid-template-columns: 1.3fr .9fr;
      gap: 18px;
      margin-bottom: 18px;
    }}
    .card {{
      background: linear-gradient(180deg, var(--panel), var(--panel-2));
      border-radius: var(--radius);
      box-shadow: var(--shadow);
      padding: 18px;
      border: 1px solid rgba(14, 42, 63, 0.08);
    }}
    h1, h2, h3 {{
      margin: 0 0 10px;
      font-family: "Merriweather", Georgia, serif;
      letter-spacing: .2px;
    }}
    h1 {{
      font-size: clamp(1.5rem, 3vw, 2.3rem);
      color: #0f2540;
    }}
    .meta {{
      color: var(--ink-soft);
      font-size: .93rem;
    }}
    .stats {{
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 10px;
    }}
    .stat {{
      border-radius: 12px;
      background: #fff;
      border: 1px solid rgba(15, 37, 64, .08);
      padding: 12px;
    }}
    .stat b {{
      display: block;
      font-size: 1.2rem;
      color: #122844;
    }}
    .controls {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 12px;
    }}
    button, select {{
      font: inherit;
      border-radius: 12px;
      border: 1px solid rgba(15, 37, 64, .2);
      background: #fff;
      padding: 10px 12px;
      cursor: pointer;
      transition: transform .2s ease, background .2s ease, color .2s ease;
    }}
    button:hover {{
      transform: translateY(-1px);
    }}
    .btn-primary {{
      background: var(--accent);
      color: #fff;
      border: none;
    }}
    .btn-secondary {{
      background: var(--accent-2);
      color: #fff;
      border: none;
    }}
    .mode {{
      display: none;
      animation: fade .35s ease both;
    }}
    .mode.active {{
      display: block;
    }}
    .question-title {{
      font-family: "Merriweather", Georgia, serif;
      font-size: 1.08rem;
      line-height: 1.65;
      margin-bottom: 14px;
    }}
    .alts {{
      display: grid;
      gap: 8px;
    }}
    .alt {{
      text-align: left;
      background: #fff;
    }}
    .alt.correct {{
      background: #eaf8ef;
      border-color: rgba(21, 115, 71, .35);
      color: #0e4c30;
    }}
    .alt.wrong {{
      background: #fdeef0;
      border-color: rgba(166, 27, 41, .3);
      color: #6f1320;
    }}
    .feedback {{
      margin-top: 12px;
      border-radius: 14px;
      padding: 12px;
      background: #fff;
      border: 1px dashed rgba(15, 37, 64, .2);
      display: none;
    }}
    .feedback.active {{
      display: block;
    }}
    .progress {{
      height: 12px;
      border-radius: 999px;
      background: rgba(15, 37, 64, .12);
      overflow: hidden;
      margin: 12px 0;
    }}
    .progress > span {{
      display: block;
      height: 100%;
      width: 0%;
      background: linear-gradient(90deg, var(--accent), #f3b15c);
      transition: width .35s ease;
    }}
    .flash-wrap {{
      perspective: 1200px;
    }}
    .flashcard {{
      min-height: 320px;
      position: relative;
      transform-style: preserve-3d;
      transition: transform .6s ease;
      cursor: pointer;
    }}
    .flashcard.flipped {{
      transform: rotateY(180deg);
    }}
    .face {{
      position: absolute;
      inset: 0;
      backface-visibility: hidden;
      border-radius: 14px;
      padding: 16px;
      border: 1px solid rgba(15, 37, 64, .15);
      background: #fff;
      overflow-y: auto;
    }}
    .face.back {{
      transform: rotateY(180deg);
      background: #fff9f0;
    }}
    #mindmap {{
      min-height: 350px;
      overflow: auto;
      border-radius: 14px;
      border: 1px solid rgba(15, 37, 64, .14);
      background: #fff;
      padding: 10px;
    }}
    .chip-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-top: 12px;
    }}
    .chip {{
      background: #fff;
      border: 1px solid rgba(15, 37, 64, .12);
      border-radius: 999px;
      padding: 6px 10px;
      font-size: .86rem;
    }}
    @media (max-width: 980px) {{
      .hero {{
        grid-template-columns: 1fr;
      }}
      .stats {{
        grid-template-columns: repeat(3, 1fr);
      }}
    }}
    @media (max-width: 700px) {{
      .stats {{
        grid-template-columns: repeat(2, 1fr);
      }}
      .wrap {{
        padding: 14px;
      }}
    }}
    @keyframes rise {{
      from {{ transform: translateY(8px); opacity: .2; }}
      to {{ transform: translateY(0); opacity: 1; }}
    }}
    @keyframes fade {{
      from {{ opacity: .2; transform: translateY(4px); }}
      to {{ opacity: 1; transform: translateY(0); }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <div class="hero">
      <section class="card">
        <h1>__APP_TITLE__</h1>
        <p class="meta">Aplicação interativa de estudo | Gerado em: __GENERATED_AT__</p>
        <div class="chip-row" id="topAreas"></div>
      </section>
      <section class="card">
        <div class="stats">
          <div class="stat"><span>Questões</span><b id="statTotal">0</b></div>
          <div class="stat"><span>Acertos Quiz</span><b id="statHits">0</b></div>
          <div class="stat"><span>Progresso</span><b id="statProgress">0%</b></div>
          <div class="stat"><span>Áreas</span><b id="statAreas">0</b></div>
        </div>
      </section>
    </div>

    <section class="card">
      <div class="controls">
        <button class="btn-primary" id="modeQuizBtn">Quiz Comentado</button>
        <button class="btn-secondary" id="modeFlashBtn">Flashcards</button>
        <button id="modeMindBtn">Mapa Mental</button>
        <select id="areaFilter"></select>
        <button id="prevBtn">Anterior</button>
        <button id="nextBtn">Próxima</button>
      </div>

      <div class="progress"><span id="progressBar"></span></div>

      <div id="quizMode" class="mode active">
        <div class="question-title" id="quizEnunciado"></div>
        <div class="alts" id="quizAlternativas"></div>
        <div class="feedback" id="quizFeedback"></div>
      </div>

      <div id="flashMode" class="mode">
        <div class="flash-wrap">
          <div class="flashcard" id="flashCard">
            <div class="face front">
              <h3>Flashcard · Frente</h3>
              <div id="flashFront"></div>
            </div>
            <div class="face back">
              <h3>Flashcard · Verso</h3>
              <div id="flashBack"></div>
            </div>
          </div>
        </div>
      </div>

      <div id="mindMode" class="mode">
        <h3>Mapa Mental por Área e Artigo</h3>
        <div id="mindmap"></div>
      </div>
    </section>
  </div>

  <script type="module">
    import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
    const APP_DATA = __APP_DATA__;
    const state = {{
      mode: 'quiz',
      filter: 'Todas',
      index: 0,
      answers: {{}},
      hits: 0
    }};

    const els = {{
      statTotal: document.getElementById('statTotal'),
      statHits: document.getElementById('statHits'),
      statProgress: document.getElementById('statProgress'),
      statAreas: document.getElementById('statAreas'),
      topAreas: document.getElementById('topAreas'),
      areaFilter: document.getElementById('areaFilter'),
      progressBar: document.getElementById('progressBar'),
      quizEnunciado: document.getElementById('quizEnunciado'),
      quizAlternativas: document.getElementById('quizAlternativas'),
      quizFeedback: document.getElementById('quizFeedback'),
      modeQuizBtn: document.getElementById('modeQuizBtn'),
      modeFlashBtn: document.getElementById('modeFlashBtn'),
      modeMindBtn: document.getElementById('modeMindBtn'),
      quizMode: document.getElementById('quizMode'),
      flashMode: document.getElementById('flashMode'),
      mindMode: document.getElementById('mindMode'),
      prevBtn: document.getElementById('prevBtn'),
      nextBtn: document.getElementById('nextBtn'),
      flashCard: document.getElementById('flashCard'),
      flashFront: document.getElementById('flashFront'),
      flashBack: document.getElementById('flashBack'),
      mindmap: document.getElementById('mindmap')
    }};

    function filteredQuestions() {{
      if (state.filter === 'Todas') return APP_DATA.questions;
      return APP_DATA.questions.filter(q => q.area === state.filter);
    }}

    function currentQuestion() {{
      const items = filteredQuestions();
      if (!items.length) return null;
      if (state.index >= items.length) state.index = items.length - 1;
      if (state.index < 0) state.index = 0;
      return items[state.index];
    }}

    function updateStats() {{
      const items = filteredQuestions();
      const answered = Object.keys(state.answers).length;
      const progress = items.length ? Math.round((answered / items.length) * 100) : 0;
      els.statTotal.textContent = String(items.length);
      els.statHits.textContent = String(state.hits);
      els.statProgress.textContent = progress + '%';
      els.statAreas.textContent = String(APP_DATA.summary.areas.length);
      els.progressBar.style.width = progress + '%';
    }}

    function renderTopAreas() {{
      els.topAreas.innerHTML = '';
      APP_DATA.summary.areas.slice(0, 6).forEach(([area, qty]) => {{
        const chip = document.createElement('span');
        chip.className = 'chip';
        chip.textContent = `${{area}} · ${{qty}}`;
        els.topAreas.appendChild(chip);
      }});
    }}

    function renderFilter() {{
      const options = ['Todas', ...APP_DATA.summary.areas.map(([area]) => area)];
      els.areaFilter.innerHTML = options
        .map(area => `<option value="${{area}}">${{area}}</option>`)
        .join('');
      els.areaFilter.value = state.filter;
    }}

    function answerQuestion(letter) {{
      const q = currentQuestion();
      if (!q) return;
      const key = String(q.id);
      if (state.answers[key]) return;

      state.answers[key] = letter;
      if (letter === q.gabarito) state.hits += 1;
      renderQuiz();
      updateStats();
    }}

    function renderQuiz() {{
      const q = currentQuestion();
      if (!q) {{
        els.quizEnunciado.textContent = 'Sem questões para o filtro selecionado.';
        els.quizAlternativas.innerHTML = '';
        els.quizFeedback.classList.remove('active');
        return;
      }}
      els.quizEnunciado.textContent = q.enunciado;

      const alts = ['A', 'B', 'C', 'D'];
      const answered = state.answers[String(q.id)];
      els.quizAlternativas.innerHTML = '';
      alts.forEach(letter => {{
        const btn = document.createElement('button');
        btn.className = 'alt';
        btn.innerHTML = `<b>${{letter}})</b> ${{q[letter]}}`;
        if (answered) {{
          if (letter === q.gabarito) btn.classList.add('correct');
          if (letter === answered && answered !== q.gabarito) btn.classList.add('wrong');
        }}
        btn.addEventListener('click', () => answerQuestion(letter));
        els.quizAlternativas.appendChild(btn);
      }});

      if (answered) {{
        const ok = answered === q.gabarito;
        els.quizFeedback.classList.add('active');
        els.quizFeedback.innerHTML = `
          <div><b>Resposta marcada:</b> ${{answered}} | <b>Gabarito:</b> ${{q.gabarito}}</div>
          <div style="margin-top:6px;color:${{ok ? '#157347' : '#a61b29'}}"><b>${{ok ? 'Acertou' : 'Errou'}}</b></div>
          <div style="margin-top:8px"><b>Comentário:</b> ${{q.comentario || 'Sem comentário.'}}</div>
          <div style="margin-top:8px"><b>Área:</b> ${{q.area}} | <b>Artigo:</b> ${{q.artigo || 'N/A'}}</div>
        `;
      }} else {{
        els.quizFeedback.classList.remove('active');
      }}
    }}

    function renderFlashcard() {{
      const q = currentQuestion();
      if (!q) {{
        els.flashFront.textContent = 'Sem dados.';
        els.flashBack.textContent = 'Sem dados.';
        return;
      }}
      els.flashFront.innerHTML = `
        <p><b>Enunciado</b></p>
        <p>${{q.enunciado}}</p>
        <p><small>Toque no card para virar.</small></p>
      `;
      els.flashBack.innerHTML = `
        <p><b>Gabarito:</b> ${{q.gabarito}}</p>
        <p><b>Comentário:</b> ${{q.comentario || 'Sem comentário.'}}</p>
        <p><b>Área:</b> ${{q.area}} | <b>Artigo:</b> ${{q.artigo || 'N/A'}}</p>
      `;
    }}

    async function renderMindmap() {{
      mermaid.initialize({{ startOnLoad: false, theme: 'neutral' }});
      const source = APP_DATA.mindmap_mermaid || 'mindmap\\n  root((OAB))';
      try {{
        const id = 'mindmapSvg';
        const {{ svg }} = await mermaid.render(id, source);
        els.mindmap.innerHTML = svg;
      }} catch (err) {{
        els.mindmap.innerHTML = '<pre>' + source + '</pre>';
      }}
    }}

    function showMode(mode) {{
      state.mode = mode;
      ['quizMode', 'flashMode', 'mindMode'].forEach(id => {{
        els[id].classList.toggle('active', id === mode + 'Mode');
      }});
      if (mode === 'quiz') renderQuiz();
      if (mode === 'flash') renderFlashcard();
      if (mode === 'mind') renderMindmap();
    }}

    function move(delta) {{
      const items = filteredQuestions();
      if (!items.length) return;
      state.index = Math.max(0, Math.min(items.length - 1, state.index + delta));
      els.flashCard.classList.remove('flipped');
      if (state.mode === 'quiz') renderQuiz();
      if (state.mode === 'flash') renderFlashcard();
      updateStats();
    }}

    els.modeQuizBtn.addEventListener('click', () => showMode('quiz'));
    els.modeFlashBtn.addEventListener('click', () => showMode('flash'));
    els.modeMindBtn.addEventListener('click', () => showMode('mind'));
    els.prevBtn.addEventListener('click', () => move(-1));
    els.nextBtn.addEventListener('click', () => move(1));
    els.areaFilter.addEventListener('change', e => {{
      state.filter = e.target.value;
      state.index = 0;
      renderQuiz();
      renderFlashcard();
      updateStats();
    }});
    els.flashCard.addEventListener('click', () => {{
      els.flashCard.classList.toggle('flipped');
    }});

    renderTopAreas();
    renderFilter();
    renderQuiz();
    renderFlashcard();
    updateStats();
  </script>
</body>
</html>
"""
