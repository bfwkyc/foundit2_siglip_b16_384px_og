-- 공공 동물 데이터 테이블의 RLS를 켠다. (2026-11-02)
--
-- 까닭: RLS가 꺼져 있어 공개용 키(anon)만 있으면 Flask 서버를 거치지 않고 이 테이블의 1,234행을 읽고 고치고 지울 수 있었다.
--       공공 데이터 자체는 공개 정보지만, 임베딩과 매핑을 다시 만드는 비용이 크다.
-- 접근 경로: 이 앱은 service_role 키로만 이 테이블에 접근한다(프론트엔드에는 Supabase 키가 없다).
--       검색 RPC(match_api_animal_data_siglip2 등)는 SECURITY INVOKER라 호출한 키의 권한으로 실행되고, service_role은 RLS를 통과한다.
-- 정책 설계: 정책이 없던 테이블이다. anon·authenticated용 정책은 만들지 않는다(모두 막힘).
--
-- 롤백(필요할 때만):
--   ALTER TABLE public.api_animal_data_siglip_b_16_384px DISABLE ROW LEVEL SECURITY;

ALTER TABLE public.api_animal_data_siglip_b_16_384px ENABLE ROW LEVEL SECURITY;
