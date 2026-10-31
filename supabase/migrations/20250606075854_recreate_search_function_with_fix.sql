DROP FUNCTION IF EXISTS public.match_api_animal_data_siglip_b_16_384px(vector, double precision, integer, text, integer, text);

CREATE FUNCTION public.match_api_animal_data_siglip_b_16_384px(
    query_embedding vector(768),
    match_threshold double precision,
    match_count integer,
    p_org_name_prefix text,
    embedding_dim integer,
    p_animal_type text
)
RETURNS TABLE(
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
    image_embedding vector,
    api_data_retrieved_at timestamp with time zone,
    db_created_at timestamp with time zone,
    db_updated_at timestamp with time zone,
    similarity double precision
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    a.desertionno, a.happendt, a.happenplace, a.kindfullnm, a.upkindcd, a.upkindnm, a.kindcd, a.kindnm, a.colorcd, a.age, a.weight, a.noticeno, a.noticesdt, a.noticeedt, a.popfile1, a.popfile2, a.rfidcd, a.processstate, a.sexcd, a.neuteryn, a.specialmark, a.careregno, a.carenm, a.caretel, a.careaddr, a.careownernm, a.orgnm, a.etcbigo, a.updtm, a.image_embedding, a.api_data_retrieved_at, a.db_created_at, a.db_updated_at,
    (1 - (a.image_embedding <=> query_embedding)) AS similarity
  FROM public.api_animal_data_siglip_b_16_384px AS a
  WHERE 
    (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND 
    (
      p_org_name_prefix IS NULL 
      OR p_org_name_prefix = ''
      OR starts_with(a.orgnm, p_org_name_prefix)
    )
    AND
    (
      p_animal_type IS NULL
      OR p_animal_type = ''
      OR a.upkindnm = p_animal_type
    )
  ORDER BY similarity DESC
  LIMIT match_count;
END;
$$;
