ALTER TABLE public.pet_embeddings
ADD COLUMN animal_type TEXT NOT NULL DEFAULT '기타 동물'
