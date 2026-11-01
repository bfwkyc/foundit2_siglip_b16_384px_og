ALTER TABLE public.upload_user_siglip_b_16_384px
  ADD COLUMN IF NOT EXISTS ai_predicted_animal_type text,
  ADD COLUMN IF NOT EXISTS user_confirmed_animal_type text,
  ADD COLUMN IF NOT EXISTS ai_predicted_breed_code text,
  ADD COLUMN IF NOT EXISTS ai_breed_score double precision,
  ADD COLUMN IF NOT EXISTS ai_breed_status text,
  ADD COLUMN IF NOT EXISTS ai_breed_recommendations jsonb,
  ADD COLUMN IF NOT EXISTS user_confirmed_breed_code text,
  ADD COLUMN IF NOT EXISTS prompt_catalog_version text;

ALTER TABLE public.upload_user_siglip_b_16_384px
  ADD CONSTRAINT upload_user_siglip_ai_predicted_animal_type_check
    CHECK (ai_predicted_animal_type IN ('dog', 'cat', 'other')),
  ADD CONSTRAINT upload_user_siglip_user_confirmed_animal_type_check
    CHECK (user_confirmed_animal_type IN ('dog', 'cat', 'other'));

COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.ai_predicted_animal_type IS 'SigLIP 2가 판별한 축종(dog/cat/other). 사용자 확정값이 아니다.';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.user_confirmed_animal_type IS '사용자가 확정한 축종(dog/cat/other). upkindcd에서 서버가 변환한다.';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.ai_predicted_breed_code IS 'AI 추천 1순위 정규화 품종 코드(breed_catalog.json). 사용자 확정값이 아니다.';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.ai_breed_score IS 'AI 추천 1순위의 내부 점수(보정된 확률이 아님). 화면에 표시하지 않는다.';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.ai_breed_status IS 'AI 품종 추천 상태(예: predicted, not_applicable).';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.ai_breed_recommendations IS 'AI 품종 추천 상위 목록(내부 점수 포함).';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.user_confirmed_breed_code IS '사용자가 확정한 정규화 품종 코드(breed_catalog.json).';
COMMENT ON COLUMN public.upload_user_siglip_b_16_384px.prompt_catalog_version IS 'AI 값을 만들 때 쓴 prompt_catalog.json 버전.';
