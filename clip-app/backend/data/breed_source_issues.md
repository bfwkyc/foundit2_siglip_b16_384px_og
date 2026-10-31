# 품종 원본 목록의 중복·오탈자 목록

`breed_catalog_check.py --write-issues`로 만든다. 직접 고치지 않는다.

- 원본: `breed_source/`의 품종 API 응답 3개와 누리집 품종 선택 목록 스냅샷
- 원본 코드와 이름은 고치지 않고 그대로 보존한다(가이드라인 §6.2). 이름은 앞뒤 공백까지 보이도록 큰따옴표로 감쌌다.
- 원본 항목 254개: 품종 API 245개, 누리집 목록에만 있는 코드 9개

## 1. 6자리가 아닌 코드

코드를 숫자로 바꾸거나 앞에 0을 채우지 않는다. 채우면 다른 코드와 겹치는 것이 있다.

| 코드 | 이름 | 축종 | 앞에 0을 채우면 |
|---|---|---|---|
| `00216` | "노퍽 테리어" | 개 | `000216`: "브리티쉬롱헤어"(고양이)와 겹침 |
| `211` | "웨스트 시베리언 라이카" | 개 | `000211` |
| `215` | "저먼 헌팅 테리어" | 개 | `000215` |
| `00213` | "레그돌" | 고양이 | `000213` |
| `00214` | "페르시안" | 고양이 | `000214` |

## 2. 같은 축종 안에서 이름이 같은 코드

| 축종 | 이름 | 코드 |
|---|---|---|
| 개 | "도고 아르젠티노" | `000153`, `000042` |
| 개 | "로트와일러" | `000121`, `000094` |

## 3. 띄어쓰기만 다른 이름

| 축종 | 원본 |
|---|---|
| 개 | `000064` "케리 블루 테리어", `000241` "케리블루 테리어" |

## 4. 앞뒤에 공백이 있는 이름

| 코드 | 이름 |
|---|---|
| `000166` | "로디지안 리즈백 " |

## 5. 같은 품종으로 합친 코드

표기 변형·중복 코드처럼 한 품종을 가리키는 원본 코드를 정규화 코드 하나로 묶은 것이다. 원본 항목은 그대로 남긴다.

| 정규화 코드 | 영어명 | 상태 | 원본 |
|---|---|---|---|
| `DOG_GREAT_PYRENEES` | Pyrenean Mountain Dog | confirmed | `000118` "그레이트 피레니즈"(confirmed), `000092` "피레니안 마운틴 독"(confirmed) |
| `DOG_NORFOLK_TERRIER` | Norfolk Terrier | confirmed | `000204` "노르포크 테리어"(confirmed), `00216` "노퍽 테리어"(confirmed) |
| `DOG_PRESA_CANARIO` | Presa Canario | confirmed | `000043` "도고 까니리오"(confirmed), `000161` "프레사까나리오"(confirmed) |
| `DOG_DOGO_ARGENTINO` | Dogo Argentino | confirmed | `000153` "도고 아르젠티노"(confirmed), `000042` "도고 아르젠티노"(confirmed) |
| `DOG_MIXED` | Mixed-breed dog | probable | `000219` "도사 믹스견"(probable), `000223` "로트와일러 믹스견"(probable), `000114` "믹스견"(probable), `000222` "스태퍼드셔 불 테리어 믹스견"(probable), `000221` "아메리칸 스태퍼드셔 테리어 믹스견"(probable), `000220` "아메리칸 핏불 테리어 믹스견"(probable), `000224` "핏불테리어 믹스견"(probable) |
| `DOG_ROTTWEILER` | Rottweiler | confirmed | `000121` "로트와일러"(confirmed), `000094` "로트와일러"(confirmed) |
| `DOG_BELGIAN_MALINOIS` | Belgian Shepherd Dog (Malinois) | confirmed | `000152` "마리노이즈"(confirmed), `000226` "벨지안 셰퍼드 독(마리노이즈)"(confirmed) |
| `DOG_ALASKAN_MALAMUTE` | Alaskan Malamute | confirmed | `000146` "말라뮤트"(confirmed), `000007` "알라스칸 말라뮤트"(confirmed) |
| `DOG_BELGIAN_GROENENDAEL` | Belgian Shepherd Dog (Groenendael) | confirmed/probable | `000157` "벨기에 쉽독"(probable), `000164` "벨지안 셰퍼드 독(그로넨달)"(confirmed) |
| `DOG_BELGIAN_TERVUEREN` | Belgian Shepherd Dog (Tervueren) | confirmed | `000148` "벨기에 테뷰런"(confirmed), `000227` "벨지안 셰퍼드 독(테르뷰렌)"(confirmed) |
| `DOG_BRITTANY` | Brittany | confirmed | `000025` "브리타니 스파니엘"(confirmed), `000168` "프렌치 브리타니"(confirmed) |
| `DOG_CENTRAL_ASIAN_SHEPHERD` | Central Asia Shepherd Dog | confirmed | `000031` "센트럴 아시안 오브차카"(confirmed), `000238` "중앙아시안 셰퍼드"(confirmed) |
| `DOG_PIT_BULL_TERRIER` | American Pit Bull Terrier | confirmed/probable | `000119` "아메리칸 핏불 테리어"(confirmed), `000135` "핏불테리어"(probable) |
| `DOG_AUSTRALIAN_CATTLE_DOG` | Australian Cattle Dog | confirmed | `000010` "오스트랄리안 캐틀 독"(confirmed), `000236` "오스트레일리안 케틀독"(confirmed) |
| `DOG_JAPANESE_CHIN` | Japanese Chin | confirmed | `000250` "제페니스 친"(confirmed), `000129` "제페니즈칭"(confirmed) |
| `DOG_KERRY_BLUE_TERRIER` | Kerry Blue Terrier | confirmed | `000064` "케리 블루 테리어"(confirmed), `000241` "케리블루 테리어"(confirmed) |
| `CAT_PERSIAN` | Persian | confirmed | `00214` "페르시안"(confirmed), `000197` "페르시안-페르시안 친칠라"(confirmed) |

## 6. 같은 검색 그룹으로 묶은 품종

정규화 코드는 따로 두고 검색 그룹만 같게 한 것이다.

| 그룹 코드 | 정규화 코드(원본 코드) |
|---|---|
| `DOG_BRUSSELS_GRIFFON` | `DOG_GRIFFON_BELGE`(000249), `DOG_BRUSSELS_GRIFFON`(000169) |
| `DOG_MIXED` | `DOG_MIXED`(000219, 000223, 000114, 000222, 000221, 000220, 000224), `DOG_COCKAPOO`(000141) |
| `DOG_LABRADOR_RETRIEVER` | `DOG_LABRADOR_RETRIEVER`(000069), `UNMAPPED_DOG_WHITE_RETRIEVER`(000130) |
| `DOG_DACHSHUND` | `DOG_DACHSHUND_RABBIT`(000093), `DOG_DACHSHUND_MINIATURE`(000076), `DOG_DACHSHUND_STANDARD`(000038) |
| `DOG_COLLIE` | `DOG_ROUGH_COLLIE`(000228), `DOG_SMOOTH_COLLIE`(000229), `DOG_COLLIE_UNSPECIFIED`(000036) |
| `DOG_MANCHESTER_TERRIER` | `DOG_MANCHESTER_TERRIER`(000159), `DOG_TOY_MANCHESTER_TERRIER`(000140) |
| `DOG_MINIATURE_SCHNAUZER` | `DOG_MINIATURE_SCHNAUZER`(000079), `DOG_SCHNAUZER_UNSPECIFIED`(000123) |
| `DOG_POODLE` | `DOG_POODLE_MINIATURE`(000078), `DOG_POODLE_MEDIUM`(000074), `DOG_POODLE_STANDARD`(000105), `DOG_POODLE_TOY`(000107), `DOG_POODLE_UNSPECIFIED`(000128) |
| `DOG_GERMAN_SPITZ` | `DOG_GERMAN_SPITZ_MITTEL`(000080), `DOG_GERMAN_SPITZ_KLEIN`(000066) |
| `DOG_CONTINENTAL_TOY_SPANIEL` | `DOG_PAPILLON`(000085), `DOG_PHALENE`(000088) |
| `DOG_JAPANESE_SPITZ` | `DOG_SPITZ_UNSPECIFIED`(000124), `DOG_JAPANESE_SPITZ`(000062) |
| `DOG_ANATOLIAN_SHEPHERD` | `DOG_ANATOLIAN_SHEPHERD`(000202), `DOG_KANGAL_SHEPHERD`(000239) |
| `DOG_WEST_HIGHLAND_WHITE_TERRIER` | `DOG_WEST_HIGHLAND_WHITE_TERRIER`(000110), `UNMAPPED_DOG_WHITE_TERRIER`(000134) |
| `DOG_ENGLISH_POINTER` | `DOG_ENGLISH_POINTER`(000045), `DOG_POINTER_UNSPECIFIED`(000126) |
| `CAT_BRITISH` | `CAT_BRITISH_LONGHAIR`(000216), `CAT_BRITISH_SHORTHAIR`(000181) |
| `CAT_SCOTTISH_FOLD` | `CAT_SCOTTISH_FOLD`(000188), `CAT_HIGHLAND_FOLD`(000199) |

## 7. 누리집 목록에만 있는 코드

품종 API 목록에는 없지만 누리집 품종 선택 목록에는 있는 코드다. 실제 공공 데이터에 쓰이는 것이 있어 카탈로그에 보조 항목으로 넣는다(2026-10-31 사용자 결정). 이 항목만으로 생긴 정규화 코드는 AI 추천 대상이 아니다.

| 코드 | 이름 | 정규화 코드 | 그룹 코드 |
|---|---|---|---|
| `000142` | "라이카" | DOG_LAIKA_UNSPECIFIED | DOG_LAIKA_UNSPECIFIED |
| `000016` | "벨지안 셰퍼드 독" | DOG_BELGIAN_SHEPHERD_UNSPECIFIED | DOG_BELGIAN_SHEPHERD_UNSPECIFIED |
| `000026` | "불 테리어" | DOG_BULL_TERRIER | DOG_BULL_TERRIER |
| `000151` | "시베리안라이카" | DOG_SIBERIAN_LAIKA_UNSPECIFIED | DOG_SIBERIAN_LAIKA_UNSPECIFIED |
| `000051` | "저먼 포인터" | DOG_GERMAN_POINTER_UNSPECIFIED | DOG_GERMAN_POINTER_UNSPECIFIED |
| `000036` | "콜리" | DOG_COLLIE_UNSPECIFIED | DOG_COLLIE |
| `000126` | "포인터" | DOG_POINTER_UNSPECIFIED | DOG_ENGLISH_POINTER |
| `000127` | "폭스테리어" | DOG_FOX_TERRIER_UNSPECIFIED | DOG_FOX_TERRIER_UNSPECIFIED |
| `000128` | "푸들" | DOG_POODLE_UNSPECIFIED | DOG_POODLE |
