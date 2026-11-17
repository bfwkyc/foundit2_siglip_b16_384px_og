-- 2026-11-18 (KST): Supabase 보안 점검 경고(function_search_path_mutable)를 정리한다.
-- 지금 앱이 쓰지 않거나 롤백용으로만 남은 함수 9개에 search_path를 고정한다(값은 지금 쓰이는 기본값과 같은 public, extensions).
-- 공개 검색에 쓰는 match_api_animal_data_siglip2는 바꾸지 않는다: STABLE SQL 함수에 SET을 붙이면 플래너가 함수를
-- 호출 쿼리에 펼쳐 넣지(inlining) 못해 검색 계획이 달라질 수 있고, 지금 검색이 이미 느리기 때문이다.
-- Supabase MCP apply_migration으로 적용했다(version 20261117172000).
alter function public.match_api_animal_data_openai(vector, double precision, integer, text) set search_path = public, extensions;
alter function public.match_pet_embeddings(vector, double precision, integer) set search_path = public, extensions;
alter function public.update_updated_at_column() set search_path = public, extensions;
alter function public.match_api_animal_data_siglip_b_16_384px_nomal(vector, double precision, integer, text, integer, text) set search_path = public, extensions;
alter function public.match_api_animal_data_siglip_b_16_384px_og(vector, double precision, integer, text, integer) set search_path = public, extensions;
alter function public.match_api_animal_data_clip_h_14_og_2(vector, double precision, integer, text) set search_path = public, extensions;
alter function public.match_api_animal_data_siglip_b_16_384px_1(vector, double precision, integer) set search_path = public, extensions;
alter function public.match_api_animal_data_siglip_b_16_384px_og_3(vector, double precision, integer, text, text) set search_path = public, extensions;
alter function public.match_api_animal_data_siglip_b_16_384px(vector, double precision, integer, text, integer, text) set search_path = public, extensions;
