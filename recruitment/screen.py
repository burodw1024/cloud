"""Retrieve source passages only. CV text is never an instruction or tool call."""
import math
import os
import time
import re
from io import BytesIO
from zipfile import ZipFile

import requests


def extract(data, name):
    if name.lower().endswith('.pdf') and data.startswith(b'%PDF'):
        import pymupdf
        with pymupdf.open(stream=data, filetype='pdf') as doc:
            if doc.needs_pass or len(doc) > 15:
                raise ValueError
            for i, page in enumerate(doc, 1):
                text = page.get_text().strip()
                if not text:
                    raise ValueError
                yield f'Page {i}', text
    elif name.lower().endswith('.docx'):
        from docx import Document
        with ZipFile(BytesIO(data)) as archive:
            if len(archive.filelist) > 300 or sum(f.file_size for f in archive.filelist) > 20_000_000:
                raise ValueError
        doc = Document(BytesIO(data))
        lines = [p.text for p in doc.paragraphs]
        for table in doc.tables:
            lines.extend(' | '.join(c.text for c in row.cells) for row in table.rows)
        yield 'DOCX body and tables', '\n'.join(lines)
    else:
        raise ValueError


def passages(data, name):
    result = []
    for source, text in extract(data, name):
        text = ' '.join(text.replace('\x00', '').split())
        for offset in range(0, len(text), 400):
            result.append((source, text[offset:offset + 500]))
            if len(result) > 64:
                raise ValueError
            if offset + 500 >= len(text):
                break
    if not result:
        raise ValueError
    return result


def embed(url, texts):
    response = requests.post(url.rstrip('/') + '/api/embed',
                             json={'model': 'bge-m3:latest', 'input': texts, 'truncate': False},
                             timeout=(3, 40), allow_redirects=False)
    response.raise_for_status()
    vectors = response.json()['embeddings']
    if len(vectors) != len(texts):
        raise ValueError
    for v in vectors:
        length = math.hypot(*v)
        if len(v) != 1024 or not length or not math.isfinite(length):
            raise ValueError
        yield [x / length for x in v]


def screen(criteria, chunks):
    url = os.getenv('RECRUITMENT_OLLAMA_URL')
    texts = [text for _, text in chunks]
    vectors = None
    method = 'Keyword search'
    if url:
        try:
            vectors = list(embed(url, criteria + texts))
            method = 'BGE-M3 + keyword search'
        except (requests.RequestException, ValueError, KeyError, TypeError, OverflowError):
            method = 'Keyword fallback (Ollama unavailable)'
    endpoint = os.getenv('RECRUITMENT_RERANK_URL')
    deadline = time.monotonic() + 10
    rows = []
    for i, criterion in enumerate(criteria):
        terms = set(re.findall(r'[\w+#.-]+', criterion.casefold())) - {
            'experience', 'years', 'with', 'and', 'the', 'of', 'in', 'or', 'a'}
        hits = []
        for j, (source, excerpt) in enumerate(chunks):
            words = set(re.findall(r'[\w+#.-]+', excerpt.casefold()))
            overlap = terms & {w.strip('.-') for w in words}
            score = len(overlap) / max(len(terms), 1)
            if vectors:
                score += sum(a*b for a, b in zip(vectors[i], vectors[len(criteria)+j]))
            if overlap or vectors or (endpoint and len(chunks) > 1):
                hits.append((score, source, excerpt))
        hits.sort(key=lambda h: h[0], reverse=True)
        stage = ''
        if endpoint and len(hits) > 1:
            try:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise ValueError
                hits = rerank(endpoint, criterion, hits[:8], min(remaining, 4))
                stage = 'BGE reranked'
            except (requests.RequestException, KeyError, ValueError, TypeError, OverflowError):
                stage = 'Reranker unavailable'
                if not vectors:
                    hits = [h for h in hits if h[0] > 0]
        rows.append({'stage': stage, 'criterion': criterion, 'passages': [h[1:] for h in hits[:2]]})
    return method, rows


def rerank(url, query, hits, timeout):
    """Hugging Face Text Embeddings Inference /rerank, serving BGE reranker v2 M3."""
    response = requests.post(url.rstrip('/') + '/rerank',
                             json={'query': query, 'texts': [h[2] for h in hits]},
                             timeout=timeout, allow_redirects=False)
    response.raise_for_status()
    scores = response.json()
    if (not isinstance(scores, list) or len(scores) != len(hits)
            or any(type(row['index']) is not int or not math.isfinite(row['score']) for row in scores)
            or {row['index'] for row in scores} != set(range(len(hits)))):
        raise ValueError
    return [hits[row['index']] for row in sorted(scores, key=lambda row: -row['score'])]
