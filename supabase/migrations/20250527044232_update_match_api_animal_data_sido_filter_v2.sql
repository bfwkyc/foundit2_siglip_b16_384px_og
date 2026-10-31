CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip_b_16_384px(
    query_embedding vector(768),         -- 실제 임베딩 차원
    match_threshold float,
    match_count int,
    p_org_name_prefix TEXT DEFAULT NULL, -- 시/도 필터링을 위한 파라미터 (예: '서울특별시')
    embedding_dim INT DEFAULT 768        -- 호출 규약 일치를 위한 파라미터 (함수 본문 내 직접 사용 X)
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
    image_embedding vector, -- 반환되는 테이블에는 vector 타입 그대로
    api_data_retrieved_at timestamp with time zone,
    db_created_at timestamp with time zone,
    db_updated_at timestamp with time zone,
    similarity double precision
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
    (1 - (a.image_embedding <=> query_embedding)) AS similarity -- Cosine similarity
  FROM public.api_animal_data_siglip_b_16_384px AS a
  WHERE 
    (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND 
    (
      p_org_name_prefix IS NULL 
      OR p_org_name_prefix = 'N/A' -- "전체" 선택 시 처리 (sido가 null일 때 백엔드가 'N/A'로 변환 가정)
      OR starts_with(a.orgnm, p_org_name_prefix) -- 시/도 이름으로 필터링
    )
  ORDER BY similarity DESC
  LIMIT match_count;
END;
$$;
