from sentence_transformers import SentenceTransformer
import faiss
import numpy as np
from typing import List

class RAGPipeline:
    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model = SentenceTransformer(model_name)
        self.dimension = self.model.get_sentence_embedding_dimension()
        self.index = faiss.IndexFlatL2(self.dimension)
        self.chunks = []

    def add_documents(self, chunks: List[str]):
        """Adds document chunks to the FAISS index."""
        embeddings = self.model.encode(chunks)
        self.index.add(np.array(embeddings).astype('float32'))
        self.chunks.extend(chunks)

    def query(self, query: str, top_k: int = 3) -> List[str]:
        """Queries the FAISS index for relevant chunks."""
        query_embedding = self.model.encode([query])
        distances, indices = self.index.search(np.array(query_embedding).astype('float32'), top_k)
        
        results = []
        for idx in indices[0]:
            if idx != -1 and idx < len(self.chunks):
                results.append(self.chunks[idx])
        return results

    def clear(self):
        """Clears the FAISS index and chunks."""
        self.index = faiss.IndexFlatL2(self.dimension)
        self.chunks = []
