# 프롬프트 목록 검토표

`prompt_catalog_check.py --write-review`로 만든다. 직접 고치지 않는다.

- 프롬프트 목록 버전 `2026-11-01.2` (approved), 품종 매핑 버전 `2026-11-01.4`
- 모델 `google/siglip2-so400m-patch16-384` (revision `dd658faac399`)
- AI 추천 대상 품종 200개: 개 166, 고양이 34
- 품종별 이름 수: 1개 151품종, 2개 39품종, 3개 7품종, 4개 1품종, 5개 1품종, 7개 1품종
- 기본 문장 틀: `a photo of a {}, a type of dog.`, 정규화 `punctuation` (예: `a photo of a maltese a type of dog`)

## 1. 축종 프롬프트

| 축종 | 이름 | 문장(기본 틀) |
|---|---|---|
| 개 | dog | `a photo of a dog` |
| 고양이 | cat | `a photo of a cat` |
| 기타축종 | rabbit | `a photo of a rabbit` |
| 기타축종 | chicken | `a photo of a chicken` |
| 기타축종 | parrot | `a photo of a parrot` |
| 기타축종 | hamster | `a photo of a hamster` |
| 기타축종 | turtle | `a photo of a turtle` |
| 기타축종 | lizard | `a photo of a lizard` |
| 기타축종 | bird | `a photo of a bird` |

## 2. 쓰지 않는 이름

| 코드 | 한국어 이름 | 이름 | 이유 |
|---|---|---|---|
| `CAT_BALINESE` | 발리네즈 | Siamese Longhair (Balinese) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `CAT_HAVANA_BROWN` | 하바나 브라운 | Havana | 도시 이름이고, 영국에서는 갈색 오리엔탈 쇼트헤어를 가리킨다(1차 보고서 4.1). 'Havana Brown'은 남는다. |
| `CAT_HAVANA_BROWN` | 하바나 브라운 | Havana (Suffolk / Havana Brown) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `CAT_HIGHLAND_FOLD` | 하일랜드 폴드 | Highland Fold (Scottish Fold Longhair) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `CAT_MIXED` | 믹스묘 | Household Pets | 'Household Pet'의 복수형 중복 |
| `CAT_NEBELUNG` | 니벨룽 | Nebelung (Russian Blue Longhair) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_AKITA` | 아키다 | Akita | 같은 축종의 다른 코드와 겹침: ['DOG_AMERICAN_AKITA'] |
| `DOG_AMERICAN_AKITA` | 아메리칸 아키다 | Akita | 같은 축종의 다른 코드와 겹침: ['DOG_AKITA'] |
| `DOG_AMERICAN_COCKER_SPANIEL` | 아메리칸 코카 스파니엘 | Spaniel (American Cocker) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_BELGIAN_GROENENDAEL` | 벨지안 셰퍼드 독(그로넨달) | Belgian Shepherd Dog (Groenendael) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_BELGIAN_LAEKENOIS` | 벨지안 셰퍼드 독(라케노이즈) | Belgian Shepherd Dog (Laekenois) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_BELGIAN_MALINOIS` | 벨지안 셰퍼드 독(마리노이즈) | Belgian Shepherd Dog (Malinois) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_BELGIAN_TERVUEREN` | 벨지안 셰퍼드 독(테르뷰렌) | Belgian Shepherd Dog (Tervueren) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_BORZOI` | 보르조이 | Borzoi - Russian Hunting Sighthound | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_CZECHOSLOVAKIAN_WOLFDOG` | 체코슬로바이칸 울프독 | Czechoslovakian Vlcak (Czechoslovakian Wolfdog) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_ENGLISH_COCKER_SPANIEL` | 잉글리쉬 코카 스파니엘 | Spaniel (Cocker) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_ENGLISH_POINTER` | 잉글리쉬 포인터 | Pointer | 일반 단어(가리키는 것)로도 쓰여 뜻이 넓다. 'English Pointer'는 남는다. |
| `DOG_ENGLISH_SPRINGER_SPANIEL` | 잉글리쉬 스프링거 스파니엘 | Spaniel (English Springer) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_FLAT_COATED_RETRIEVER` | 플랫 코티드 리트리버 | Retriever (Flat Coated) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_FOX_TERRIER_SMOOTH` | 폭스 테리어(스무스) | Fox Terrier (Smooth) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_FOX_TERRIER_WIRE` | 폭스 테리어(와이어) | Fox Terrier (Wire) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_GERMAN_SPITZ_KLEIN` | 클라인스피츠 | German Spitz (Klein) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_GERMAN_SPITZ_MITTEL` | 미텔 스피츠 | German Spitz (Mittel) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_GOLDEN_RETRIEVER` | 골든 리트리버 | Retriever (Golden) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_KEESHOND` | 키스 훈드 | Keeshond (Wolfsspitz) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_LABRADOR_RETRIEVER` | 라브라도 리트리버 | Retriever (Labrador) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_MANCHESTER_TERRIER` | 맨체스터테리어 | Manchester Terrier (Standard) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_MINIATURE_BULL_TERRIER` | 미니어쳐 불 테리어 | Bull Terrier (Miniature) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_PETIT_BASSET_GRIFFON_VENDEEN` | 프티 바세 그리퐁 방댕 | Basset Griffon Vendeen (Petit) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_POODLE_MINIATURE` | 미니어쳐 푸들 | Poodle (Miniature) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_POODLE_STANDARD` | 스탠다드 푸들 | Poodle (Standard) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_POODLE_TOY` | 토이 푸들 | Poodle (Toy) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_TOY_MANCHESTER_TERRIER` | 토이 맨체스터 테리어 | English Toy Terrier (Black & Tan) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_TOY_MANCHESTER_TERRIER` | 토이 맨체스터 테리어 | Manchester Terrier (Toy) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_VIZSLA` | 비즐라 | Hungarian Short-haired Pointer (Vizsla) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_WELSH_CORGI_CARDIGAN` | 웰시 코기 카디건 | Welsh Corgi (Cardigan) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_WELSH_CORGI_PEMBROKE` | 웰시 코기 펨브로크 | Welsh Corgi (Pembroke) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |
| `DOG_WELSH_SPRINGER_SPANIEL` | 웰시 스프링어 스패니얼 | Spaniel (Welsh Springer) | 괄호·대시가 든 이름(자동으로 고쳐 쓰지 않음) |

## 3. 어순만 바꿔 더한 이름

| 코드 | 카탈로그 이름 | 더한 이름 |
|---|---|---|
| `DOG_TOY_MANCHESTER_TERRIER` | Manchester Terrier (Toy) | toy manchester terrier |
| `DOG_ROUGH_COLLIE` | Collie Rough | rough collie |
| `DOG_SMOOTH_COLLIE` | Collie Smooth | smooth collie |

## 4. 특수 분류에 더한 문구

- `CAT_KOREAN_DSH` 한국 고양이: 사용 ['orange tabby cat', 'mackerel tabby cat', 'calico cat', 'tuxedo cat', 'solid black cat', 'tortoiseshell cat'], 꺼 둠 -
  - 근거: 260927 기획 §7.2 하위 외형 프롬프트(orange tabby, mackerel tabby, calico, tuxedo, solid black, tortoiseshell). 'tuxedo'·'mackerel'은 다른 뜻(옷·생선)이 있어 뒤에 'cat'을 붙인다(품종 명세 4.2).
- `DOG_MIXED` 믹스견: 사용 ['domestic dog with mixed physical traits', 'korean mixed-breed dog', 'korean village dog'], 꺼 둠 -
  - 근거: 260927 기획 §8.1 대표 프롬프트. 'korean village dog'는 확인 B(2026-11-01) 측정에서 끄면 같은 개의 사진 1·2 결과 일치가 내려가 유지함(사용자 결정). 품종명이 아니라 믹스견을 설명하는 보조 문구로 쓴다.
- `CAT_MIXED` 믹스묘: 사용 -, 꺼 둠 ['mixed-breed cat']
  - 근거: 카탈로그 이름은 'Household Pet', 'House Cat'(CFA·FIFe 분류명). 'mixed-breed cat'은 믹스견의 'mixed-breed dog'과 같은 꼴로 사용자가 더함(2026-11-01, 2단계 확인 A). 확인 B(2026-11-01) 측정에서 있을 때와 없을 때 차이가 없어(모든 지표의 95% 구간이 0 포함) 미리 정한 규칙(비기면 단순한 쪽)대로 끔(사용자 결정).

## 5. 품종별 프롬프트 이름

| 축종 | 코드 | 한국어 이름 | 검색 그룹 | 프롬프트 이름 |
|---|---|---|---|---|
| 고양이 | `CAT_ABYSSINIAN` | 아비시니안 | `CAT_ABYSSINIAN` | Abyssinian |
| 고양이 | `CAT_AMERICAN_SHORTHAIR` | 아메리칸 쇼트헤어 | `CAT_AMERICAN_SHORTHAIR` | American Shorthair |
| 고양이 | `CAT_BALINESE` | 발리네즈 | `CAT_BALINESE` | Balinese |
| 고양이 | `CAT_BENGAL` | 벵갈 | `CAT_BENGAL` | Bengal |
| 고양이 | `CAT_BIRMAN` | 버만 | `CAT_BIRMAN` | Birman; Sacred Birman |
| 고양이 | `CAT_BOMBAY` | 봄베이 | `CAT_BOMBAY` | Bombay |
| 고양이 | `CAT_BRITISH_LONGHAIR` | 브리티쉬롱헤어 | `CAT_BRITISH` | British Longhair |
| 고양이 | `CAT_BRITISH_SHORTHAIR` | 브리티시 쇼트헤어 | `CAT_BRITISH` | British Shorthair |
| 고양이 | `CAT_CHARTREUX` | 샤트룩스 | `CAT_CHARTREUX` | Chartreux |
| 고양이 | `CAT_DEVON_REX` | 데본 렉스 | `CAT_DEVON_REX` | Devon Rex |
| 고양이 | `CAT_HAVANA_BROWN` | 하바나 브라운 | `CAT_HAVANA_BROWN` | Havana Brown |
| 고양이 | `CAT_HIGHLAND_FOLD` | 하일랜드 폴드 | `CAT_SCOTTISH_FOLD` | Scottish Fold Longhair |
| 고양이 | `CAT_JAPANESE_BOBTAIL` | 재패니즈밥테일 | `CAT_JAPANESE_BOBTAIL` | Japanese Bobtail; Japanese Bobtail Shorthair |
| 고양이 | `CAT_KOREAN_DSH` | 한국 고양이 | `CAT_KOREAN_DSH` | Korean Domestic Shorthair; orange tabby cat; mackerel tabby cat; calico cat; tuxedo cat; solid black cat; tortoiseshell cat |
| 고양이 | `CAT_MAINE_COON` | 메인쿤 | `CAT_MAINE_COON` | Maine Coon; Maine Coon Cat |
| 고양이 | `CAT_MANX` | 맹크스 | `CAT_MANX` | Manx |
| 고양이 | `CAT_MIXED` | 믹스묘 | `CAT_MIXED` | Household Pet; House Cat |
| 고양이 | `CAT_MUNCHKIN` | 먼치킨 | `CAT_MUNCHKIN` | Munchkin |
| 고양이 | `CAT_NEBELUNG` | 니벨룽 | `CAT_NEBELUNG` | Nebelung |
| 고양이 | `CAT_NORWEGIAN_FOREST` | 노르웨이 숲 | `CAT_NORWEGIAN_FOREST` | Norwegian Forest Cat; Norwegian Forest |
| 고양이 | `CAT_PERSIAN` | 페르시안 | `CAT_PERSIAN` | Persian; Colourpoint Himalayan |
| 고양이 | `CAT_RAGDOLL` | 레그돌 | `CAT_RAGDOLL` | Ragdoll |
| 고양이 | `CAT_RUSSIAN_BLUE` | 러시안 블루 | `CAT_RUSSIAN_BLUE` | Russian Blue |
| 고양이 | `CAT_SAVANNAH` | 사바나캣 | `CAT_SAVANNAH` | Savannah |
| 고양이 | `CAT_SCOTTISH_FOLD` | 스코티시폴드 | `CAT_SCOTTISH_FOLD` | Scottish Fold |
| 고양이 | `CAT_SELKIRK_REX` | 셀커크 렉스 | `CAT_SELKIRK_REX` | Selkirk Rex |
| 고양이 | `CAT_SIAMESE` | 샴 | `CAT_SIAMESE` | Siamese |
| 고양이 | `CAT_SIBERIAN` | 시베리안 포레스트 | `CAT_SIBERIAN` | Siberian; Siberian Cat; Neva Masquerade |
| 고양이 | `CAT_SINGAPURA` | 싱가퓨라 | `CAT_SINGAPURA` | Singapura |
| 고양이 | `CAT_SNOWSHOE` | 스노우 슈 | `CAT_SNOWSHOE` | Snowshoe |
| 고양이 | `CAT_SOMALI` | 소말리 | `CAT_SOMALI` | Somali |
| 고양이 | `CAT_SPHYNX` | 스핑크스 | `CAT_SPHYNX` | Sphynx; Canadian Sphynx |
| 고양이 | `CAT_TONKINESE` | 통키니즈 | `CAT_TONKINESE` | Tonkinese |
| 고양이 | `CAT_TURKISH_ANGORA` | 터키시 앙고라 | `CAT_TURKISH_ANGORA` | Turkish Angora |
| 개 | `DOG_AFFENPINSCHER` | 아펜핀셔 | `DOG_AFFENPINSCHER` | Affenpinscher |
| 개 | `DOG_AFGHAN_HOUND` | 아프간 하운드 | `DOG_AFGHAN_HOUND` | Afghan Hound |
| 개 | `DOG_AIREDALE_TERRIER` | 에어델 테리어 | `DOG_AIREDALE_TERRIER` | Airedale Terrier |
| 개 | `DOG_AKITA` | 아키다 | `DOG_AKITA` | Japanese Akitainu; Japanese Akita Inu |
| 개 | `DOG_ALASKAN_MALAMUTE` | 알라스칸 말라뮤트 | `DOG_ALASKAN_MALAMUTE` | Alaskan Malamute |
| 개 | `DOG_AMERICAN_AKITA` | 아메리칸 아키다 | `DOG_AMERICAN_AKITA` | American Akita |
| 개 | `DOG_AMERICAN_BULLDOG` | 아메리칸 불독 | `DOG_AMERICAN_BULLDOG` | American Bulldog |
| 개 | `DOG_AMERICAN_BULLY` | 아메리칸불리 | `DOG_AMERICAN_BULLY` | American Bully |
| 개 | `DOG_AMERICAN_COCKER_SPANIEL` | 아메리칸 코카 스파니엘 | `DOG_AMERICAN_COCKER_SPANIEL` | American Cocker Spaniel; Cocker Spaniel |
| 개 | `DOG_AMERICAN_ESKIMO` | 아메리칸 에스키모 | `DOG_AMERICAN_ESKIMO` | American Eskimo Dog; American Eskimo |
| 개 | `DOG_AMERICAN_STAFFORDSHIRE_TERRIER` | 아메리칸 스태퍼드셔 테리어 | `DOG_AMERICAN_STAFFORDSHIRE_TERRIER` | American Staffordshire Terrier |
| 개 | `DOG_ANATOLIAN_SHEPHERD` | 아나톨리안 셰퍼드 | `DOG_ANATOLIAN_SHEPHERD` | Anatolian Shepherd Dog; Anatolian Shepherd |
| 개 | `DOG_AUSTRALIAN_CATTLE_DOG` | 오스트레일리안 케틀독 | `DOG_AUSTRALIAN_CATTLE_DOG` | Australian Cattle Dog |
| 개 | `DOG_AUSTRALIAN_KELPIE` | 오스트레일리안 켈피 | `DOG_AUSTRALIAN_KELPIE` | Australian Kelpie |
| 개 | `DOG_AUSTRALIAN_SHEPHERD` | 오스트랄리안 셰퍼드 독 | `DOG_AUSTRALIAN_SHEPHERD` | Australian Shepherd |
| 개 | `DOG_AUSTRALIAN_SILKY_TERRIER` | 실키테리어 | `DOG_AUSTRALIAN_SILKY_TERRIER` | Australian Silky Terrier; Silky Terrier |
| 개 | `DOG_AZAWAKH` | 아자와크 | `DOG_AZAWAKH` | Azawakh |
| 개 | `DOG_BASENJI` | 바센지 | `DOG_BASENJI` | Basenji |
| 개 | `DOG_BASSET_HOUND` | 바셋 하운드 | `DOG_BASSET_HOUND` | Basset Hound |
| 개 | `DOG_BEAGLE` | 비글 | `DOG_BEAGLE` | Beagle |
| 개 | `DOG_BEARDED_COLLIE` | 비어디드 콜리 | `DOG_BEARDED_COLLIE` | Bearded Collie |
| 개 | `DOG_BEDLINGTON_TERRIER` | 베들링턴 테리어 | `DOG_BEDLINGTON_TERRIER` | Bedlington Terrier |
| 개 | `DOG_BELGIAN_GROENENDAEL` | 벨지안 셰퍼드 독(그로넨달) | `DOG_BELGIAN_GROENENDAEL` | Belgian Sheepdog |
| 개 | `DOG_BELGIAN_LAEKENOIS` | 벨지안 셰퍼드 독(라케노이즈) | `DOG_BELGIAN_LAEKENOIS` | Belgian Laekenois |
| 개 | `DOG_BELGIAN_MALINOIS` | 벨지안 셰퍼드 독(마리노이즈) | `DOG_BELGIAN_MALINOIS` | Belgian Malinois |
| 개 | `DOG_BELGIAN_TERVUEREN` | 벨지안 셰퍼드 독(테르뷰렌) | `DOG_BELGIAN_TERVUEREN` | Belgian Tervuren |
| 개 | `DOG_BERNESE_MOUNTAIN_DOG` | 버니즈 마운틴 독 | `DOG_BERNESE_MOUNTAIN_DOG` | Bernese Mountain Dog |
| 개 | `DOG_BICHON_FRISE` | 비숑 프리제 | `DOG_BICHON_FRISE` | Bichon Frise |
| 개 | `DOG_BLACK_RUSSIAN_TERRIER` | 블랙 테리어 | `DOG_BLACK_RUSSIAN_TERRIER` | Russian Black Terrier; Black Russian Terrier |
| 개 | `DOG_BOLOGNESE` | 볼로네즈 | `DOG_BOLOGNESE` | Bolognese |
| 개 | `DOG_BORDER_COLLIE` | 보더 콜리 | `DOG_BORDER_COLLIE` | Border Collie |
| 개 | `DOG_BORZOI` | 보르조이 | `DOG_BORZOI` | Borzoi |
| 개 | `DOG_BOSTON_TERRIER` | 보스턴 테리어 | `DOG_BOSTON_TERRIER` | Boston Terrier |
| 개 | `DOG_BOUVIER_DES_FLANDRES` | 부비에 데 플랑드르 | `DOG_BOUVIER_DES_FLANDRES` | Bouvier des Flandres |
| 개 | `DOG_BOXER` | 복서 | `DOG_BOXER` | Boxer |
| 개 | `DOG_BRITTANY` | 브리타니 스파니엘 | `DOG_BRITTANY` | Brittany; Brittany Spaniel; Epagneul Breton |
| 개 | `DOG_BRUSSELS_GRIFFON` | 브뤼셀그리펀 | `DOG_BRUSSELS_GRIFFON` | Griffon Bruxellois; Brussels Griffon |
| 개 | `DOG_CAIRN_TERRIER` | 케언 테리어 | `DOG_CAIRN_TERRIER` | Cairn Terrier |
| 개 | `DOG_CANADIAN_ESKIMO_DOG` | 케나디언 에스키모 독 | `DOG_CANADIAN_ESKIMO_DOG` | Canadian Eskimo Dog |
| 개 | `DOG_CANE_CORSO` | 카네 코르소 | `DOG_CANE_CORSO` | Italian Cane Corso; Cane Corso; Cane Corso Italiano |
| 개 | `DOG_CAUCASIAN_SHEPHERD` | 코카시안 오브차카(코카시안 셰퍼드 독) | `DOG_CAUCASIAN_SHEPHERD` | Caucasian Shepherd Dog; Caucasian Ovcharka |
| 개 | `DOG_CAVALIER_KING_CHARLES_SPANIEL` | 캐벌리어 킹 찰스 스파니엘 | `DOG_CAVALIER_KING_CHARLES_SPANIEL` | Cavalier King Charles Spaniel |
| 개 | `DOG_CENTRAL_ASIAN_SHEPHERD` | 중앙아시안 셰퍼드 | `DOG_CENTRAL_ASIAN_SHEPHERD` | Central Asia Shepherd Dog; Central Asian Shepherd Dog; Central Asian Shepherd |
| 개 | `DOG_CHIHUAHUA` | 치와와 | `DOG_CHIHUAHUA` | Chihuahua |
| 개 | `DOG_CHINESE_CRESTED` | 차이니즈 크레스티드 독 | `DOG_CHINESE_CRESTED` | Chinese Crested; Chinese Crested Dog |
| 개 | `DOG_CHOW_CHOW` | 차우차우 | `DOG_CHOW_CHOW` | Chow Chow |
| 개 | `DOG_COTON_DE_TULEAR` | 꼬똥 드 뚤레아 | `DOG_COTON_DE_TULEAR` | Coton de Tulear |
| 개 | `DOG_CZECHOSLOVAKIAN_WOLFDOG` | 체코슬로바이칸 울프독 | `DOG_CZECHOSLOVAKIAN_WOLFDOG` | Czechoslovakian Wolfdog; Czechoslovakian Vlciak |
| 개 | `DOG_DACHSHUND_MINIATURE` | 미니어쳐 닥스훈트 | `DOG_DACHSHUND` | Miniature Dachshund |
| 개 | `DOG_DACHSHUND_RABBIT` | 래빗 닥스훈트 | `DOG_DACHSHUND` | Rabbit Dachshund |
| 개 | `DOG_DACHSHUND_STANDARD` | 스탠다드 닥스훈트 | `DOG_DACHSHUND` | Standard Dachshund |
| 개 | `DOG_DALMATIAN` | 달마시안 | `DOG_DALMATIAN` | Dalmatian |
| 개 | `DOG_DANDIE_DINMONT_TERRIER` | 댄디 딘몬트 테리어 | `DOG_DANDIE_DINMONT_TERRIER` | Dandie Dinmont Terrier |
| 개 | `DOG_DOBERMANN` | 도베르만 | `DOG_DOBERMANN` | Dobermann; Doberman Pinscher |
| 개 | `DOG_DOGO_ARGENTINO` | 도고 아르젠티노 | `DOG_DOGO_ARGENTINO` | Dogo Argentino |
| 개 | `DOG_EAST_SIBERIAN_LAIKA` | 이스트 시베리언 라이카 | `DOG_EAST_SIBERIAN_LAIKA` | East Siberian Laika |
| 개 | `DOG_ENGLISH_BULLDOG` | 불독 | `DOG_ENGLISH_BULLDOG` | Bulldog; English Bulldog |
| 개 | `DOG_ENGLISH_COCKER_SPANIEL` | 잉글리쉬 코카 스파니엘 | `DOG_ENGLISH_COCKER_SPANIEL` | English Cocker Spaniel |
| 개 | `DOG_ENGLISH_MASTIFF` | 마스티프 | `DOG_ENGLISH_MASTIFF` | Mastiff |
| 개 | `DOG_ENGLISH_POINTER` | 잉글리쉬 포인터 | `DOG_ENGLISH_POINTER` | English Pointer |
| 개 | `DOG_ENGLISH_SETTER` | 잉글리쉬 세터 | `DOG_ENGLISH_SETTER` | English Setter |
| 개 | `DOG_ENGLISH_SPRINGER_SPANIEL` | 잉글리쉬 스프링거 스파니엘 | `DOG_ENGLISH_SPRINGER_SPANIEL` | English Springer Spaniel |
| 개 | `DOG_FILA_BRASILEIRO` | 필라 브라질레이로 | `DOG_FILA_BRASILEIRO` | Fila Brasileiro |
| 개 | `DOG_FLAT_COATED_RETRIEVER` | 플랫 코티드 리트리버 | `DOG_FLAT_COATED_RETRIEVER` | Flat-Coated Retriever |
| 개 | `DOG_FOX_TERRIER_SMOOTH` | 폭스 테리어(스무스) | `DOG_FOX_TERRIER_SMOOTH` | Smooth Fox Terrier |
| 개 | `DOG_FOX_TERRIER_WIRE` | 폭스 테리어(와이어) | `DOG_FOX_TERRIER_WIRE` | Wire Fox Terrier |
| 개 | `DOG_FRENCH_BULLDOG` | 프렌치 불독 | `DOG_FRENCH_BULLDOG` | French Bulldog |
| 개 | `DOG_GERMAN_HUNTING_TERRIER` | 저먼 헌팅 테리어 | `DOG_GERMAN_HUNTING_TERRIER` | Jagdterrier; German Hunting Terrier |
| 개 | `DOG_GERMAN_SHEPHERD` | 저먼 셰퍼드 독 | `DOG_GERMAN_SHEPHERD` | German Shepherd Dog |
| 개 | `DOG_GERMAN_SHORTHAIRED_POINTER` | 저먼 쇼트헤어드 포인터 | `DOG_GERMAN_SHORTHAIRED_POINTER` | German Shorthaired Pointer; German Short-haired Pointing Dog |
| 개 | `DOG_GERMAN_SPITZ_KLEIN` | 클라인스피츠 | `DOG_GERMAN_SPITZ` | German Miniature Spitz |
| 개 | `DOG_GERMAN_SPITZ_MITTEL` | 미텔 스피츠 | `DOG_GERMAN_SPITZ` | German Medium Size Spitz |
| 개 | `DOG_GERMAN_WIREHAIRED_POINTER` | 저먼 와이어헤어드 포인터 | `DOG_GERMAN_WIREHAIRED_POINTER` | German Wirehaired Pointer; German Wire-haired Pointing Dog |
| 개 | `DOG_GIANT_SCHNAUZER` | 자이언트 슈나우져 | `DOG_GIANT_SCHNAUZER` | Giant Schnauzer |
| 개 | `DOG_GOLDEN_RETRIEVER` | 골든 리트리버 | `DOG_GOLDEN_RETRIEVER` | Golden Retriever |
| 개 | `DOG_GORDON_SETTER` | 고든 세터 | `DOG_GORDON_SETTER` | Gordon Setter |
| 개 | `DOG_GREAT_DANE` | 그레이트 덴 | `DOG_GREAT_DANE` | Great Dane |
| 개 | `DOG_GREAT_PYRENEES` | 그레이트 피레니즈 | `DOG_GREAT_PYRENEES` | Pyrenean Mountain Dog; Great Pyrenees |
| 개 | `DOG_GREYHOUND` | 그레이 하운드 | `DOG_GREYHOUND` | Greyhound |
| 개 | `DOG_GRIFFON_BELGE` | 그리펀 벨지언 | `DOG_BRUSSELS_GRIFFON` | Griffon Belge |
| 개 | `DOG_HAVANESE` | 허배너스 | `DOG_HAVANESE` | Havanese |
| 개 | `DOG_IRISH_RED_AND_WHITE_SETTER` | 아이리쉬 레드 앤 화이트 세터 | `DOG_IRISH_RED_AND_WHITE_SETTER` | Irish Red and White Setter |
| 개 | `DOG_IRISH_SETTER` | 아이리쉬 세터 | `DOG_IRISH_SETTER` | Irish Setter; Irish Red Setter |
| 개 | `DOG_IRISH_SOFT_COATED_WHEATEN_TERRIER` | 아이리쉬 소프트 코티드 휘튼 테리어 | `DOG_IRISH_SOFT_COATED_WHEATEN_TERRIER` | Soft Coated Wheaten Terrier; Irish Soft Coated Wheaten Terrier |
| 개 | `DOG_IRISH_WOLFHOUND` | 아이리쉬 울프 하운드 | `DOG_IRISH_WOLFHOUND` | Irish Wolfhound |
| 개 | `DOG_ITALIAN_GREYHOUND` | 이탈리안 그레이 하운드 | `DOG_ITALIAN_GREYHOUND` | Italian Greyhound; Italian Sighthound |
| 개 | `DOG_JACK_RUSSELL_TERRIER` | 잭 러셀 테리어 | `DOG_JACK_RUSSELL_TERRIER` | Jack Russell Terrier |
| 개 | `DOG_JAPANESE_CHIN` | 제페니스 친 | `DOG_JAPANESE_CHIN` | Japanese Chin |
| 개 | `DOG_JAPANESE_SPITZ` | 재패니즈 스피츠 | `DOG_JAPANESE_SPITZ` | Japanese Spitz |
| 개 | `DOG_JINDO` | 진도견 | `DOG_JINDO` | Korea Jindo Dog; Korean Jindo Dog; Korean Jindo; Jindo; Jindo Dog of Jindo Island |
| 개 | `DOG_KANGAL_SHEPHERD` | 캉갈 셰퍼드 독 | `DOG_ANATOLIAN_SHEPHERD` | Kangal Shepherd Dog; Turkish Kangal Dog; Kangal Dog |
| 개 | `DOG_KARELIAN_BEAR_DOG` | 카레리안 베어독 | `DOG_KARELIAN_BEAR_DOG` | Karelian Bear Dog |
| 개 | `DOG_KEESHOND` | 키스 훈드 | `DOG_KEESHOND` | Keeshond |
| 개 | `DOG_KERRY_BLUE_TERRIER` | 케리 블루 테리어 | `DOG_KERRY_BLUE_TERRIER` | Kerry Blue Terrier |
| 개 | `DOG_KISHU` | 키슈 | `DOG_KISHU` | Kishu; Kishu Ken |
| 개 | `DOG_LABRADOR_RETRIEVER` | 라브라도 리트리버 | `DOG_LABRADOR_RETRIEVER` | Labrador Retriever |
| 개 | `DOG_LAGOTTO_ROMAGNOLO` | 라고토 로마그놀로 | `DOG_LAGOTTO_ROMAGNOLO` | Lagotto Romagnolo; Romagna Water Dog |
| 개 | `DOG_LAKELAND_TERRIER` | 레이크랜드 테리어 | `DOG_LAKELAND_TERRIER` | Lakeland Terrier |
| 개 | `DOG_LHASA_APSO` | 라사 압소 | `DOG_LHASA_APSO` | Lhasa Apso |
| 개 | `DOG_MALTESE` | 말티즈 | `DOG_MALTESE` | Maltese |
| 개 | `DOG_MANCHESTER_TERRIER` | 맨체스터테리어 | `DOG_MANCHESTER_TERRIER` | Manchester Terrier |
| 개 | `DOG_MINIATURE_BULL_TERRIER` | 미니어쳐 불 테리어 | `DOG_MINIATURE_BULL_TERRIER` | Miniature Bull Terrier |
| 개 | `DOG_MINIATURE_PINSCHER` | 미니어쳐 핀셔 | `DOG_MINIATURE_PINSCHER` | Miniature Pinscher |
| 개 | `DOG_MINIATURE_SCHNAUZER` | 미니어쳐 슈나우저 | `DOG_MINIATURE_SCHNAUZER` | Miniature Schnauzer |
| 개 | `DOG_MIXED` | 믹스견 | `DOG_MIXED` | Mixed-breed dog; domestic dog with mixed physical traits; korean mixed-breed dog; korean village dog |
| 개 | `DOG_NEAPOLITAN_MASTIFF` | 네오폴리탄 마스티프 | `DOG_NEAPOLITAN_MASTIFF` | Neapolitan Mastiff |
| 개 | `DOG_NEWFOUNDLAND` | 뉴펀들랜드 | `DOG_NEWFOUNDLAND` | Newfoundland |
| 개 | `DOG_NORFOLK_TERRIER` | 노퍽 테리어 | `DOG_NORFOLK_TERRIER` | Norfolk Terrier |
| 개 | `DOG_NORWICH_TERRIER` | 노리치 테리어 | `DOG_NORWICH_TERRIER` | Norwich Terrier |
| 개 | `DOG_OLDE_ENGLISH_BULLDOGGE` | 올드 잉글리쉬 불독 | `DOG_OLDE_ENGLISH_BULLDOGGE` | Olde English Bulldogge |
| 개 | `DOG_OLD_ENGLISH_SHEEPDOG` | 올드 잉글리쉬 쉽독 | `DOG_OLD_ENGLISH_SHEEPDOG` | Old English Sheepdog |
| 개 | `DOG_PAPILLON` | 빠삐용(콘티넨탈 토이 스파니엘) | `DOG_CONTINENTAL_TOY_SPANIEL` | Papillon |
| 개 | `DOG_PARSON_RUSSELL_TERRIER` | 파슨 러셀 테리어 | `DOG_PARSON_RUSSELL_TERRIER` | Parson Russell Terrier |
| 개 | `DOG_PATTERDALE_TERRIER` | 페터데일테리어 | `DOG_PATTERDALE_TERRIER` | Patterdale Terrier |
| 개 | `DOG_PEKINGESE` | 페키니즈 | `DOG_PEKINGESE` | Pekingese |
| 개 | `DOG_PETIT_BASSET_GRIFFON_VENDEEN` | 프티 바세 그리퐁 방댕 | `DOG_PETIT_BASSET_GRIFFON_VENDEEN` | Petit Basset Griffon Vendéen |
| 개 | `DOG_PHALENE` | 팔렌(콘티넨탈 토이 스파니엘) | `DOG_CONTINENTAL_TOY_SPANIEL` | Phalène |
| 개 | `DOG_PHARAOH_HOUND` | 파라오 하운드 | `DOG_PHARAOH_HOUND` | Pharaoh Hound |
| 개 | `DOG_PIT_BULL_TERRIER` | 아메리칸 핏불 테리어 | `DOG_PIT_BULL_TERRIER` | American Pit Bull Terrier |
| 개 | `DOG_PLOTT_HOUND` | 플롯하운드 | `DOG_PLOTT_HOUND` | Plott Hound |
| 개 | `DOG_POMERANIAN` | 포메라니안 | `DOG_POMERANIAN` | Pomeranian |
| 개 | `DOG_POODLE_MEDIUM` | 미디엄 푸들 | `DOG_POODLE` | Medium Poodle |
| 개 | `DOG_POODLE_MINIATURE` | 미니어쳐 푸들 | `DOG_POODLE` | Miniature Poodle |
| 개 | `DOG_POODLE_STANDARD` | 스탠다드 푸들 | `DOG_POODLE` | Standard Poodle |
| 개 | `DOG_POODLE_TOY` | 토이 푸들 | `DOG_POODLE` | Toy Poodle |
| 개 | `DOG_PORTUGUESE_WATER_DOG` | 포르투갈 워터 도그 | `DOG_PORTUGUESE_WATER_DOG` | Portuguese Water Dog |
| 개 | `DOG_PRESA_CANARIO` | 프레사까나리오 | `DOG_PRESA_CANARIO` | Presa Canario; Perro De Presa Canario; Dogo Canario |
| 개 | `DOG_PUG` | 퍼그 | `DOG_PUG` | Pug |
| 개 | `DOG_PULI` | 풀리 | `DOG_PULI` | Puli; Hungarian Puli |
| 개 | `DOG_RAT_TERRIER` | 랫 테리어 | `DOG_RAT_TERRIER` | Rat Terrier |
| 개 | `DOG_RHODESIAN_RIDGEBACK` | 로디지안 리즈백 | `DOG_RHODESIAN_RIDGEBACK` | Rhodesian Ridgeback |
| 개 | `DOG_ROTTWEILER` | 로트와일러 | `DOG_ROTTWEILER` | Rottweiler |
| 개 | `DOG_ROUGH_COLLIE` | 러프콜리 | `DOG_COLLIE` | Collie Rough; rough collie |
| 개 | `DOG_RUSSIAN_TOY` | 러시안 토이 | `DOG_RUSSIAN_TOY` | Russian Toy; Russkiy Toy |
| 개 | `DOG_SAINT_BERNARD` | 세인트 버나드 | `DOG_SAINT_BERNARD` | St. Bernard; Saint Bernard |
| 개 | `DOG_SALUKI` | 살루키 | `DOG_SALUKI` | Saluki |
| 개 | `DOG_SAMOYED` | 사모예드 | `DOG_SAMOYED` | Samoyed |
| 개 | `DOG_SCHIPPERKE` | 스키퍼키 | `DOG_SCHIPPERKE` | Schipperke |
| 개 | `DOG_SCOTTISH_DEERHOUND` | 스코티시 디어하운드 | `DOG_SCOTTISH_DEERHOUND` | Deerhound; Scottish Deerhound |
| 개 | `DOG_SCOTTISH_TERRIER` | 스코티쉬 테리어 | `DOG_SCOTTISH_TERRIER` | Scottish Terrier |
| 개 | `DOG_SEALYHAM_TERRIER` | 실리햄 테리어 | `DOG_SEALYHAM_TERRIER` | Sealyham Terrier |
| 개 | `DOG_SHAR_PEI` | 샤페이 | `DOG_SHAR_PEI` | Shar Pei; Chinese Shar-Pei |
| 개 | `DOG_SHETLAND_SHEEPDOG` | 셔틀랜드 쉽독 | `DOG_SHETLAND_SHEEPDOG` | Shetland Sheepdog |
| 개 | `DOG_SHIBA_INU` | 시바 | `DOG_SHIBA_INU` | Shiba; Shiba Inu; Japanese Shiba Inu |
| 개 | `DOG_SHIH_TZU` | 시츄 | `DOG_SHIH_TZU` | Shih Tzu |
| 개 | `DOG_SHIKOKU` | 시코쿠 | `DOG_SHIKOKU` | Shikoku; Shikoku Ken |
| 개 | `DOG_SIBERIAN_HUSKY` | 시베리안 허스키 | `DOG_SIBERIAN_HUSKY` | Siberian Husky |
| 개 | `DOG_SLOUGHI` | 슬루기 | `DOG_SLOUGHI` | Sloughi |
| 개 | `DOG_SMOOTH_COLLIE` | 스무스콜리 | `DOG_COLLIE` | Collie Smooth; smooth collie |
| 개 | `DOG_STAFFORDSHIRE_BULL_TERRIER` | 스태퍼드셔 불 테리어 | `DOG_STAFFORDSHIRE_BULL_TERRIER` | Staffordshire Bull Terrier |
| 개 | `DOG_THAI_RIDGEBACK` | 타이 리지벡 독 | `DOG_THAI_RIDGEBACK` | Thai Ridgeback; Thai Ridgeback Dog |
| 개 | `DOG_TIBETAN_MASTIFF` | 티베탄 마스티프 | `DOG_TIBETAN_MASTIFF` | Tibetan Mastiff |
| 개 | `DOG_TOSA` | 도사 | `DOG_TOSA` | Tosa; Tosa Ken |
| 개 | `DOG_TOY_MANCHESTER_TERRIER` | 토이 맨체스터 테리어 | `DOG_MANCHESTER_TERRIER` | toy manchester terrier |
| 개 | `DOG_VIZSLA` | 비즐라 | `DOG_VIZSLA` | Vizsla; Hungarian Vizsla |
| 개 | `DOG_WEIMARANER` | 와이마라너 | `DOG_WEIMARANER` | Weimaraner |
| 개 | `DOG_WELSH_CORGI_CARDIGAN` | 웰시 코기 카디건 | `DOG_WELSH_CORGI_CARDIGAN` | Cardigan Welsh Corgi |
| 개 | `DOG_WELSH_CORGI_PEMBROKE` | 웰시 코기 펨브로크 | `DOG_WELSH_CORGI_PEMBROKE` | Pembroke Welsh Corgi |
| 개 | `DOG_WELSH_SPRINGER_SPANIEL` | 웰시 스프링어 스패니얼 | `DOG_WELSH_SPRINGER_SPANIEL` | Welsh Springer Spaniel |
| 개 | `DOG_WELSH_TERRIER` | 웰시 테리어 | `DOG_WELSH_TERRIER` | Welsh Terrier |
| 개 | `DOG_WEST_HIGHLAND_WHITE_TERRIER` | 웨스트하이랜드화이트테리어 | `DOG_WEST_HIGHLAND_WHITE_TERRIER` | West Highland White Terrier |
| 개 | `DOG_WEST_SIBERIAN_LAIKA` | 웨스트 시베리언 라이카 | `DOG_WEST_SIBERIAN_LAIKA` | West Siberian Laika |
| 개 | `DOG_WHIPPET` | 휘펫 | `DOG_WHIPPET` | Whippet |
| 개 | `DOG_WHITE_SWISS_SHEPHERD` | 화이트 스위스 세퍼드 | `DOG_WHITE_SWISS_SHEPHERD` | White Swiss Shepherd Dog |
| 개 | `DOG_YAKUTIAN_LAIKA` | 유쿠시안 라이카 | `DOG_YAKUTIAN_LAIKA` | Yakutian Laika |
| 개 | `DOG_YORKSHIRE_TERRIER` | 요크셔 테리어 | `DOG_YORKSHIRE_TERRIER` | Yorkshire Terrier |

## 6. 보호소 빈도 (그룹 점수에 더하는 값)

- `breed_prior.json` 버전 `2026-11-01.1`, 공공 테이블 1234행, 만든 때 2026-10-31T19:41:50Z
- 더하는 값 = 1.0 × log((행 수 + 1.0) / (축종 합 + 1.0 × AI 추천 그룹 수))

| 축종 | 검색 그룹 | 행 수 | 더하는 값 |
|---|---|---|---|
| 개 | `DOG_MIXED` | 629 | -0.42 |
| 개 | `DOG_POODLE` | 41 | -3.13 |
| 개 | `DOG_MALTESE` | 27 | -3.53 |
| 개 | `DOG_POMERANIAN` | 19 | -3.87 |
| 개 | `DOG_BICHON_FRISE` | 10 | -4.47 |
| 개 | `DOG_SHIH_TZU` | 8 | -4.67 |
| 개 | `DOG_CHIHUAHUA` | 6 | -4.92 |
| 개 | `DOG_FRENCH_BULLDOG` | 6 | -4.92 |
| 개 | `DOG_BORDER_COLLIE` | 6 | -4.92 |
| 개 | `DOG_JINDO` | 6 | -4.92 |
| 개 | `DOG_JAPANESE_SPITZ` | 5 | -5.07 |
| 개 | `DOG_LABRADOR_RETRIEVER` | 5 | -5.07 |
| 개 | `DOG_MINIATURE_SCHNAUZER` | 4 | -5.25 |
| 개 | `DOG_WELSH_CORGI_PEMBROKE` | 4 | -5.25 |
| 개 | `DOG_YORKSHIRE_TERRIER` | 4 | -5.25 |
| 개 | `DOG_DACHSHUND` | 4 | -5.25 |
| 개 | `DOG_GOLDEN_RETRIEVER` | 3 | -5.48 |
| 개 | `DOG_SAMOYED` | 3 | -5.48 |
| 개 | `DOG_SIBERIAN_HUSKY` | 2 | -5.77 |
| 개 | `DOG_PEKINGESE` | 1 | -6.17 |
| 개 | `DOG_AMERICAN_COCKER_SPANIEL` | 1 | -6.17 |
| 개 | `DOG_CAVALIER_KING_CHARLES_SPANIEL` | 1 | -6.17 |
| 개 | `DOG_MINIATURE_PINSCHER` | 1 | -6.17 |
| 개 | `DOG_BELGIAN_GROENENDAEL` | 1 | -6.17 |
| 개 | `DOG_ENGLISH_POINTER` | 1 | -6.17 |
| 개 | `DOG_PUG` | 1 | -6.17 |
| 개 | `DOG_DOBERMANN` | 1 | -6.17 |
| 개 | `DOG_WELSH_CORGI_CARDIGAN` | 1 | -6.17 |
| 개 | `DOG_JACK_RUSSELL_TERRIER` | 1 | -6.17 |
| 개 | 나머지 126개 그룹 | 0 | -6.86 |
| 고양이 | `CAT_KOREAN_DSH` | 357 | -0.19 |
| 고양이 | `CAT_MIXED` | 28 | -2.71 |
| 고양이 | `CAT_RUSSIAN_BLUE` | 3 | -4.69 |
| 고양이 | `CAT_SCOTTISH_FOLD` | 3 | -4.69 |
| 고양이 | `CAT_PERSIAN` | 2 | -4.98 |
| 고양이 | `CAT_TURKISH_ANGORA` | 2 | -4.98 |
| 고양이 | `CAT_NORWEGIAN_FOREST` | 2 | -4.98 |
| 고양이 | `CAT_AMERICAN_SHORTHAIR` | 2 | -4.98 |
| 고양이 | `CAT_RAGDOLL` | 1 | -5.38 |
| 고양이 | `CAT_SIAMESE` | 1 | -5.38 |
| 고양이 | `CAT_BENGAL` | 1 | -5.38 |
| 고양이 | `CAT_BRITISH` | 1 | -5.38 |
| 고양이 | 나머지 20개 그룹 | 0 | -6.08 |
