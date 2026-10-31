ALTER TABLE public.api_animal_data_siglip_b_16_384px
  ADD COLUMN IF NOT EXISTS image_embedding_siglip2_status text NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS image_embedding_siglip2_error text,
  ADD COLUMN IF NOT EXISTS image_embedding_siglip2_created_at timestamptz,
  ADD COLUMN IF NOT EXISTS image_embedding_2_siglip2_status text NOT NULL DEFAULT 'pending',
  ADD COLUMN IF NOT EXISTS image_embedding_2_siglip2_error text,
  ADD COLUMN IF NOT EXISTS image_embedding_2_siglip2_created_at timestamptz;
