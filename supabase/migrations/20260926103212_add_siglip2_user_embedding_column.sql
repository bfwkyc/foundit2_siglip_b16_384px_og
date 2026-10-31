ALTER TABLE public.upload_user_siglip_b_16_384px
  ADD COLUMN IF NOT EXISTS image_embedding_siglip2 vector(1152);
