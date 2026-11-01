-- 두 테이블에서 공개용 키(anon)와 로그인 사용자(authenticated)의 권한을 모두 거둔다. (2026-11-02)
--
-- 까닭: RLS를 켠 뒤에도 anon·authenticated에 SELECT·INSERT·UPDATE·DELETE·TRUNCATE·REFERENCES·TRIGGER 권한이 남아 있었다.
--       RLS가 행 읽기·쓰기는 막지만, 권한이 남아 있으면 GraphQL 목록에 테이블 이름이 보이고(보안 점검 WARN 4건:
--       pg_graphql_anon_table_exposed, pg_graphql_authenticated_table_exposed 각 2건),
--       RLS 정책을 실수로 추가하면 바로 뚫린다. 권한을 거두면 RLS와 함께 두 겹으로 막힌다.
-- 접근 경로: 이 앱은 service_role 키로만 두 테이블에 접근한다(프론트엔드에는 Supabase 키가 없다). service_role 권한은 그대로다.
-- 영향 확인(적용 전): 두 테이블을 쓰는 뷰·SECURITY DEFINER 함수·트리거는 없다.
--       검색 RPC match_api_animal_data_siglip2는 SECURITY INVOKER라 호출한 키의 권한으로 돈다(service_role은 그대로 동작).
-- 범위: 이 두 테이블만. 앞으로 만들 테이블의 기본 권한(default privileges)은 바꾸지 않는다.
--       함수 search_path 경고 10건과 vector 확장 위치 경고는 이 마이그레이션과 무관하다.
--
-- 롤백(필요할 때만):
--   GRANT ALL ON TABLE public.upload_user_siglip_b_16_384px, public.api_animal_data_siglip_b_16_384px TO anon, authenticated;

REVOKE ALL ON TABLE public.upload_user_siglip_b_16_384px, public.api_animal_data_siglip_b_16_384px FROM anon, authenticated;
