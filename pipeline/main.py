import logging
import os
import time

from dotenv import load_dotenv
from embeddings import Embedder
from generate_ebook import EbookGenerator
from ingest import Ingestor

load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s: %(message)s')

INPUT_DIR = os.getenv('INPUT_PDFS_DIR', 'input_pdfs')
DICT_DIR = os.getenv('DICTIONARIES_DIR', 'dictionaries')
OUTPUT_DIR = os.getenv('OUTPUT_DIR', 'output')
POLL_INTERVAL = int(os.getenv('POLL_INTERVAL_SECONDS', '60'))

os.makedirs(INPUT_DIR, exist_ok=True)
os.makedirs(DICT_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)

ingestor = Ingestor(INPUT_DIR, DICT_DIR)
embedder = Embedder(model_name=os.getenv('EMBED_MODEL', 'sentence-transformers/all-MiniLM-L6-v2'))
ebook_gen = EbookGenerator(output_dir=OUTPUT_DIR)


def run_once():
    logging.info('Starting pipeline run')
    docs = ingestor.discover_and_extract()
    if not docs:
        logging.info('No new documents found')
        return
    embeddings = embedder.index_documents(docs)
    ebook_gen.build_ebook(docs, embeddings)
    logging.info('Pipeline run complete')


if __name__ == '__main__':
    logging.info('Entering continuous loop. Put PDFs into %s to be processed.', INPUT_DIR)
    try:
        while True:
            try:
                run_once()
            except Exception as e:
                logging.exception('Error during pipeline run: %s', e)
            time.sleep(POLL_INTERVAL)
    except KeyboardInterrupt:
        logging.info('Shutdown requested, exiting.')
