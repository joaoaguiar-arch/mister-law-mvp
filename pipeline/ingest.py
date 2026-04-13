import logging
import os

import fitz  # PyMuPDF


class Ingestor:
    def __init__(self, input_dir, dict_dir):
        self.input_dir = input_dir
        self.dict_dir = dict_dir
        self.processed = set()

    def discover_and_extract(self):
        docs = []
        for fname in os.listdir(self.input_dir):
            if not fname.lower().endswith('.pdf'):
                continue
            path = os.path.join(self.input_dir, fname)
            if path in self.processed:
                continue
            try:
                logging.info('Extracting %s', path)
                text = self._extract_text(path)
                docs.append({'path': path, 'text': text, 'filename': fname})
                self.processed.add(path)
            except Exception:
                logging.exception('Failed to extract %s', path)
        return docs

    def _extract_text(self, path):
        doc = fitz.open(path)
        parts = []
        for page in doc:
            parts.append(page.get_text())
        return '\n'.join(parts)
