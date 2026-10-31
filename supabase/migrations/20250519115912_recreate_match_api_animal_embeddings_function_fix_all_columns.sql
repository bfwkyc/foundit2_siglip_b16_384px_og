DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, double precision, integer);

CREATE OR REPLACE FUNCTION public.match_api_animal_embeddings(
    query_embedding vector(1024),
    p_match_threshold float,
    p_match_count int
)
RETURNS TABLE (
    desertion_no character varying,
    happen_dt character varying,
    happen_place character varying,
    kind_cd character varying,
    color_cd character varying,
    age character varying,
    weight character varying,
    notice_no character varying,
    notice_sdt character varying,
    notice_edt character varying,
    popfile1 character varying,
    popfile2 character varying,
    process_state character varying,
    sex_cd character varying,
    neuter_yn character varying,
    special_mark character varying,
    care_nm character varying,
    care_tel character varying,
    care_addr character varying,
    org_nm character varying,
    charge_nm character varying,
    officetel character varying,
    api_data_retrieved_at timestamp with time zone, -- Use actual column name
    db_created_at timestamp with time zone, -- Use actual column name
    db_updated_at timestamp with time zone, -- Use actual column name
    image_embedding vector,
    similarity double precision
)
LANGUAGE plpgsql
AS $function$
BEGIN
  RETURN QUERY
  SELECT
    a.desertionno, -- Use actual column name
    a.happendt, -- Use actual column name
    a.happenplace, -- Use actual column name
    a.kindcd, -- Use actual column name
    a.colorcd, -- Use actual column name
    a.age,
    a.weight,
    a.noticeno, -- Use actual column name
    a.noticesdt, -- Use actual column name
    a.noticeedt, -- Use actual column name
    a.popfile1,
    a.popfile2,
    a.processstate, -- Use actual column name
    a.sexcd, -- Use actual column name
    a.neuteryn, -- Use actual column name
    a.specialmark, -- Use actual column name
    a.carenm, -- Use actual column name
    a.caretel,
    a.careaddr, -- Use actual column name
    a.orgnm, -- Use actual column name
    a.chargenm, -- Use actual column name (assuming this exists based on previous function attempt)
    a.officetel,
    a.api_data_retrieved_at,
    a.db_created_at,
    a.db_updated_at,
    a.image_embedding,
    1 - (a.image_embedding <=> query_embedding) AS similarity
  FROM api_animal_data a
  WHERE (a.image_embedding <=> query_embedding) < (1 - p_match_threshold)
  ORDER BY (a.image_embedding <=> query_embedding)
  LIMIT p_match_count;
END;
$function$;
