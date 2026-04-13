import logging

from sentence_transformers import SentenceTransformer


class Embedder:
    def __init__(self, model_name='all-MiniLM-L6-v2'):
        logging.info('Loading embedding model %s', model_name)
        self.model = SentenceTransformer(model_name)

    def index_documents(self, docs):
        # naive: split by paragraphs
        texts = []
        meta = []
        for d in docs:
            for i, para in enumerate(d['text'].split('\n\n')):
                para = para.strip()
                if not para:
                    continue
                texts.append(para)
                meta.append({'source': d['filename'], 'idx': i})
        logging.info('Encoding %d text chunks', len(texts))
        embeddings = self.model.encode(texts, show_progress_bar=True)
        return {'embeddings': embeddings, 'meta': meta, 'texts': texts}
