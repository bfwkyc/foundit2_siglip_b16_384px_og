-- Drop the existing function first
DROP FUNCTION IF EXISTS match_pet_embeddings(vector, double precision, integer);

-- Recreate the function with the new return type including image_url
CREATE OR REPLACE FUNCTION match_pet_embeddings (
  query_embedding vector(768), -- Assuming embedding dimension is 768
  match_threshold float,
  match_count int
)
RETURNS TABLE (
  id bigint,
  breed text,
  color text,
  features text,
  age_group text,
  animal_type text,
  source text,
  has_mask boolean,
  has_bbox boolean,
  original_path text,
  image_url text, -- Added image_url
  similarity float
)
LANGUAGE sql STABLE
AS $$
  SELECT
    pe.id,
    pe.breed,
    pe.color,
    pe.features,
    pe.age_group,
    pe.animal_type,
    pe.source,
    pe.has_mask,
    pe.has_bbox,
    pe.original_path,
    pe.image_url, -- Select image_url
    1 - (pe.embedding <=> query_embedding) AS similarity
  FROM public.pet_embeddings pe
  WHERE 1 - (pe.embedding <=> query_embedding) > match_threshold
  ORDER BY similarity DESC
  LIMIT match_count;
$$;
