ALTER TABLE public.api_animal_data_siglip_b_16_384px
  ADD COLUMN IF NOT EXISTS image_embedding_2 vector(768),
  ADD COLUMN IF NOT EXISTS image_embedding_2_status text NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS image_embedding_2_error text,
  ADD COLUMN IF NOT EXISTS image_embedding_2_created_at timestamptz;
