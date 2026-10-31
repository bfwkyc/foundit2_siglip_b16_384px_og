-- 1. 파라미터 3개 버전 함수 삭제 (오류 메시지에 언급된 첫 번째 후보)
DROP FUNCTION IF EXISTS public.match_api_animal_data(vector, double precision, integer);

-- 2. 파라미터 4개 버전 함수도 일단 삭제 (오류 메시지에 언급된 두 번째 후보 및 우리가 재생성하려는 대상)
DROP FUNCTION IF EXISTS public.match_api_animal_data(vector, double precision, integer, text);

-- 3. 목표하는 함수 (파라미터 4개, 뒤 2개는 기본값 가짐) 재생성
CREATE OR REPLACE FUNCTION public.match_api_animal_data(
    query_embedding vector(768),
    match_threshold float,
    match_count int DEFAULT 2147483647, -- 기본값을 매우 큰 값으로 설정
    p_org_name_prefix text DEFAULT NULL
)
RETURNS SETOF public.api_animal_data -- 실제 테이블 타입으로 수정
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT a.*
    FROM public.api_animal_data a
    WHERE (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND (p_org_name_prefix IS NULL OR starts_with(a.orgnm, p_org_name_prefix))
    ORDER BY (1 - (a.image_embedding <=> query_embedding)) DESC
    LIMIT match_count;
END;
$$;
