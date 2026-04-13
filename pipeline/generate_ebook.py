import json
import os

import matplotlib.pyplot as plt
from jinja2 import Template
from llm import LLMClient

TEMPLATE = """
<html>
<head><meta charset="utf-8"><title>eBook MVP</title></head>
<body>
<h1>eBook MVP</h1>
{% for doc in docs %}
  <h2>{{ doc.filename }}</h2>
  <pre>{{ doc.text[:2000] }}...</pre>
  {% if doc.summary %}
    <h3>Resumo (LLM)</h3>
    <div>{{ doc.summary }}</div>
  {% endif %}
{% endfor %}
<h2>Statistics</h2>
<div><img src="stats.png"/></div>
</body>
</html>
"""

class EbookGenerator:
    def __init__(self, output_dir='output'):
        self.output_dir = output_dir
        self.llm = LLMClient()

    def build_ebook(self, docs, embeddings):
        os.makedirs(self.output_dir, exist_ok=True)
        # simple stat: number of chunks per source
        counts = {}
        for m in embeddings['meta']:
            counts[m['source']] = counts.get(m['source'], 0) + 1
        # plot
        names = list(counts.keys())
        vals = [counts[n] for n in names]
        plt.figure(figsize=(6,4))
        plt.bar(names, vals)
        plt.title('Chunks per document')
        plt.savefig(os.path.join(self.output_dir, 'stats.png'))
        plt.close()
        # optionally enrich each doc with an LLM summary (if API key present)
        enriched = []
        for d in docs:
            summary = self.llm.summarize(d['text']) if d.get('text') else ''
            enriched.append({**d, 'summary': summary})

        html = Template(TEMPLATE).render(docs=enriched)
        with open(os.path.join(self.output_dir, 'ebook_mvp.html'), 'w', encoding='utf-8') as f:
            f.write(html)
        # dump embeddings metadata
        with open(os.path.join(self.output_dir, 'embeddings_meta.json'), 'w', encoding='utf-8') as f:
            json.dump({'meta': embeddings['meta'][:200]}, f, ensure_ascii=False, indent=2)
