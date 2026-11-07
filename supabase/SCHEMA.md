# 원격 DB 스키마 스냅샷 (public)

- 기준일: 2026-11-08. 원격 Supabase DB(프로젝트는 `README.md` 참고)를 **읽기 전용 조회**(SELECT)로 읽어 만들었다. 쓰기·마이그레이션은 하지 않았다.
- 쓰는 때: 쿼리·마이그레이션·RPC 호출 코드를 쓰기 전에 컬럼 이름, RPC 이름과 인자를 이 파일에서 확인한다(추측하지 않는다). 이 파일은 라이브 DB 기준이라 `migrations/` 파일과 다를 수 있다.
- **스키마를 바꾸면 이 파일을 다시 만든다**(맨 아래 "다시 만드는 법"). 오래된 스냅샷은 틀릴 수 있다.
- 이 파일에 없는 것: 행 개수, 함수 본문, Storage 버킷·정책, `auth`·`storage` 스키마, Edge Function, 예약 작업, 보안·성능 점검 결과. 키·비밀 값은 읽지도 적지도 않았다.

## 요약

| 항목 | 내용 |
|---|---|
| 표 | `api_animal_data_siglip_b_16_384px`(45열, 공공 동물), `upload_user_siglip_b_16_384px`(26열, 사용자 업로드). public 스키마에 이 둘뿐이다. 뷰·구체화 뷰 없음. |
| 외래 키 | 없음 |
| RLS | 두 표 모두 켜져 있고(강제는 아님) 공공 동물 표에는 정책이 없다. 사용자 업로드 표에는 `service_role`용 정책 하나가 있다. |
| 표 권한 | `service_role`만 SELECT·INSERT·UPDATE·DELETE 권한이 있다. `anon`·`authenticated`는 두 표에 권한이 없다(`has_table_privilege`로 확인). |
| 트리거 | public 표에 붙은 트리거 없음. `update_updated_at_column()` 함수는 있지만 이 표들에 쓰이지 않는다. |
| 설치된 확장 | `vector` 0.8.2(public 스키마) 외 `plpgsql`, `pgcrypto`, `uuid-ossp`, `pgjwt`, `pg_graphql`, `pg_stat_statements`, `supabase_vault` |
| PostgREST 최대 행 수 | SQL로 읽을 수 없다. 프로젝트 기록은 1,000행이다(`clip-app/backend/rpc_paging.py` 3줄: 2026-11-07 1,234행 중 1,000행만 받아져 확인). 설계 때 쪽 단위로 받는다. |

## 표 `api_animal_data_siglip_b_16_384px` (공공 동물)

기본 키 `desertionno`. 임베딩 열은 두 세대다. 옛 SigLIP 1 열(768차원)과 SigLIP 2 열(1152차원).

| 열 | 타입 | null | 기본값 |
|---|---|---|---|
| desertionno | `text` | NOT NULL |  |
| happendt | `text` | null |  |
| happenplace | `text` | null |  |
| kindfullnm | `text` | null |  |
| upkindcd | `text` | null |  |
| upkindnm | `text` | null |  |
| kindcd | `text` | null |  |
| kindnm | `text` | null |  |
| colorcd | `text` | null |  |
| age | `text` | null |  |
| weight | `text` | null |  |
| noticeno | `text` | null |  |
| noticesdt | `text` | null |  |
| noticeedt | `text` | null |  |
| popfile1 | `text` | null |  |
| popfile2 | `text` | null |  |
| rfidcd | `text` | null |  |
| processstate | `text` | null |  |
| sexcd | `text` | null |  |
| neuteryn | `text` | null |  |
| specialmark | `text` | null |  |
| careregno | `text` | null |  |
| carenm | `text` | null |  |
| caretel | `text` | null |  |
| careaddr | `text` | null |  |
| careownernm | `text` | null |  |
| orgnm | `text` | null |  |
| etcbigo | `text` | null |  |
| updtm | `text` | null |  |
| image_embedding | `vector(768)` | null |  |
| api_data_retrieved_at | `timestamp with time zone` | null | `now()` |
| db_created_at | `timestamp with time zone` | null | `now()` |
| db_updated_at | `timestamp with time zone` | null | `now()` |
| image_embedding_2 | `vector(768)` | null |  |
| image_embedding_2_status | `text` | NOT NULL | `'pending'::text` |
| image_embedding_2_error | `text` | null |  |
| image_embedding_2_created_at | `timestamp with time zone` | null |  |
| image_embedding_siglip2 | `vector(1152)` | null |  |
| image_embedding_2_siglip2 | `vector(1152)` | null |  |
| image_embedding_siglip2_status | `text` | NOT NULL | `'pending'::text` |
| image_embedding_siglip2_error | `text` | null |  |
| image_embedding_siglip2_created_at | `timestamp with time zone` | null |  |
| image_embedding_2_siglip2_status | `text` | NOT NULL | `'pending'::text` |
| image_embedding_2_siglip2_error | `text` | null |  |
| image_embedding_2_siglip2_created_at | `timestamp with time zone` | null |  |

## 표 `upload_user_siglip_b_16_384px` (사용자 업로드)

기본 키 `user_image_id`, `image_hash`는 유일. 체크: `ai_predicted_animal_type`, `user_confirmed_animal_type`은 `dog`·`cat`·`other` 중 하나(null 허용).

| 열 | 타입 | null | 기본값 |
|---|---|---|---|
| user_image_id | `uuid` | NOT NULL | `gen_random_uuid()` |
| image_hash | `text` | NOT NULL |  |
| image_embedding | `vector(768)` | null |  |
| original_filename | `text` | null |  |
| uploaded_at | `timestamp with time zone` | NOT NULL | `now()` |
| stored_image_path | `text` | null |  |
| name | `text` | null |  |
| upkindnm | `text` | null |  |
| kindnm | `text` | null |  |
| sexcd | `text` | null |  |
| colorcd | `text` | null |  |
| neuteryn | `text` | null |  |
| specialmark | `text` | null |  |
| missing_date | `text` | null |  |
| missing_location | `text` | null |  |
| missing_details | `text` | null |  |
| upkindcd | `text` | null |  |
| image_embedding_siglip2 | `vector(1152)` | null |  |
| ai_predicted_animal_type | `text` | null |  |
| user_confirmed_animal_type | `text` | null |  |
| ai_predicted_breed_code | `text` | null |  |
| ai_breed_score | `double precision` | null |  |
| ai_breed_status | `text` | null |  |
| ai_breed_recommendations | `jsonb` | null |  |
| user_confirmed_breed_code | `text` | null |  |
| prompt_catalog_version | `text` | null |  |

## 제약·인덱스·정책

| 종류 | 표 | 이름 | 정의 |
|---|---|---|---|
| 제약 | `api_animal_data_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_pkey` | `PRIMARY KEY (desertionno)` |
| 제약 | `upload_user_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_user_image_hash_key` | `UNIQUE (image_hash)` |
| 제약 | `upload_user_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_user_pkey` | `PRIMARY KEY (user_image_id)` |
| 제약 | `upload_user_siglip_b_16_384px` | `upload_user_siglip_ai_predicted_animal_type_check` | `CHECK ((ai_predicted_animal_type = ANY (ARRAY['dog'::text, 'cat'::text, 'other'::text])))` |
| 제약 | `upload_user_siglip_b_16_384px` | `upload_user_siglip_user_confirmed_animal_type_check` | `CHECK ((user_confirmed_animal_type = ANY (ARRAY['dog'::text, 'cat'::text, 'other'::text])))` |
| 인덱스 | `api_animal_data_siglip_b_16_384px` | `api_animal_data_siglip2_embedding_2_hnsw` | hnsw `image_embedding_2_siglip2` `vector_cosine_ops` |
| 인덱스 | `api_animal_data_siglip_b_16_384px` | `api_animal_data_siglip2_embedding_hnsw` | hnsw `image_embedding_siglip2` `vector_cosine_ops` |
| 인덱스 | `api_animal_data_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_image_embedding_idx` | hnsw `image_embedding` `vector_cosine_ops` (m=16, ef_construction=64) |
| 인덱스 | `api_animal_data_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_pkey` | btree unique `desertionno` |
| 인덱스 | `upload_user_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_user_image_hash_key` | btree unique `image_hash` |
| 인덱스 | `upload_user_siglip_b_16_384px` | `api_animal_data_siglip_b_16_384px_user_pkey` | btree unique `user_image_id` |
| 정책 | `upload_user_siglip_b_16_384px` | `Allow all access to service_role` | 명령 ALL, 역할 `public`, 허용형(PERMISSIVE), USING·WITH CHECK 모두 `(auth.role() = 'service_role'::text)` |

- 벡터 인덱스는 위 셋뿐이다. `image_embedding_2`(768차원)에는 인덱스가 없다.
- 공공 동물 표에는 RLS 정책이 없다(RLS는 켜져 있다).

## RPC 함수 (public, 확장 소속 제외)

모두 보안 호출자(`SECURITY DEFINER` 아님)이고 `anon`·`authenticated`·`service_role`에 EXECUTE 권한이 있다. 다만 표 권한은 `service_role`만 있으므로 실제 호출은 서비스 키로 한다. 변동성: v=volatile, s=stable.

백엔드 코드가 부르는 이름(2026-11-08 `clip_service.py` 확인): `match_api_animal_data_siglip2`(526줄), `match_api_animal_data_siglip_b_16_384px`(348줄), `match_pets`(306줄). **`match_pets`는 DB에 없다**(아래 목록에 없고, 비슷한 이름은 `match_pet_embeddings`뿐이다). 306줄이 실제로 어떤 경로에서 실행되는지는 확인하지 않았다.

| 함수 | 인자 | 언어 | 변동성 |
|---|---|---|---|
| `match_api_animal_data_siglip2` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, p_animal_type text` | sql | s |
| `match_api_animal_data_siglip_b_16_384px` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, embedding_dim integer, p_animal_type text` | sql | v |
| `match_api_animal_data_siglip_b_16_384px_1` | `query_embedding vector, match_threshold double precision, match_count integer` | sql | s |
| `match_api_animal_data_siglip_b_16_384px_nomal` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, embedding_dim integer, p_animal_type text` | plpgsql | v |
| `match_api_animal_data_siglip_b_16_384px_og` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, embedding_dim integer` | plpgsql | v |
| `match_api_animal_data_siglip_b_16_384px_og_3` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text, p_animal_type text` | plpgsql | v |
| `match_api_animal_data_clip_h_14_og_2` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text` | plpgsql | v |
| `match_api_animal_data_openai` | `query_embedding vector, match_threshold double precision, match_count integer, p_org_name_prefix text` | sql | s |
| `match_pet_embeddings` | `query_embedding vector, match_threshold double precision, match_count integer` | sql | s |
| `update_updated_at_column` | (없음, 트리거 함수) | plpgsql | v |

반환 열(원문 그대로):

`match_api_animal_data_siglip2`

```
TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision, matched_image_slot text, matched_image_url text)
```

`match_api_animal_data_siglip_b_16_384px`

```
TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, image_embedding vector, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision, matched_image_slot text, matched_image_url text)
```

`match_api_animal_data_siglip_b_16_384px_1`, `match_api_animal_data_siglip_b_16_384px_nomal`, `match_api_animal_data_siglip_b_16_384px_og`, `match_api_animal_data_clip_h_14_og_2` (네 함수의 반환 열이 같다. 위 `siglip_b_16_384px`에서 `matched_image_slot`, `matched_image_url` 두 열만 뺀 목록)

```
TABLE(desertionno text, happendt text, happenplace text, kindfullnm text, upkindcd text, upkindnm text, kindcd text, kindnm text, colorcd text, age text, weight text, noticeno text, noticesdt text, noticeedt text, popfile1 text, popfile2 text, rfidcd text, processstate text, sexcd text, neuteryn text, specialmark text, careregno text, carenm text, caretel text, careaddr text, careownernm text, orgnm text, etcbigo text, updtm text, image_embedding vector, api_data_retrieved_at timestamp with time zone, db_created_at timestamp with time zone, db_updated_at timestamp with time zone, similarity double precision)
```

`match_api_animal_data_siglip_b_16_384px_og_3`

```
TABLE(desertionno text, filename text, happendt date, happenplace text, kindcd text, colorcd text, age text, weight text, noticecomment text, noticeno text, noticesdt date, noticeedt date, popfile1 text, popfile2 text, processstate text, sexcd text, neuteryn text, specialmark text, carenm text, caretel text, careaddr text, orgnm text, chargenm text, officetel text, image_embedding vector, upkindnm text, similarity double precision)
```

`match_api_animal_data_openai`

```
TABLE(desertion_no text, happen_dt text, happen_place text, kind_cd text, kind_nm text, color_cd text, age text, weight text, notice_no text, notice_sdt text, notice_edt text, popfile1 text, popfile2 text, process_state text, sex_cd text, neuter_yn text, special_mark text, care_reg_no text, care_nm text, care_tel text, care_addr text, care_owner_nm text, org_nm text, rfid_cd text, up_kind_cd text, up_kind_nm text, etc_bigo text, upd_tm text, created_at timestamp with time zone, updated_at timestamp with time zone, similarity double precision)
```

`match_pet_embeddings`

```
TABLE(id bigint, breed text, color text, features text, age_group text, animal_type text, source text, has_mask boolean, has_bbox boolean, original_path text, image_url text, similarity double precision)
```

## 다시 만드는 법

Supabase MCP의 `execute_sql`(읽기 전용 SELECT만)로 아래 조회를 돌려 위 표와 비교하고, 달라졌으면 이 파일을 고친다. 마이그레이션을 적용한 뒤에는 반드시 한다.

```sql
-- 표와 RLS
select c.relname, c.relkind, c.relrowsecurity, c.relforcerowsecurity,
       (select count(*) from pg_attribute a where a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped) as column_count
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind in ('r','p','v','m') order by c.relname;

-- 열
select c.relname, a.attnum, a.attname, format_type(a.atttypid, a.atttypmod), a.attnotnull, pg_get_expr(d.adbin, d.adrelid)
from pg_class c join pg_namespace ns on ns.oid = c.relnamespace
join pg_attribute a on a.attrelid = c.oid and a.attnum > 0 and not a.attisdropped
left join pg_attrdef d on d.adrelid = c.oid and d.adnum = a.attnum
where ns.nspname = 'public' and c.relkind = 'r' order by c.relname, a.attnum;

-- 제약·인덱스·정책·트리거
select 'constraint', conrelid::regclass::text, conname, pg_get_constraintdef(oid) from pg_constraint where connamespace = 'public'::regnamespace
union all select 'index', tablename, indexname, indexdef from pg_indexes where schemaname = 'public'
union all select 'policy', tablename, policyname, format('cmd=%s roles=%s using=%s check=%s', cmd, roles::text, coalesce(qual,''), coalesce(with_check,'')) from pg_policies where schemaname = 'public'
union all select 'trigger', tgrelid::regclass::text, tgname, pg_get_triggerdef(oid) from pg_trigger
where not tgisinternal and tgrelid in (select oid from pg_class where relnamespace = 'public'::regnamespace);

-- RPC 함수(확장 소속 제외)와 실행 권한
select p.proname, pg_get_function_identity_arguments(p.oid), pg_get_function_result(p.oid), l.lanname, p.prosecdef, p.provolatile
from pg_proc p join pg_language l on l.oid = p.prolang
where p.pronamespace = 'public'::regnamespace and p.prokind = 'f'
  and not exists (select 1 from pg_depend d where d.objid = p.oid and d.deptype = 'e') order by 1, 2;

-- 표 권한(anon, authenticated, service_role)
select c.relname, r.rolname, p.priv from pg_class c
cross join (select rolname from pg_roles where rolname in ('anon','authenticated','service_role')) r
cross join (values ('SELECT'),('INSERT'),('UPDATE'),('DELETE')) as p(priv)
where c.relnamespace = 'public'::regnamespace and c.relkind = 'r' and has_table_privilege(r.rolname, c.oid, p.priv);
```
