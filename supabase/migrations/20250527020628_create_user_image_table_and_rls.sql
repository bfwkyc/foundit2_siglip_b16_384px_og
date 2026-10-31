CREATE TABLE IF NOT EXISTS api_animal_data_siglip_b_16_384px_user (
    user_image_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    image_hash TEXT UNIQUE NOT NULL,
    image_embedding vector(768) NULL,
    original_filename TEXT NULL,
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    stored_image_path TEXT NULL,
    name TEXT NULL,
    upkindnm TEXT NULL,
    kindnm TEXT NULL,
    sexcd TEXT NULL,
    colorcd TEXT NULL,
    neuteryn TEXT NULL,
    specialmark TEXT NULL,
    missing_date TEXT NULL,
    missing_location TEXT NULL,
    missing_details TEXT NULL
);

ALTER TABLE api_animal_data_siglip_b_16_384px_user ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Allow all access to service_role"
ON api_animal_data_siglip_b_16_384px_user
FOR ALL
USING (auth.role() = 'service_role')
WITH CHECK (auth.role() = 'service_role');

CREATE POLICY "Allow public read access"
ON api_animal_data_siglip_b_16_384px_user
FOR SELECT
USING (true);

COMMENT ON TABLE api_animal_data_siglip_b_16_384px_user IS '''사용자가 업로드한 동물 이미지 및 관련 정보 저장 테이블''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.user_image_id IS '''사용자 업로드 이미지의 고유 ID (PK)''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.image_hash IS '''이미지 파일 내용 기반 해시 (SHA256, 중복 방지용)''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.image_embedding IS '''SigLIP B/16 @384px 이미지 임베딩 벡터 (768차원)''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.original_filename IS '''업로드 시 원본 파일명''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.uploaded_at IS '''이미지 업로드 시간''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.stored_image_path IS '''Supabase Storage에 저장된 이미지 경로/URL''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.name IS '''사용자 입력 동물 이름''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.upkindnm IS '''사용자 입력 동물 종류 (개, 고양이 등)''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.kindnm IS '''사용자 입력 동물 품종''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.sexcd IS '''사용자 입력 동물 성별''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.colorcd IS '''사용자 입력 동물 색상''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.neuteryn IS '''사용자 입력 동물 중성화 여부''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.specialmark IS '''사용자 입력 동물 특징''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.missing_date IS '''사용자 입력 실종 날짜''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.missing_location IS '''사용자 입력 실종 장소''';
COMMENT ON COLUMN api_animal_data_siglip_b_16_384px_user.missing_details IS '''사용자 입력 실종 상황/세부 특징''';
