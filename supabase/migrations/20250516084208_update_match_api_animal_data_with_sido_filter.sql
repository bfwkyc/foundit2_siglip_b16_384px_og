CREATE OR REPLACE FUNCTION match_api_animal_data(
  query_embedding VECTOR(768), -- 실제 임베딩 차원에 맞게 조정 필요
  match_threshold FLOAT,
  match_count INT,
  p_org_name_prefix TEXT DEFAULT NULL
)
RETURNS TABLE (
  age TEXT,
  careaddr TEXT,
  carenm TEXT,
  caretel TEXT,
  colorcd TEXT,
  desertionno TEXT,
  etcbigo TEXT,
  happendt TEXT,
  happenplace TEXT,
  kindcd TEXT,
  kindfullnm TEXT,
  kindnm TEXT,
  neuteryn TEXT,
  noticeedt TEXT,
  noticeno TEXT,
  noticesdt TEXT,
  orgnm TEXT,
  popfile1 TEXT,
  popfile2 TEXT,
  processstate TEXT,
  rfidcd TEXT,
  sexcd TEXT,
  specialmark TEXT,
  upkindcd TEXT,
  upkindnm TEXT,
  weight TEXT,
  similarity FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    a.age,
    a.careaddr,
    a.carenm,
    a.caretel,
    a.colorcd,
    a.desertionno,
    a.etcbigo,
    a.happendt,
    a.happenplace,
    a.kindcd,
    a.kindfullnm, -- API 응답의 kindCd (예: "[개] 믹스견")와 유사한 필드
    a.kindnm,     -- API 응답의 kindNm (예: "믹스견")
    a.neuteryn,
    a.noticeedt,
    a.noticeno,
    a.noticesdt,
    a.orgnm,
    a.popfile1,
    a.popfile2,
    a.processstate,
    a.rfidcd,
    a.sexcd,
    a.specialmark,
    a.upkindcd,   -- API 응답의 upkindCd (예: "417000")
    a.upkindnm,   -- API 응답의 upKindNm (예: "개")
    a.weight,
    1 - (a.image_embedding <=> query_embedding) AS similarity
  FROM
    api_animal_data AS a -- 테이블명은 실제 프로젝트에 맞게 확인 필요
  WHERE
    1 - (a.image_embedding <=> query_embedding) >= match_threshold
    AND (p_org_name_prefix IS NULL OR a.orgnm LIKE p_org_name_prefix || '%\') -- 시/도 필터링 조건
  ORDER BY
    a.image_embedding <=> query_embedding
  LIMIT
    match_count;
END;
$$;
