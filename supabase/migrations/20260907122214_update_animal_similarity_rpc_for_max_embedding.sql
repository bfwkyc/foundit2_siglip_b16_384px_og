DROP FUNCTION IF EXISTS public.match_api_animal_data_siglip_b_16_384px(vector, double precision, integer, text, integer, text);

CREATE FUNCTION public.match_api_animal_data_siglip_b_16_384px(
    query_embedding vector,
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
    api_data_retrieved_at timestamptz,
    db_created_at timestamptz,
    db_updated_at timestamptz,
    similarity double precision,
    matched_image_slot text,
    matched_image_url text
)
LANGUAGE sql
AS $function$
    WITH scored AS (
        SELECT
            a.*,
            (1 - (a.image_embedding <=> query_embedding))::double precision AS similarity_1,
            CASE
                WHEN a.image_embedding_2 IS NULL THEN NULL::double precision
                ELSE (1 - (a.image_embedding_2 <=> query_embedding))::double precision
            END AS similarity_2
        FROM public.api_animal_data_siglip_b_16_384px AS a
        WHERE
            (
                p_org_name_prefix IS NULL
                OR p_org_name_prefix = ''
                OR starts_with(a.orgnm, p_org_name_prefix)
            )
            AND (
                p_animal_type IS NULL
                OR p_animal_type = ''
                OR a.upkindnm = p_animal_type
            )
    ), ranked AS (
        SELECT
            scored.*,
            GREATEST(similarity_1, COALESCE(similarity_2, -1.0::double precision)) AS final_similarity
        FROM scored
    )
    SELECT
        ranked.desertionno,
        ranked.happendt,
        ranked.happenplace,
        ranked.kindfullnm,
        ranked.upkindcd,
        ranked.upkindnm,
        ranked.kindcd,
        ranked.kindnm,
        ranked.colorcd,
        ranked.age,
        ranked.weight,
        ranked.noticeno,
        ranked.noticesdt,
        ranked.noticeedt,
        ranked.popfile1,
        ranked.popfile2,
        ranked.rfidcd,
        ranked.processstate,
        ranked.sexcd,
        ranked.neuteryn,
        ranked.specialmark,
        ranked.careregno,
        ranked.carenm,
        ranked.caretel,
        ranked.careaddr,
        ranked.careownernm,
        ranked.orgnm,
        ranked.etcbigo,
        ranked.updtm,
        ranked.image_embedding,
        ranked.api_data_retrieved_at,
        ranked.db_created_at,
        ranked.db_updated_at,
        ranked.final_similarity AS similarity,
        CASE
            WHEN ranked.similarity_2 IS NOT NULL
                 AND ranked.similarity_2 > ranked.similarity_1
            THEN 'popfile2'
            ELSE 'popfile1'
        END AS matched_image_slot,
        CASE
            WHEN ranked.similarity_2 IS NOT NULL
                 AND ranked.similarity_2 > ranked.similarity_1
            THEN ranked.popfile2
            ELSE ranked.popfile1
        END AS matched_image_url
    FROM ranked
    WHERE ranked.final_similarity > match_threshold
    ORDER BY ranked.final_similarity DESC
    LIMIT match_count;
$function$;
