-- Supabase 함수 재생성: public.match_api_animal_embeddings
-- column a.officetel does not exist 오류 해결: officetel 컬럼 참조 제거
-- 기존 함수를 모두 삭제하고 올바른 정의로 다시 생성합니다.

DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float, int, text);
DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float, int);
DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float);
DROP FUNCTION IF EXISTS public.match_api_animal_embeddings(vector, float, text);

CREATE OR REPLACE FUNCTION public.match_api_animal_embeddings (
  query_embedding vector(1024),
  p_match_threshold float,
  p_match_count int DEFAULT NULL,
  p_sido_org_cd text DEFAULT NULL
)
RETURNS TABLE (
  desertionno text,
  filename text,        -- popfile1을 사용하여 채움
  happendt text,
  happenplace text,
  kindcd text,
  colorcd text,
  age text,
  weight text,
  noticeno text,
  noticesdt text,
  noticeedt text,
  popfile text,         -- popfile1을 사용하여 채움
  processstate text,
  sexcd text,
  neuteryn text,
  specialmark text,
  carenm text,
  caretel text,
  careaddr text,
  orgnm text,
  -- officetel text,    -- officetel 컬럼 참조 제거
  image_embedding vector(1024),
  similarity double precision
)
LANGUAGE plpgsql
AS $$
#variable_conflict use_column
BEGIN
  RETURN QUERY
  SELECT
    a.desertionno,
    a.popfile1 AS filename,
    a.happendt,
    a.happenplace,
    a.kindcd,
    a.colorcd,
    a.age,
    a.weight,
    a.noticeno,
    a.noticesdt,
    a.noticeedt,
    a.popfile1 AS popfile,
    a.processstate,
    a.sexcd,
    a.neuteryn,
    a.specialmark,
    a.carenm,
    a.caretel,
    a.careaddr,
    a.orgnm,
    -- a.officetel,      -- officetel 컬럼 참조 제거
    a.image_embedding,
    (a.image_embedding <=> query_embedding) AS similarity
  FROM api_animal_data a
  WHERE (a.image_embedding <=> query_embedding) < p_match_threshold
    AND (p_sido_org_cd IS NULL OR a.sido = p_sido_org_cd) -- 이 부분은 다음 오류 발생 가능성이 있습니다.
  ORDER BY similarity
  LIMIT CASE WHEN p_match_count IS NULL THEN NULL ELSE p_match_count END;
END;
$$;
