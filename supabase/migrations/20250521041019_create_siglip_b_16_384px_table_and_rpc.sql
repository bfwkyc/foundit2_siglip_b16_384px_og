-- Create table for SigLIP embeddings
CREATE TABLE public.api_animal_data_siglip_b_16_384px (
  desertionno text not null,
  happendt text null,
  happenplace text null,
  kindfullnm text null,
  upkindcd text null,
  upkindnm text null,
  kindcd text null,
  kindnm text null,
  colorcd text null,
  age text null,
  weight text null,
  noticeno text null,
  noticesdt text null,
  noticeedt text null,
  popfile1 text null,
  popfile2 text null,
  rfidcd text null,
  processstate text null,
  sexcd text null,
  neuteryn text null,
  specialmark text null,
  careregno text null,
  carenm text null,
  caretel text null,
  careaddr text null,
  careownernm text null,
  orgnm text null,
  etcbigo text null,
  updtm text null,
  image_embedding public.vector(768) null, -- SigLIP embedding dimension 768
  api_data_retrieved_at timestamp with time zone null default now(),
  db_created_at timestamp with time zone null default now(),
  db_updated_at timestamp with time zone null default now(),
  constraint api_animal_data_siglip_b_16_384px_pkey primary key (desertionno)
) TABLESPACE pg_default;

-- Create index for HNSW vector search
CREATE INDEX IF NOT EXISTS api_animal_data_siglip_b_16_384px_image_embedding_idx 
ON public.api_animal_data_siglip_b_16_384px 
USING hnsw (image_embedding vector_cosine_ops)
WITH (m = 16, ef_construction = 64) TABLESPACE pg_default;

-- Create RPC function for matching SigLIP embeddings
CREATE OR REPLACE FUNCTION match_api_animal_data_siglip_b_16_384px (
  query_embedding vector(768),
  match_threshold float,
  match_count int
)
RETURNS TABLE (
  desertionno text,
  happendt text,
  happenplace text,
  kindfullnm text,
  upkindcd text,
  upkindnm text,
  kindcd text,
  kindnm text,
  colorcd text,
  age text,
  weight text,
  noticeno text,
  noticesdt text,
  noticeedt text,
  popfile1 text,
  popfile2 text,
  rfidcd text,
  processstate text,
  sexcd text,
  neuteryn text,
  specialmark text,
  careregno text,
  carenm text,
  caretel text,
  careaddr text,
  careownernm text,
  orgnm text,
  etcbigo text,
  updtm text,
  image_embedding vector(768),
  api_data_retrieved_at timestamp with time zone,
  db_created_at timestamp with time zone,
  db_updated_at timestamp with time zone,
  similarity float
)
LANGUAGE sql STABLE
AS $$
  SELECT
    a.desertionno,
    a.happendt,
    a.happenplace,
    a.kindfullnm,
    a.upkindcd,
    a.upkindnm,
    a.kindcd,
    a.kindnm,
    a.colorcd,
    a.age,
    a.weight,
    a.noticeno,
    a.noticesdt,
    a.noticeedt,
    a.popfile1,
    a.popfile2,
    a.rfidcd,
    a.processstate,
    a.sexcd,
    a.neuteryn,
    a.specialmark,
    a.careregno,
    a.carenm,
    a.caretel,
    a.careaddr,
    a.careownernm,
    a.orgnm,
    a.etcbigo,
    a.updtm,
    a.image_embedding,
    a.api_data_retrieved_at,
    a.db_created_at,
    a.db_updated_at,
    1 - (a.image_embedding <=> query_embedding) as similarity -- Cosine similarity
  FROM public.api_animal_data_siglip_b_16_384px a
  WHERE 1 - (a.image_embedding <=> query_embedding) > match_threshold
  ORDER BY similarity DESC
  LIMIT match_count;
$$;
