-- Supabase 함수 수정: public.match_api_animal_embeddings
-- column a.chargenm does not exist 오류 해결을 위해 chargenm을 carenm으로 수정
-- 또한 필요한 컬럼들이 모두 반환되도록 SELECT 절을 업데이트

CREATE OR REPLACE FUNCTION public.match_api_animal_embeddings (
  query_embedding vector(1024),
  p_match_threshold float,
  p_match_count int DEFAULT NULL, -- 기본값을 NULL로 변경하여 Supabase 기본 제한 사용
  p_sido_org_cd text DEFAULT NULL
)
RETURNS TABLE (
  id bigint,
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
  carenm text, -- chargenm -> carenm으로 수정
  caretel text,
  careaddr text,
  orgnm text,
  -- chargenm text, -- 불필요한 컬럼 제거 또는 carenm으로 대체되었으므로 주석 처리하거나 제거
  officetel text,
  image_embedding vector(1024),
  similarity double precision
)
LANGUAGE plpgsql
AS $$
#variable_conflict use_column
BEGIN
  RETURN QUERY
  SELECT
    a.id,
    a.desertionno,
    a.filename,
    a.happendt,
    a.happenplace,
    a.kindcd,
    a.colorcd,
    a.age,
    a.weight,
    a.noticeno,
    a.noticesdt,
    a.noticeedt,
    a.popfile,
    a.processstate,
    a.sexcd,
    a.neuteryn,
    a.specialmark,
    a.carenm, -- chargenm -> carenm으로 수정
    a.caretel,
    a.careaddr,
    a.orgnm,
    -- a.chargenm, -- 불필요한 컬럼 제거 또는 carenm으로 대체되었으므로 주석 처리하거나 제거
    a.officetel,
    a.image_embedding,
    (a.image_embedding <=> query_embedding) AS similarity
  FROM api_animal_data a
  WHERE (a.image_embedding <=> query_embedding) < p_match_threshold
    AND (p_sido_org_cd IS NULL OR a.sido = p_sido_org_cd)
  ORDER BY similarity
  LIMIT CASE WHEN p_match_count IS NULL THEN NULL ELSE p_match_count END; -- LIMIT 절 수정
END;
$$;
