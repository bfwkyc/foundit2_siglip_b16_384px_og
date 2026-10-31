-- Create the match_api_animal_data_openai function
CREATE OR REPLACE FUNCTION public.match_api_animal_data_openai (
  query_embedding vector(768),
  match_threshold double precision,
  match_count integer,
  p_org_name_prefix text DEFAULT '' -- Optional parameter for filtering by org_name
)
RETURNS TABLE (
  id bigint,
  desertionNo text,
  filename text,
  processState text,
  popfile text,
  popfile1 text,
  happenDt text,
  happenPlace text,
  kindCd text,
  colorCd text,
  age text,
  weight text,
  noticeNo text,
  noticeSdt text,
  noticeEdt text,
  specialMark text,
  careNm text,
  careTel text,
  careAddr text,
  orgNm text,
  chargeNm text,
  officetel text,
  insert_dt timestamp with time zone,
  similarity double precision
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN query
  SELECT
    a.id,
    a.desertionNo,
    a.filename,
    a.processState,
    a.popfile,
    a.popfile1,
    a.happenDt,
    a.happenPlace,
    a.kindCd,
    a.colorCd,
    a.age,
    a.weight,
    a.noticeNo,
    a.noticeSdt,
    a.noticeEdt,
    a.specialMark,
    a.careNm,
    a.careTel,
    a.careAddr,
    a.orgNm,
    a.chargeNm,
    a.officetel,
    a.insert_dt,
    1 - (a.image_embedding <=> query_embedding) AS similarity
  FROM
    public.api_animal_data_openai a
  WHERE
    a.image_embedding <=> query_embedding < 1 - match_threshold
    AND (p_org_name_prefix = '' OR a.orgNm LIKE p_org_name_prefix || '%' ) -- Apply org_name filtering if prefix is provided
  ORDER BY
    a.image_embedding <=> query_embedding
  LIMIT match_count;
END;
$$;
