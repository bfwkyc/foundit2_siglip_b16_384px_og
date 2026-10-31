CREATE OR REPLACE FUNCTION match_api_animal_data (
  query_embedding vector(768),
  match_threshold float,
  match_count int
)
RETURNS TABLE (
  desertionno text,
  happendt text, 
  happenplace text,
  kindfullnm text,
  upkindcd text,
  upkindnm text,
  kindcd text,
  kindnm text,
  colorcd text,
  age text,
  weight text,
  noticeno text,
  noticesdt text, 
  noticeedt text, 
  popfile1 text,
  popfile2 text,
  rfidcd text,
  processstate text,
  sexcd text,
  neuteryn text,
  specialmark text,
  careregno text,
  carenm text,
  caretel text,
  careaddr text,
  careownernm text,
  orgnm text,
  etcbigo text,
  updtm text, 
  api_data_retrieved_at timestamptz, 
  similarity float
)
LANGUAGE sql STABLE
AS $$
  SELECT
    a.desertionno,
    a.happendt,
    a.happenplace,
    a.kindfullnm,
    a.upkindcd,
    a.upkindnm,
    a.kindcd,
    a.kindnm,
    a.colorcd,
    a.age,
    a.weight,
    a.noticeno,
    a.noticesdt,
    a.noticeedt,
    a.popfile1,
    a.popfile2,
    a.rfidcd,
    a.processstate,
    a.sexcd,
    a.neuteryn,
    a.specialmark,
    a.careregno,
    a.carenm,
    a.caretel,
    a.careaddr,
    a.careownernm,
    a.orgnm,
    a.etcbigo,
    a.updtm,
    a.api_data_retrieved_at,
    1 - (a.image_embedding <=> query_embedding) AS similarity
  FROM
    public.api_animal_data a
  WHERE 1 - (a.image_embedding <=> query_embedding) > match_threshold
  ORDER BY
    similarity DESC
  LIMIT match_count;
$$;
