CREATE INDEX ON public.pet_embeddings USING hnsw (embedding vector_cosine_ops);
