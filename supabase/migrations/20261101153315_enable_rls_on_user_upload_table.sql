-- 사용자 업로드 테이블의 RLS를 켜고, 누구나 읽을 수 있던 정책을 지운다. (2026-11-02)
--
-- 까닭: RLS가 꺼져 있어 공개용 키(anon)만 있으면 Flask 서버를 거치지 않고 이 테이블의 모든 행을 읽고 고칠 수 있었다.
--       4단계에서 AI 품종 점수 칸을 채우면 점수까지 그대로 읽힌다.
-- 접근 경로: 이 앱은 service_role 키로만 이 테이블에 접근한다(프론트엔드에는 Supabase 키가 없다).
--       service_role은 RLS를 통과하므로 앱 동작은 그대로다.
-- 정책 설계: anon·authenticated용 정책은 만들지 않는다(모두 막힘).
--       "Allow all access to service_role" 정책은 그대로 둔다.
--       "Allow public read access" 정책(USING (true))은 지운다. 지우지 않고 RLS만 켜면 이 정책이 살아나 오히려 누구나 읽게 된다.
--
-- 롤백(필요할 때만):
--   ALTER TABLE public.upload_user_siglip_b_16_384px DISABLE ROW LEVEL SECURITY;
--   CREATE POLICY "Allow public read access" ON public.upload_user_siglip_b_16_384px FOR SELECT USING (true);

ALTER TABLE public.upload_user_siglip_b_16_384px ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow public read access" ON public.upload_user_siglip_b_16_384px;
