"""Local sentence embeddings with transparent linear heads and temperature scaling."""
import hashlib
import json
from pathlib import Path
import numpy as np
from scipy.special import softmax
from app.domain.definitions import ROOT


class Encoder:
    def __init__(self, folder=ROOT / 'models/encoder'):
        from sentence_transformers import SentenceTransformer
        self.model = SentenceTransformer(str(folder), device='cpu', local_files_only=True, trust_remote_code=False)
        self.model.max_seq_length = 256

    def encode(self, texts):
        vectors = []
        for text in texts:
            ids = self.model.tokenizer.encode(text, add_special_tokens=False)
            if not ids:
                raise ValueError('Cannot embed an empty report')
            chunks = [self.model.tokenizer.decode(ids[i:i+224], skip_special_tokens=True)
                      for i in range(0, len(ids), 224)]
            embedded = self.model.encode(chunks, normalize_embeddings=True, show_progress_bar=False)
            vector = embedded.mean(axis=0)
            vectors.append(vector / max(np.linalg.norm(vector), 1e-12))
        return np.asarray(vectors)


def head_probabilities(head, embeddings, calibrated=True):
    logits = embeddings @ np.asarray(head['coefficients']).T + np.asarray(head['intercepts'])
    return softmax(logits / (head['temperature'] if calibrated else 1), axis=-1)


class Classifier:
    def __init__(self, artifact, encoder=None):
        self.artifact = artifact
        self.encoder = encoder or Encoder()

    def score(self, report):
        x = self.encoder.encode([report])
        result = {}
        for name, head in self.artifact['heads'].items():
            result[name] = dict(zip(head['classes'], head_probabilities(head, x)[0].tolist()))
        return result
