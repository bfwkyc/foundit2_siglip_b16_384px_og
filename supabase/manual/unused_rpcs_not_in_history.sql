-- 참고용 파일이다. 마이그레이션이 아니며 Supabase CLI가 읽지 않는다(migrations/ 밖).
-- 원격 마이그레이션 기록 없이 만들어진 함수 5개의 실제 정의다.
-- 2026-10-31 프로젝트 zwoaknfklqggaoikxknu에서 pg_get_functiondef로 읽기 전용 조회한 그대로 옮겼다.
-- 코드에서 쓰지 않는다. 지울지는 따로 정한다(supabase/README.md 참고).

-- match_api_animal_data_clip_h_14_og_2(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text)
-- 지금 없는 테이블 api_animal_data_clip_h_14를 읽는다(호출하면 오류). 그 테이블도 기록에 없다
-- 실행 권한(proacl): =X/postgres,postgres=X/postgres,anon=X/postgres,authenticated=X/postgres,service_role=X/postgres
CREATE OR REPLACE FUNCTION public.match_api_animal_data_clip_h_14_og_2(query_embedding vector, match_threshold double precision, match_count integer DEFAULT 2147483647, p_org_name_prefix text DEFAULT NULL::text)
 RETURNS TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, image_embedding vector, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision)
 LANGUAGE plpgsql
AS $function$BEGIN
    RETURN QUERY
    SELECT
        a.*,
        (1 - (a.image_embedding <=> query_embedding)) AS similarity
    FROM
        public.api_animal_data_clip_h_14 a
    WHERE
        (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND
        (p_org_name_prefix IS NULL OR starts_with(a.orgnm, p_org_name_prefix))
    ORDER BY
        similarity DESC
    LIMIT
        match_count;
END;$function$;

-- match_api_animal_data_siglip_b_16_384px_1(query_embedding vector, match_threshold double precision, match_count integer)
-- 본문이 기록 20250521041019의 3인자 match_api_animal_data_siglip_b_16_384px와 같다(SigLIP 1 테이블을 읽음)
-- 실행 권한(proacl): =X/postgres,postgres=X/postgres,anon=X/postgres,authenticated=X/postgres,service_role=X/postgres
CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip_b_16_384px_1(query_embedding vector, match_threshold double precision, match_count integer)
 RETURNS TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, image_embedding vector, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision)
 LANGUAGE sql
 STABLE
AS $function$SELECT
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
    a.image_embedding,
    a.api_data_retrieved_at,
    a.db_created_at,
    a.db_updated_at,
    1 - (a.image_embedding <=> query_embedding) as similarity -- Cosine similarity
  FROM public.api_animal_data_siglip_b_16_384px a
  WHERE 1 - (a.image_embedding <=> query_embedding) > match_threshold
  ORDER BY similarity DESC
  LIMIT match_count;$function$;

-- match_api_animal_data_siglip_b_16_384px_nomal(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, embedding_dim integer, p_animal_type text)
-- 본문이 기록 20250606062900의 6인자 match_api_animal_data_siglip_b_16_384px와 같다(SigLIP 1 테이블을 읽음)
-- 실행 권한(proacl): =X/postgres,postgres=X/postgres,anon=X/postgres,authenticated=X/postgres,service_role=X/postgres
CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip_b_16_384px_nomal(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, embedding_dim integer, p_animal_type text)
 RETURNS TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, image_embedding vector, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision)
 LANGUAGE plpgsql
AS $function$BEGIN
  RETURN QUERY
  SELECT
    a.desertionno, a.happendt, a.happenplace, a.kindfullnm, a.upkindcd, a.upkindnm, a.kindcd, a.kindnm, a.colorcd, a.age, a.weight, a.noticeno, a.noticesdt, a.noticeedt, a.popfile1, a.popfile2, a.rfidcd, a.processstate, a.sexcd, a.neuteryn, a.specialmark, a.careregno, a.carenm, a.caretel, a.careaddr, a.careownernm, a.orgnm, a.etcbigo, a.updtm, a.image_embedding, a.api_data_retrieved_at, a.db_created_at, a.db_updated_at,
    (1 - (a.image_embedding <=> query_embedding)) AS similarity
  FROM public.api_animal_data_siglip_b_16_384px AS a
  WHERE 
    (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND 
    (
      p_org_name_prefix IS NULL 
      OR p_org_name_prefix = 'N/A'
      OR starts_with(a.orgnm, p_org_name_prefix)
    )
    AND
    (
      p_animal_type IS NULL
      OR p_animal_type = '전체'
      OR a.kindcd = ('[' || p_animal_type || ']')
    )
  ORDER BY similarity DESC
  LIMIT match_count;
END;$function$;

-- match_api_animal_data_siglip_b_16_384px_og(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, embedding_dim integer)
-- 본문이 기록 20250527044232의 5인자 match_api_animal_data_siglip_b_16_384px와 같다(SigLIP 1 테이블을 읽음)
-- 실행 권한(proacl): =X/postgres,postgres=X/postgres,anon=X/postgres,authenticated=X/postgres,service_role=X/postgres
CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip_b_16_384px_og(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text DEFAULT NULL::text, embedding_dim integer DEFAULT 768)
 RETURNS TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, image_embedding vector, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision)
 LANGUAGE plpgsql
AS $function$BEGIN
  RETURN QUERY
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
    a.image_embedding,
    a.api_data_retrieved_at,
    a.db_created_at,
    a.db_updated_at,
    (1 - (a.image_embedding <=> query_embedding)) AS similarity -- Cosine similarity
  FROM public.api_animal_data_siglip_b_16_384px AS a
  WHERE 
    (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND 
    (
      p_org_name_prefix IS NULL 
      OR p_org_name_prefix = 'N/A' -- "전체" 선택 시 처리 (sido가 null일 때 백엔드가 'N/A'로 변환 가정)
      OR starts_with(a.orgnm, p_org_name_prefix) -- 시/도 이름으로 필터링
    )
  ORDER BY similarity DESC
  LIMIT match_count;
END;$function$;

-- match_api_animal_data_siglip_b_16_384px_og_3(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, p_animal_type text)
-- 지금 테이블에 없는 열(filename, noticecomment, chargenm, officetel)을 읽고 날짜 열 3개를 date로 돌려준다(실제 열은 text). 호출하면 오류. 기록에 같은 본문이 없다
-- 실행 권한(proacl): =X/postgres,postgres=X/postgres,anon=X/postgres,authenticated=X/postgres,service_role=X/postgres
CREATE OR REPLACE FUNCTION public.match_api_animal_data_siglip_b_16_384px_og_3(query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, p_animal_type text)
 RETURNS TABLE(desertionno text, filename text, happendt date, happenplace text, kindcd text, colorcd text, age text, weight text, noticecomment text, noticeno text, noticesdt date, noticeedt date, popfile1 text, popfile2 text, processstate text, sexcd text, neuteryn text, specialmark text, carenm text, caretel text, careaddr text, orgnm text, chargenm text, officetel text, image_embedding vector, upkindnm text, similarity double precision)
 LANGUAGE plpgsql
AS $function$BEGIN
    RETURN QUERY
    SELECT
        a.desertionno,
        a.filename,
        a.happendt,
        a.happenplace,
        a.kindcd,
        a.colorcd,
        a.age,
        a.weight,
        a.noticecomment,
        a.noticeno,
        a.noticesdt,
        a.noticeedt,
        a.popfile1,
        a.popfile2,
        a.processstate,
        a.sexcd,
        a.neuteryn,
        a.specialmark,
        a.carenm,
        a.caretel,
        a.careaddr,
        a.orgnm,
        a.chargenm,
        a.officetel,
        a.image_embedding,
        a.upkindnm,
        (1 - (a.image_embedding <=> query_embedding)) AS similarity
    FROM
        public.api_animal_data_siglip_b_16_384px a
    WHERE
        (1 - (a.image_embedding <=> query_embedding)) > match_threshold
    AND
        (p_org_name_prefix IS NULL OR p_org_name_prefix = '' OR starts_with(a.orgnm, p_org_name_prefix))
    AND
        (p_animal_type IS NULL OR p_animal_type = '' OR a.upkindnm = p_animal_type)
    ORDER BY
        similarity DESC
    LIMIT
        match_count;
END;$function$;
