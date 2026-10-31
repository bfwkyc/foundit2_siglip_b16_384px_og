-- Supabase 함수 재생성: public.match_api_animal_embeddings
-- 함수 오버로딩 문제를 해결하기 위해 기존 함수를 모두 삭제하고 올바른 정의로 다시 생성합니다.

-- 경고: 이 작업은 기존 public.match_api_animal_embeddings 함수를 모두 삭제합니다.
DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float, int, text);
DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float, int);
DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float);
-- 필요한 경우 다른 매개변수 조합으로 생성된 함수도 추가로 DROP 합니다.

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
