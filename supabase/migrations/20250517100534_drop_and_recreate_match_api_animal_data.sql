DROP FUNCTION IF EXISTS public.match_api_animal_data(vector, float, int, text);

CREATE OR REPLACE FUNCTION public.match_api_animal_data(
    query_embedding vector(768),
    match_threshold float,
    match_count int DEFAULT 2147483647, -- 기본값을 매우 큰 값으로 설정 (PostgreSQL INT 최대값)
    p_org_name_prefix text DEFAULT NULL
)
RETURNS SETOF public.api_animal_data
LANGUAGE plpgsql
AS $$
BEGIN
    RETURN QUERY
    SELECT a.*
    FROM public.api_animal_data a
    WHERE (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND (p_org_name_prefix IS NULL OR starts_with(a.orgnm, p_org_name_prefix))
    ORDER BY (1 - (a.image_embedding <=> query_embedding)) DESC
    LIMIT match_count; -- match_count가 NULL이면 기본값(매우 큰 값)이 사용됨
END;
$$;
