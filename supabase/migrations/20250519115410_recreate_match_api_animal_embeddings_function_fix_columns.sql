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
    popfile1 character varying, -- Use actual column name
    popfile2 character varying, -- Use actual column name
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
    insert_dt timestamp with time zone,
    image_embedding vector,
    similarity double precision
)
LANGUAGE plpgsql
AS $function$
BEGIN
  RETURN QUERY
  SELECT
    a.desertionno,
    a.happen_dt,
    a.happen_place,
    a.kind_cd,
    a.color_cd,
    a.age,
    a.weight,
    a.notice_no,
    a.notice_sdt,
    a.notice_edt,
    a.popfile1, -- Use actual column name
    a.popfile2, -- Use actual column name
    a.process_state,
    a.sex_cd,
    a.neuter_yn,
    a.special_mark,
    a.care_nm,
    a.care_tel,
    a.care_addr,
    a.org_nm,
    a.charge_nm,
    a.officetel,
    a.insert_dt,
    a.image_embedding,
    1 - (a.image_embedding <=> query_embedding) AS similarity
  FROM api_animal_data a
  WHERE (a.image_embedding <=> query_embedding) < (1 - p_match_threshold)
  ORDER BY (a.image_embedding <=> query_embedding)
  LIMIT p_match_count;
END;
$function$;
