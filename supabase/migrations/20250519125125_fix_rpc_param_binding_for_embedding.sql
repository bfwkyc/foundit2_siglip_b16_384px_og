-- Supabase 함수 수정: public.match_api_animal_embeddings
-- EXECUTE ... USING ... 절을 사용하여 query_embedding 및 p_match_threshold 파라미터 명시적 바인딩

CREATE OR REPLACE FUNCTION public.match_api_animal_embeddings (
  query_embedding vector(1024),
  p_match_threshold float,
  p_match_count int DEFAULT NULL,
  p_sido_org_cd_name text DEFAULT NULL
)
RETURNS TABLE (
  desertionno text,
  filename text,
  happendt text,
  happenplace text,
  kindcd text,
  colorcd text,
  age text,
  weight text,
  noticeno text,
  noticesdt text,
  noticeedt text,
  popfile text,
  processstate text,
  sexcd text,
  neuteryn text,
  specialmark text,
  carenm text,
  caretel text,
  careaddr text,
  orgnm text,
  image_embedding vector(1024),
  similarity float
)
AS $$
DECLARE
  query_base text;
  query_filter_sido text;
  query_order_limit text;
  final_query text;
BEGIN
  RAISE LOG 'Function match_api_animal_embeddings called. Received p_sido_org_cd_name: %', p_sido_org_cd_name;

  -- $1: query_embedding, $2: p_match_threshold
  query_base := '
    SELECT
      a.desertionno,
      a.popfile1 AS filename, -- filename은 popfile1을 사용
      a.happendt,
      a.happenplace,
      a.kindcd,
      a.colorcd,
      a.age,
      a.weight,
      a.noticeno,
      a.noticesdt,
      a.noticeedt,
      a.popfile1 AS popfile, -- popfile도 popfile1을 사용
      a.processstate,
      a.sexcd,
      a.neuteryn,
      a.specialmark,
      a.carenm,
      a.caretel,
      a.careaddr,
      a.orgnm,
      a.image_embedding,
      1 - (a.image_embedding <=> $1) AS similarity
    FROM
      api_animal_data a
    WHERE
      (1 - (a.image_embedding <=> $1)) > $2';

  query_filter_sido := '';
  IF p_sido_org_cd_name IS NOT NULL AND p_sido_org_cd_name <> '' THEN
    query_filter_sido := ' AND a.orgnm LIKE ' || quote_literal(p_sido_org_cd_name || '%');
  END IF;

  query_order_limit := ' ORDER BY similarity DESC';
  IF p_match_count IS NOT NULL THEN
    query_order_limit := query_order_limit || ' LIMIT ' || p_match_count::text;
  END IF;

  final_query := query_base || query_filter_sido || query_order_limit;

  RAISE LOG 'Executing Supabase function query: %', final_query;

  RETURN QUERY EXECUTE final_query USING query_embedding, p_match_threshold;
END;
$$ LANGUAGE plpgsql;
