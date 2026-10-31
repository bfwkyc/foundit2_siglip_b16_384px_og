CREATE TABLE IF NOT EXISTS public.api_animal_data_openai (
    desertion_no TEXT PRIMARY KEY,
    happen_dt TEXT,
    happen_place TEXT,
    kind_cd TEXT,
    kind_nm TEXT,
    color_cd TEXT,
    age TEXT,
    weight TEXT,
    notice_no TEXT,
    notice_sdt TEXT,
    notice_edt TEXT,
    popfile1 TEXT,
    popfile2 TEXT,
    process_state TEXT,
    sex_cd TEXT,
    neuter_yn TEXT,
    special_mark TEXT,
    care_reg_no TEXT,
    care_nm TEXT,
    care_tel TEXT,
    care_addr TEXT,
    care_owner_nm TEXT,
    org_nm TEXT,
    rfid_cd TEXT,
    up_kind_cd TEXT,
    up_kind_nm TEXT,
    etc_bigo TEXT,
    upd_tm TEXT,
    image_embedding VECTOR(768),
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_api_animal_data_openai_org_nm ON public.api_animal_data_openai (org_nm);
CREATE INDEX IF NOT EXISTS idx_api_animal_data_openai_happen_dt ON public.api_animal_data_openai (happen_dt);

-- Function to update updated_at column
CREATE OR REPLACE FUNCTION public.update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to update updated_at column on row update
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM pg_trigger
        WHERE tgname = 'trigger_update_api_animal_data_openai_updated_at'
        AND tgrelid = 'public.api_animal_data_openai'::regclass
    ) THEN
        CREATE TRIGGER trigger_update_api_animal_data_openai_updated_at
        BEFORE UPDATE ON public.api_animal_data_openai
        FOR EACH ROW
        EXECUTE FUNCTION public.update_updated_at_column();
    END IF;
END $$;

COMMENT ON TABLE public.api_animal_data_openai IS 'Animal data from public API, with embeddings from openai/clip-vit-large-patch14 (768 dimensions)';
COMMENT ON COLUMN public.api_animal_data_openai.desertion_no IS 'Unique ID for the animal desertion case (Primary Key)';
COMMENT ON COLUMN public.api_animal_data_openai.image_embedding IS '768-dimensional image embedding from openai/clip-vit-large-patch14';
