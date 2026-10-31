CREATE OR REPLACE FUNCTION match_api_animal_data(
  query_embedding VECTOR(768), 
  match_threshold FLOAT,
  match_count INT,
  p_org_name_prefix TEXT DEFAULT NULL
)
RETURNS TABLE (
  age TEXT,
  careaddr TEXT,
  carenm TEXT,
  caretel TEXT,
  colorcd TEXT,
  desertionno TEXT,
  etcbigo TEXT,
  happendt TEXT,
  happenplace TEXT,
  kindcd TEXT,
  kindfullnm TEXT,
  kindnm TEXT,
  neuteryn TEXT,
  noticeedt TEXT,
  noticeno TEXT,
  noticesdt TEXT,
  orgnm TEXT,
  popfile1 TEXT,
  popfile2 TEXT,
  processstate TEXT,
  rfidcd TEXT,
  sexcd TEXT,
  specialmark TEXT,
  upkindcd TEXT,
  upkindnm TEXT,
  weight TEXT,
  similarity FLOAT
)
LANGUAGE plpgsql
AS $$
BEGIN
  RETURN QUERY
  SELECT
    a.age,
    a.careaddr,
    a.carenm,
    a.caretel,
    a.colorcd,
    a.desertionno,
    a.etcbigo,
    a.happendt,
    a.happenplace,
    a.kindcd,
    a.kindfullnm, 
    a.kindnm,     
    a.neuteryn,
    a.noticeedt,
    a.noticeno,
    a.noticesdt,
    a.orgnm,
    a.popfile1,
    a.popfile2,
    a.processstate,
    a.rfidcd,
    a.sexcd,
    a.specialmark,
    a.upkindcd,
    a.upkindnm,
    a.weight,
    (1 - (a.image_embedding <=> query_embedding)) AS similarity
  FROM
    api_animal_data a
  WHERE
    (1 - (a.image_embedding <=> query_embedding)) >= match_threshold
    AND (p_org_name_prefix IS NULL OR starts_with(a.orgnm, p_org_name_prefix))
  ORDER BY
    a.image_embedding <=> query_embedding
  LIMIT
    match_count;
END;
$$;
