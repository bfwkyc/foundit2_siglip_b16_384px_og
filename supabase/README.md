# supabase

원격 Supabase DB(프로젝트 `zwoaknfklqggaoikxknu`)의 스키마 변경 이력을 파일로 남기는 폴더다. DB를 바꿀 때는 여기에 SQL 파일을 먼저 쓰고 적용한다(`.cursor/rules/2. 프로젝트 가이드라인.mdc` §5.5).

## 폴더

| 경로 | 내용 |
|---|---|
| `migrations/` | 원격 마이그레이션 기록(`supabase_migrations.schema_migrations`)을 원문 그대로 옮긴 파일. 2026-10-31에 57건을 옮겼고, 그 뒤 적용한 것을 더한다. 이름은 원격의 version·name 그대로 `<version>_<name>.sql`이다 |
| `manual/` | 마이그레이션이 아닌 참고용 SQL. 원격 기록 없이 만들어진 객체의 실제 정의를 둔다 |

- 2026-10-31에 Supabase 관리 API(`GET /v1/projects/{ref}/database/migrations`와 항목별 조회, 읽기 전용)로 받아 옮겼다. 각 파일은 원격 원문과 바이트 단위로 같다(파일 끝 줄바꿈만 덧붙임).
- `config.toml`이 없다. Supabase CLI는 아직 연결하지 않았다(`supabase init`·`supabase link` 안 함). 연결하면 먼저 `supabase migration list`로 로컬과 원격 기록이 같은지 확인한다.

## 규칙

- 이미 적용된 파일은 고치지 않는다. 바꿀 것이 생기면 새 파일을 만든다.
- 파일 이름은 `<YYYYMMDDHHMMSS>_<name>.sql`이다(Supabase CLI 규칙). name은 영문 소문자·숫자·밑줄로 쓴다.
- 새 변경은 이 폴더에 SQL 파일을 먼저 쓰고, Supabase MCP `apply_migration`(Cursor 또는 Claude Code)으로 적용한다. 적용하면 원격 기록에 새 version(적용 시각)이 생기므로, 로컬 파일 이름의 version을 그 값으로 바꾼다. version은 MCP `list_migrations`로 확인한다.
- 대시보드 SQL 편집기에서 바로 실행한 변경은 원격 기록에 남지 않는다. 아래 "기록과 실제 DB가 다른 점"이 이렇게 생겼다. 편집기를 썼다면 그 변경을 아래 목록에 적는다.

## 기록과 실제 DB가 다른 점 (2026-10-31 확인)

`migrations/`를 처음부터 차례로 적용해도 지금 DB와 같아지지 않는다. 빈 DB에서는 중간에 멈춘다.

- pgvector 확장(`vector`)을 만드는 기록이 없다. 확장이 없는 DB에서는 처음 vector 열을 만드는 `20250416082836`에서 멈춘다. 지금 DB에는 확장이 있다(vector 0.8.2, `public` 스키마).
- `api_animal_data_openai`를 지우지 않고 다시 만드는 기록이 있다(`20250520110743`, `20250520112218`, 둘 다 `IF NOT EXISTS` 없음). 이 순서로 적용하면 "이미 있음" 오류로 멈춘다.

다른 점은 아래와 같다.

1. **사용자 테이블 이름 변경이 기록에 없다.**
   - `20250527020628_create_user_image_table_and_rls.sql`은 테이블을 `api_animal_data_siglip_b_16_384px_user`로 만들었다. 이 테이블은 기록 없이 `upload_user_siglip_b_16_384px`로 바뀌었다(2025-05-27~06-03 사이).
   - 제약·인덱스 이름은 옛 이름 그대로다: `api_animal_data_siglip_b_16_384px_user_pkey`, `api_animal_data_siglip_b_16_384px_user_image_hash_key`.
   - 뒤의 기록(`20250603120313`, `20260926103212`)은 새 이름을 쓰므로, 이름 변경 없이는 이 두 기록을 적용할 수 없다.
   - 당시 실행됐을 SQL(실행하지 않음): `ALTER TABLE public.api_animal_data_siglip_b_16_384px_user RENAME TO upload_user_siglip_b_16_384px;`
2. **사용자 테이블의 RLS가 기록 없이 꺼져 있다.** `20250527020628`은 RLS를 켰지만 지금은 꺼져 있고, 끈 기록은 없다. 정책 2개(`Allow all access to service_role`, `Allow public read access`)는 남아 있지만 RLS가 꺼져 있어 적용되지 않는다. RLS를 다시 켤지는 정책을 설계한 뒤 따로 정한다(가이드라인 §5.5). → 해결 (2026-11-02, 사용자 승인): `20261101153315`로 RLS를 켜고 `Allow public read access` 정책을 지웠다. 공공 테이블 `api_animal_data_siglip_b_16_384px`도 RLS가 꺼져 있어 `20261101153416`으로 함께 켰다. 두 테이블 모두 anon·authenticated용 정책은 없다. 이어서 `20261101170601`로 두 테이블에서 anon·authenticated의 권한을 모두 거뒀다(GraphQL 노출 경고 4건 해소).
3. **기록 없이 만들어진 RPC 5개.** 코드에서 쓰지 않는다. 실제 정의는 `manual/unused_rpcs_not_in_history.sql`에 있다.
   - `match_api_animal_data_clip_h_14_og_2`: 지금 없는 테이블 `api_animal_data_clip_h_14`를 읽는다(호출하면 오류). 그 테이블도 기록에 없다.
   - `match_api_animal_data_siglip_b_16_384px_og_3`: 지금 테이블에 없는 열(`filename`, `noticecomment`, `chargenm`, `officetel`)을 읽고, 날짜 열 3개를 `date`로 돌려준다(실제 열은 `text`). 호출하면 오류가 난다. 기록에 같은 본문이 없다.
   - `match_api_animal_data_siglip_b_16_384px_1`, `_og`, `_nomal`: 본문이 기록에 있는 `match_api_animal_data_siglip_b_16_384px`의 예전 버전과 같다(각각 `20250521041019`의 3인자, `20250527044232`의 5인자, `20250606062900`의 6인자 버전).
4. **기록에는 있지만 지금 없는 테이블 4개**: `pet_embeddings`, `api_animal_data`, `api_animal_data_og`, `api_animal_data_openai`. 마지막으로 만든 뒤 지운 기록이 없다(`pet_embeddings`·`api_animal_data_openai`는 지웠다가 다시 만들었고, 그 뒤에 열을 추가한 기록도 있다).
5. **기록에는 있지만 지금 없는 함수 4개**: `match_api_animal_data`(4인자, 마지막 생성 `20250517101802`), `match_api_animal_embeddings`(4인자, `20250519125125`), `match_api_animal_data_siglip_b_16_384px`의 3인자(`20250521041019`)·5인자(`20250527044232`) 버전. 지운 기록이 없다. 지금 DB에는 이 이름의 6인자 버전만 있다.
6. **대상이 없어진 함수 3개가 남아 있다**(만든 기록은 있음).
   - `match_pet_embeddings`: 테이블 `pet_embeddings`가 없다. 레거시 테스트 `clip-app/backend/test_supabase.py`가 아직 이 함수를 부른다.
   - `match_api_animal_data_openai`: 테이블 `api_animal_data_openai`가 없다.
   - `update_updated_at_column`: 이 함수를 쓰던 트리거는 지금 없는 `api_animal_data_openai`에 걸려 있었다(`20250520113224`).
7. **설명(COMMENT)이 기록과 다르다.** `api_animal_data_siglip_b_16_384px`의 테이블 설명과 `image_embedding` 열 설명은 기록에 없다. `upload_user_siglip_b_16_384px.image_embedding` 설명은 기록(`20250527020628`)과 다르다.

위 3·6번의 함수 8개는 정리 후보다. 지울지는 따로 정한다.

## 코드가 쓰는 객체와 기록 (2026-10-31 대조)

| 객체 | 기록 |
|---|---|
| 테이블 `api_animal_data_siglip_b_16_384px` | 생성 `20250521041019`, 변경 `20260907121431`·`20260926103155`·`20260926120049`·`20261101153416`(RLS 켜기, 2026-11-02)·`20261101170601`(anon·authenticated 권한 회수, 2026-11-02) |
| 테이블 `upload_user_siglip_b_16_384px` | 생성 `20250527020628`(옛 이름), 변경 `20250603120313`·`20260926103212`·`20261101111725`(품종 분류 칸 8개, 2026-11-01)·`20261101153315`(RLS 켜기, 공개 읽기 정책 삭제, 2026-11-02)·`20261101170601`(anon·authenticated 권한 회수, 2026-11-02) |
| RPC `match_api_animal_data_siglip2` (현재 검색) | `20260926103155`. 본문이 실제 DB와 바이트 단위로 같다 |
| RPC `match_api_animal_data_siglip_b_16_384px` (SigLIP 1, 롤백용) | `20260907122214`. 본문이 실제 DB와 바이트 단위로 같다 |
| HNSW 인덱스 `api_animal_data_siglip2_embedding_hnsw`, `api_animal_data_siglip2_embedding_2_hnsw` | `20260926103155` |
| HNSW 인덱스 `api_animal_data_siglip_b_16_384px_image_embedding_idx` (SigLIP 1, m=16, ef_construction=64) | `20250521041019` |
