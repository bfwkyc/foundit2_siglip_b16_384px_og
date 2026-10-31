DROP FUNCTION IF EXISTS public.match_api_animal_data(vector, double precision, integer, text);

CREATE OR REPLACE FUNCTION public.match_api_animal_data(
    query_embedding vector(768),
    match_threshold float,
    match_count int DEFAULT 2147483647,
    p_org_name_prefix text DEFAULT NULL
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
    image_embedding vector(768),
    api_data_retrieved_at timestamptz,
    db_created_at timestamptz,
    db_updated_at timestamptz,
    similarity float
)
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT
        a.*,
        (1 - (a.image_embedding <=> query_embedding)) AS similarity
    FROM
        public.api_animal_data a
    WHERE
        (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND
        (p_org_name_prefix IS NULL OR starts_with(a.orgnm, p_org_name_prefix))
    ORDER BY
        similarity DESC
    LIMIT
        match_count;
END;
$$;
