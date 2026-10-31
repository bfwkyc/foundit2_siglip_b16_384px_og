CREATE OR REPLACE FUNCTION public.match_pet_embeddings(query_embedding vector, match_threshold double precision, match_count integer)
 RETURNS TABLE(id bigint, image_path text, breed text, color text, features text, similarity double precision)
 LANGUAGE plpgsql
AS $function$
BEGIN
  RETURN QUERY
  SELECT
    pe.id,
    pe.image_path,
    pe.breed,
    pe.color,
    pe.features,
    1 - (pe.embedding <=> query_embedding) AS similarity
  FROM pet_embeddings pe
  WHERE 1 - (pe.embedding <=> query_embedding) > match_threshold
  ORDER BY pe.embedding <=> query_embedding
  LIMIT match_count;
END;
$function$
