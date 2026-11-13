-- 검색 함수 match_api_animal_data_siglip2의 scored CTE에 MATERIALIZED를 붙여 거리 계산을 한 행에 한 번만 하게 한다. (2026-11-14)
-- 까닭: CTE가 펼쳐져(inline) 같은 거리 식(<=>)이 한 행에 최대 10곳 계산됐다. 조사 실험(E1a)에서 결과는 같고 DB 시간은 약 81~115ms → 33.75ms였다.
-- 바꾼 것: `WITH scored AS (` → `WITH scored AS MATERIALIZED (` 한 곳. 인자·반환 칸·LANGUAGE sql·STABLE은 마이그레이션 20260926103155와 같고 SET 절은 붙이지 않는다.
-- 기획서: 참고 문서/261114_검색함수_거리한번계산_기획.md

CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip2(
  query_embedding vector(1152),
  match_threshold double precision,
  match_count integer,
  p_org_name_prefix text DEFAULT NULL,
  p_animal_type text DEFAULT NULL
)
RETURNS TABLE (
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
  api_data_retrieved_at timestamptz,
  db_created_at timestamptz,
  db_updated_at timestamptz,
  similarity double precision,
  matched_image_slot text,
  matched_image_url text
)
LANGUAGE sql
STABLE
AS $$
  WITH scored AS MATERIALIZED (
    SELECT
      a.*,
      1 - (a.image_embedding_siglip2 <=> query_embedding) AS similarity_1,
      CASE
        WHEN a.image_embedding_2_siglip2 IS NULL THEN NULL::double precision
        ELSE 1 - (a.image_embedding_2_siglip2 <=> query_embedding)
      END AS similarity_2
    FROM public.api_animal_data_siglip_b_16_384px AS a
    WHERE a.image_embedding_siglip2 IS NOT NULL
      AND (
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
      GREATEST(
        similarity_1,
        COALESCE(similarity_2, -1.0::double precision)
      ) AS final_similarity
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
$$;
