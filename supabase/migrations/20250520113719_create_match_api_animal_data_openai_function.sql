CREATE OR REPLACE FUNCTION public.match_api_animal_data_openai(
    query_embedding vector(768),
    match_threshold double precision,
    match_count integer,
    p_org_name_prefix text DEFAULT NULL
)
RETURNS TABLE (
    desertion_no text,
    happen_dt text,
    happen_place text,
    kind_cd text,
    kind_nm text,
    color_cd text,
    age text,
    weight text,
    notice_no text,
    notice_sdt text,
    notice_edt text,
    popfile1 text,
    popfile2 text,
    process_state text,
    sex_cd text,
    neuter_yn text,
    special_mark text,
    care_reg_no text,
    care_nm text,
    care_tel text,
    care_addr text,
    care_owner_nm text,
    org_nm text,
    rfid_cd text,
    up_kind_cd text,
    up_kind_nm text,
    etc_bigo text,
    upd_tm text,
    created_at timestamptz,
    updated_at timestamptz,
    similarity double precision
)
LANGUAGE sql
STABLE
AS $$
SELECT
    a.desertion_no,
    a.happen_dt,
    a.happen_place,
    a.kind_cd,
    a.kind_nm,
    a.color_cd,
    a.age,
    a.weight,
    a.notice_no,
    a.notice_sdt,
    a.notice_edt,
    a.popfile1,
    a.popfile2,
    a.process_state,
    a.sex_cd,
    a.neuter_yn,
    a.special_mark,
    a.care_reg_no,
    a.care_nm,
    a.care_tel,
    a.care_addr,
    a.care_owner_nm,
    a.org_nm,
    a.rfid_cd,
    a.up_kind_cd,
    a.up_kind_nm,
    a.etc_bigo,
    a.upd_tm,
    a.created_at,
    a.updated_at,
    1 - (a.image_embedding <=> query_embedding) AS similarity
FROM
    public.api_animal_data_openai AS a
WHERE
    (1 - (a.image_embedding <=> query_embedding)) >= match_threshold AND
    (p_org_name_prefix IS NULL OR p_org_name_prefix = '' OR a.org_nm LIKE p_org_name_prefix || '%')
ORDER BY
    similarity DESC
LIMIT
    match_count;
$$;
