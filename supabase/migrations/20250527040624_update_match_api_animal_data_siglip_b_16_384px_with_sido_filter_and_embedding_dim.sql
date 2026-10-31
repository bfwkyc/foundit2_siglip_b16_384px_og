CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip_b_16_384px(
    query_embedding vector(768),
    match_threshold float,
    match_count int,
    p_org_name_prefix TEXT DEFAULT NULL, -- 시/도 필터링을 위한 파라미터
    embedding_dim INT DEFAULT 768 -- 백엔드 호출과 맞추기 위한 파라미터 (함수 본문 내에서 직접 사용 X)
)
RETURNS TABLE (
    desertionno TEXT,
    happendt TEXT,
    happenplace TEXT,
    kindfullnm TEXT,
    upkindcd TEXT,
    upkindnm TEXT,
    kindcd TEXT,
    kindnm TEXT,
    colorcd TEXT,
    age TEXT,
    weight TEXT,
    noticeno TEXT,
    noticesdt TEXT,
    noticeedt TEXT,
    popfile1 TEXT,
    popfile2 TEXT,
    rfidcd TEXT,
    processstate TEXT,
    sexcd TEXT,
    neuteryn TEXT,
    specialmark TEXT,
    careregno TEXT,
    carenm TEXT,
    caretel TEXT,
    careaddr TEXT,
    careownernm TEXT,
    orgnm TEXT,
    etcbigo TEXT,
    updtm TEXT,
    image_embedding vector(768),
    api_data_retrieved_at TIMESTAMPTZ,
    db_created_at TIMESTAMPTZ,
    db_updated_at TIMESTAMPTZ,
    similarity FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    a.desertionno,
    a.happendt,
    a.happenplace,
    a.kindfullnm,
    a.upkindcd,
    a.upkindnm,
    a.kindcd,
    a.kindnm,
    a.colorcd,
    a.age,
    a.weight,
    a.noticeno,
    a.noticesdt,
    a.noticeedt,
    a.popfile1,
    a.popfile2,
    a.rfidcd,
    a.processstate,
    a.sexcd,
    a.neuteryn,
    a.specialmark,
    a.careregno,
    a.carenm,
    a.caretel,
    a.careaddr,
    a.careownernm,
    a.orgnm,
    a.etcbigo,
    a.updtm,
    a.image_embedding,
    a.api_data_retrieved_at,
    a.db_created_at,
    a.db_updated_at,
    (1 - (a.image_embedding <=> query_embedding)) AS similarity
  FROM public.api_animal_data_siglip_b_16_384px AS a
  WHERE (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND (
      p_org_name_prefix IS NULL 
      OR p_org_name_prefix = '''N/A''' -- sido: None 일 때의 처리
      OR starts_with(a.orgnm, p_org_name_prefix)
    )
  ORDER BY similarity DESC
  LIMIT match_count;
END;
$$;
