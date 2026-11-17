import { useState, useEffect, useRef, useMemo } from "react";
import {
  Routes,
  Route,
  useParams,
  useNavigate,
  useLocation,
} from "react-router-dom"; // React Router DOM 추가
import "./App.css";
import "./DarkMode.css"; // 다크 모드 스타일시트 추가
import ResultView from "./components/ResultView";
import PublicApiResultDetails from "./components/PublicApiResultDetails"; // 상세 정보 컴포넌트 추가
import Pagination from "./components/Pagination"; // Pagination 컴포넌트 import 추가
import Header from "./components/Header"; // Header 컴포넌트 import 추가
import MenuBar from "./components/MenuBar"; // MenuBar 컴포넌트 import 추가
import AnimalRegistrationCard from "./components/AnimalRegistrationCard"; // 동물 등록 카드 컴포넌트 추가
import BreedSelector from "./components/BreedSelector"; // 축종 확인·품종 고르기
import { getModels, searchPublicAnimals, uploadUserImage } from "./api"; // uploadUserImage 추가
import { findAnimalTypeOption } from "./animalTypes";
import useBreedSelection from "./useBreedSelection";
import rawSidoDataFromFile from "./data/sidoCodes.json"; // 시/도 데이터 임포트
import {
  PUBLIC_SORT_FOUND_DATE,
  PUBLIC_SORT_SIMILARITY,
  orderPublicResults,
} from "./foundDate";

// 업로드 응답을 화면이 쓰는 모양으로 바꾼다. sourceFile은 어느 파일의 결과인지 구분하는 데 쓴다.
const buildUploadedImageInfo = (response, sourceFile) => ({
  userImageId: response.user_image_id,
  embedding: response.embedding,
  isDuplicate: response.is_duplicate || false,
  aiPredictedAnimalType: response.ai_predicted_animal_type || null,
  sourceFile,
});

// RPC가 선택한 매칭 이미지(popfile1 또는 popfile2)를 목록 대표 이미지로 사용합니다.
const buildPublicImageUrl = (item) => {
  const matchedImageUrl = item.matched_image_url;
  const fallbackImageUrl = item.popfile1;
  const selectedImageUrl = matchedImageUrl || fallbackImageUrl;

  if (selectedImageUrl) {
    return `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(selectedImageUrl)}`;
  }

  return item.imageUrl || null;
};

// 1234 → "1,234" (브라우저·시험 환경의 지역 설정과 관계없이 같은 글자)
const formatCount = (count) =>
  String(count).replace(/\B(?=(\d{3})+(?!\d))/g, ",");

// 검색 결과 제목. 서버는 한 번에 정해진 수(기본 1,000개)만 보낸다(2026-11-15, 기획 5절 (c)).
// 서버에 남은 행이 있으면(query_info.results_truncated) 전체 개수(results_count)와 지금까지 받은 개수를 함께 보여 준다.
// 마지막 쪽으로 가면 다음 1,000개를 더 받아 뒤에 붙인다(2026-11-17 사용자 결정, 기획 8절).
// 고른 품종이 있으면(breed_priority_applied) 서버 순서는 "추천 순"이다(2026-11-17 사용자 결정, 기획 8.2):
// 고른 품종 묶음(최대 3개)을 먼저 두고 묶음마다 전체를 최근 발견 순으로, 다른 품종은 그 뒤에 닮은 순서로 둔다.
// 고른 품종이 없으면 닮은 순서 그대로다. 문구도 실제 순서대로 쓴다.
// 남은 행이 없거나 query_info가 없으면 예전 글자 그대로다.
export const publicResultsHeading = (receivedCount, queryInfo) => {
  const total = queryInfo ? queryInfo.results_count : undefined;
  if (
    queryInfo &&
    queryInfo.results_truncated === true &&
    Number.isInteger(total) &&
    total > receivedCount
  ) {
    const order = queryInfo.breed_priority_applied
      ? "고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서로"
      : "닮은 순서로";
    return `검색 결과 ${formatCount(total)}개 (${order} 앞 ${formatCount(receivedCount)}개를 보여 드려요. 마지막 쪽에서 더 불러와요)`;
  }
  return `검색 결과 (${receivedCount}개)`;
};

// 공공 검색 결과 정렬 고르기: 정렬 [추천 순 | 최근 발견 순] (2026-11-15 승인 시안, 같은 날 "닮은 순"→"추천 순")
// 추천 순은 서버가 보낸 순서 그대로(위 publicResultsHeading 설명의 순서),
// 최근 발견 순은 지금까지 받은 행 전체(더 불러온 행 포함)를 발견일로 다시 늘어놓는다(서버를 다시 부르지 않는다).
// 내부 값 이름(PUBLIC_SORT_SIMILARITY)은 그대로 둔다.
const PUBLIC_SORT_OPTIONS = [
  { value: PUBLIC_SORT_SIMILARITY, label: "추천 순" },
  { value: PUBLIC_SORT_FOUND_DATE, label: "최근 발견 순" },
];

// "추천 순" 버튼에 마우스를 올리면 나오는 짧은 설명. 서버가 품종 우선을 적용했는지에 따라 다르다.
// 2026-11-17: 고른 품종 묶음 전체가 최근 발견 순이 되어 문구를 바꿨다(기획 8.2).
export const recommendedSortTitle = (breedPriorityApplied) =>
  breedPriorityApplied
    ? "고른 품종·AI 추천 품종은 최근 발견 순, 다른 품종은 닮은 순서"
    : "닮은 순서";

// 더 불러오기에 실패했을 때 쪽 번호 아래에 보이는 글(2026-11-17, 기획 8.2)
const LOAD_MORE_ERROR_MESSAGE = "다음 결과를 불러오지 못했어요.";

// 받은 행에 더 받은 행을 붙인다. 이미 받은 공고번호(desertionno)는 버린다(2026-11-17, 기획 8.2).
// 두 요청 사이에 매일 수집이 돌면 서버 순서가 밀려 같은 행이 다시 올 수 있기 때문이다.
// 공고번호가 없는 행은 비교할 수 없어 그대로 붙인다.
export const appendNewPublicRows = (currentRows, moreRows) => {
  const base = Array.isArray(currentRows) ? currentRows : [];
  const seen = new Set(
    base
      .map((item) => item && item.desertionno)
      .filter((no) => no !== undefined && no !== null),
  );
  const added = [];
  (Array.isArray(moreRows) ? moreRows : []).forEach((item) => {
    const no = item ? item.desertionno : undefined;
    if (no !== undefined && no !== null) {
      if (seen.has(no)) return;
      seen.add(no);
    }
    added.push(item);
  });
  return added.length > 0 ? [...base, ...added] : base;
};

const PublicSortToggle = ({ value, onChange, breedPriorityApplied }) => (
  <div
    className="public-sort-toggle"
    role="group"
    aria-labelledby="public-sort-label"
  >
    <span id="public-sort-label" className="public-sort-label">
      정렬
    </span>
    <div className="public-sort-buttons">
      {PUBLIC_SORT_OPTIONS.map((option) => (
        <button
          key={option.value}
          type="button"
          className="public-sort-button"
          aria-pressed={value === option.value}
          title={
            option.value === PUBLIC_SORT_SIMILARITY
              ? recommendedSortTitle(breedPriorityApplied)
              : undefined
          }
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  </div>
);

// 상세 정보 페이지를 위한 래퍼 컴포넌트
const PublicDetailsWrapper = ({ searchResults, searchMode }) => {
  const { desertionNo } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  // console.log를 추가하여 모든 렌더링 시 최신 location.state 확인
  console.log("[PublicDetailsWrapper] Current location:", location);

  // 추가된 로그: searchResults와 desertionNo 확인
  console.log(
    "[PublicDetailsWrapper] Received searchResults (length):",
    searchResults ? searchResults.length : "searchResults is null or undefined",
  );
  if (searchResults && searchResults.length > 0) {
    console.log(
      "[PublicDetailsWrapper] First 3 items of searchResults:",
      searchResults.slice(0, 3),
    );
  }
  console.log(
    "[PublicDetailsWrapper] desertionNo from URL params:",
    desertionNo,
  );

  const itemData = searchResults?.find(
    (item) => item.desertionno === desertionNo,
  );

  // 추가된 로그: itemData 확인
  console.log("[PublicDetailsWrapper] Found itemData:", itemData);

  const handleBackToList = () => {
    console.log("[PublicDetailsWrapper] handleBackToList called.");
    // 항상 current location에서 최신 state를 직접 가져옴
    const currentState = location.state;
    console.log(
      "[PublicDetailsWrapper] Current location.state (received from ResultItem Link):",
      currentState,
    );

    if (currentState && currentState.from) {
      const pathToGo = currentState.from;
      const scrollPositionToRestore = currentState.scrollPosition;
      console.log(
        `[PublicDetailsWrapper] Navigating to: ${pathToGo}, with state: `,
        { scrollPosition: scrollPositionToRestore },
      );
      navigate(pathToGo, {
        state: { scrollPosition: scrollPositionToRestore },
      });
    } else {
      // 상태 정보가 없으면 홈으로 이동
      console.log(
        "[PublicDetailsWrapper] No location state found, navigating to home.",
      );
      navigate("/");
    }
  };

  // itemData 없는 경우 처리
  if (!itemData) {
    // 초기 로드 시 searchResults가 null일 수 있으므로, 로딩 상태를 명확히 하는 것이 좋습니다.
    if (!searchResults && searchMode === "public") {
      return (
        <div className="loading-container">
          <div className="loading-spinner"></div>
          <p>데이터를 불러오는 중입니다...</p>
        </div>
      );
    }
    return (
      <div className="not-found-container">
        <h2>선택된 동물의 상세 정보를 찾을 수 없습니다.</h2>
        <button onClick={handleBackToList} className="back-button">
          결과 목록으로 돌아가기
        </button>
      </div>
    );
  }

  return (
    <div className="public-details-container">
      <PublicApiResultDetails
        itemData={itemData}
        onBackToList={handleBackToList}
      />
    </div>
  );
};

// 메인 페이지의 스크롤 위치 복원을 맡는 틀.
// 컴포넌트가 App 함수 밖에 있어야 App 상태가 바뀔 때마다 화면 조각이 새로 만들어지지 않는다.
// (예전에는 MainPage를 App 안에서 만들어서, 상태가 바뀔 때마다 등록 카드에 입력한 값이 사라질 수 있었다.)
const MainPageFrame = ({ children }) => {
  const location = useLocation();
  const navigate = useNavigate();
  const scrollRestoredRef = useRef(false);

  useEffect(() => {
    console.log(
      "[MainPage] useEffect for scroll restoration triggered. location.state:",
      location.state,
    );

    // 이미 스크롤을 복원했거나 스크롤 위치가 없으면 처리하지 않음
    if (scrollRestoredRef.current || !location.state?.scrollPosition) {
      scrollRestoredRef.current = false; // 다음 네비게이션을 위해 리셋
      return;
    }

    // 스크롤 위치 복원
    const scrollPosition = location.state.scrollPosition;
    console.log("[MainPage] Restoring scroll to:", scrollPosition);
    window.scrollTo(0, scrollPosition);

    // 복원 완료 후 상태 업데이트
    scrollRestoredRef.current = true;

    // scrollPosition 상태 정보를 제거하기 위해 현재 URL로 히스토리 상태 교체
    console.log("[MainPage] Clearing scrollPosition from location.state.");
    navigate(location.pathname + location.search, {
      replace: true, // 히스토리 스택의 현재 항목을 교체
      state: {}, // 빈 상태로 교체
    });
  }, [location, navigate]);

  // 상세 페이지에서 돌아올 때 스크롤 위치 복원 로직
  useEffect(() => {
    if (location.state && location.state.scrollPosition) {
      // 상태에서 scrollPosition을 읽어 window.scrollTo 호출
      window.scrollTo(0, location.state.scrollPosition);
    } else if (
      scrollRestoredRef.current &&
      (!location.state || !location.state.preventScrollReset)
    ) {
      // 상세 페이지에서 돌아온 경우가 아니고, preventScrollReset 상태가 없을 때만 최상단으로 스크롤
      window.scrollTo(0, 0); // 즉시
    }
  }, [location]); // location 객체 전체를 의존성 배열에 추가

  return children;
};

// 분석이 끝나기 전에 저장을 누르면 보이는 안내. 분석이 끝나면 지운다.
const ANALYZING_SAVE_MESSAGE =
  "사진을 분석하는 중입니다. 잠시 후 다시 저장해 주세요.";
// 이미 등록된 사진을 고르면 보이는 안내(같은 사진은 서버가 기존 행을 돌려준다).
const DUPLICATE_IMAGE_MESSAGE =
  "이미지가 이미 등록되어 있습니다. 기존 이미지 정보를 사용합니다.";

function App() {
  const [primaryFile, setPrimaryFile] = useState(null);
  const [secondaryFile, setSecondaryFile] = useState(null);
  const [primaryPreviewUrl, setPrimaryPreviewUrl] = useState(null);
  const [secondaryPreviewUrl, setSecondaryPreviewUrl] = useState(null);
  const [primaryError, setPrimaryError] = useState(null);
  const [secondaryError, setSecondaryError] = useState(null);
  const [searchResults, setSearchResults] = useState(null);
  const [processingTime, setProcessingTime] = useState(null);
  // 공공 검색 응답의 query_info(전체 개수·잘림 여부). 검색 결과와 같이 지운다.
  const [publicQueryInfo, setPublicQueryInfo] = useState(null);
  // 마지막 쪽에서 더 불러오기(2026-11-17, 기획 8절).
  // - publicSearchParamsRef: 지금 결과를 만든 검색 조건. 더 불러올 때 같은 검색을 그대로 다시 보낸다.
  // - publicSearchGenerationRef: 새 검색·결과 지우기마다 1 늘린다. 더 불러오기 응답이 왔을 때 값이 달라졌으면 버린다.
  // - loadMoreInFlightRef: 요청이 이미 나가 있으면 또 보내지 않는다(빠르게 두 번 눌러도 한 번만).
  const publicSearchParamsRef = useRef(null);
  const publicSearchGenerationRef = useRef(0);
  const loadMoreInFlightRef = useRef(false);
  const [isLoadingMorePublic, setIsLoadingMorePublic] = useState(false);
  // 실패하면 { offset } — "다시 시도"가 같은 offset으로 다시 요청한다.
  const [loadMoreError, setLoadMoreError] = useState(null);
  const [error, setError] = useState(null);
  const [uploadedImageInfo, setUploadedImageInfo] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  // 사진을 고르면 바로 올려서 벡터와 AI 축종을 받아 온다(축종을 확인하려면 먼저 필요하다).
  const [isAnalyzingImage, setIsAnalyzingImage] = useState(false);
  const [analysisError, setAnalysisError] = useState(null);
  const analysisRequestRef = useRef(0);

  // 새로운 상태 변수 추가
  const [isPublicSearchLoading, setIsPublicSearchLoading] = useState(false);
  const [publicSearchError, setPublicSearchError] = useState(null);
  const [matchThreshold, setMatchThreshold] = useState(0.1);
  const [matchThresholdInput, setMatchThresholdInput] = useState("0.1");
  const [searchMode, setSearchMode] = useState("public");
  const [selectedSido, setSelectedSido] = useState("");
  const [sidoList, setSidoList] = useState([]);
  // 사용자가 확인한 축종·품종 (사진이 바뀌면 지워진다)
  const breedSelection = useBreedSelection(
    uploadedImageInfo ? uploadedImageInfo.userImageId : null,
  );
  const [isDarkMode, setIsDarkMode] = useState(
    window.matchMedia &&
      window.matchMedia("(prefers-color-scheme: dark)").matches,
  );
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [currentPage, setCurrentPage] = useState(1);
  // 공공 검색 결과 정렬. 새 검색을 시작하거나 결과를 지우면 추천 순으로 돌아간다.
  const [publicSortOrder, setPublicSortOrder] = useState(
    PUBLIC_SORT_SIMILARITY,
  );
  const resultsContainerRef = useRef(null);

  // 실종 동물 등록 카드 확장 상태 추가
  const [isRegistrationCardExpanded, setIsRegistrationCardExpanded] =
    useState(true); // 기본값은 펼쳐진 상태로 설정

  // 성공/에러 메시지 상태 추가 (동물 등록용)
  const [successMessage, setSuccessMessage] = useState("");
  const [errorMessage, setErrorMessage] = useState("");

  // 확인한 축종·품종이나 사진이 바뀌면 이전 검색 결과는 지금 조건과 맞지 않으므로 지운다.
  // (검색 버튼 아래 "검색 조건" 줄은 지금 조건을 보여 주는데 결과가 이전 것이면 어긋나 보인다.
  //  품종은 결과 순서를 정하므로 품종이 바뀌어도 이전 결과는 맞지 않는다.)
  const confirmedImageId = uploadedImageInfo
    ? uploadedImageInfo.userImageId
    : null;
  const confirmedBreedCode = breedSelection.breed
    ? breedSelection.breed.breed_code
    : null;
  useEffect(() => {
    // 나가 있는 더 불러오기 응답은 지운 결과의 것이므로 버린다.
    publicSearchGenerationRef.current += 1;
    publicSearchParamsRef.current = null;
    loadMoreInFlightRef.current = false;
    setIsLoadingMorePublic(false);
    setLoadMoreError(null);
    setSearchResults(null);
    setPublicQueryInfo(null);
    setPublicSearchError(null);
    setProcessingTime(null);
    setCurrentPage(1);
    setPublicSortOrder(PUBLIC_SORT_SIMILARITY);
  }, [breedSelection.animalType, confirmedBreedCode, confirmedImageId]);

  const itemsPerPage = 20;

  // 화면에 늘어놓을 결과. 공공 검색만 고른 정렬을 따르고, 그 밖의 결과는 받은 순서 그대로다.
  // (상세 화면은 desertionno로 찾으므로 원래 searchResults를 그대로 쓴다.)
  const displayedResults = useMemo(
    () =>
      searchMode === "public"
        ? orderPublicResults(searchResults, publicSortOrder)
        : searchResults,
    [searchResults, searchMode, publicSortOrder],
  );

  // 정렬을 바꾸면 첫 페이지부터 본다. 같은 쪽을 다시 누르면 아무것도 바꾸지 않는다.
  const handlePublicSortChange = (nextOrder) => {
    if (nextOrder === publicSortOrder) return;
    setPublicSortOrder(nextOrder);
    setCurrentPage(1);
  };

  const handleToggleMobileMenu = () => {
    setIsMobileMenuOpen((isOpen) => !isOpen);
  };

  const handleCloseMobileMenu = () => {
    setIsMobileMenuOpen(false);
  };

  useEffect(() => {
    if (!isMobileMenuOpen) {
      return undefined;
    }

    const previousBodyOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const handleKeyDown = (event) => {
      if (event.key === "Escape") {
        setIsMobileMenuOpen(false);
      }
    };

    const handleResize = () => {
      if (window.innerWidth >= 768) {
        setIsMobileMenuOpen(false);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    window.addEventListener("resize", handleResize);

    return () => {
      document.body.style.overflow = previousBodyOverflow;
      document.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("resize", handleResize);
    };
  }, [isMobileMenuOpen]);

  // 서버에서 offset번째부터 다음 묶음을 받아 지금 결과 뒤에 붙인다(2026-11-17, 기획 8절).
  // 같은 검색 조건(publicSearchParamsRef)을 그대로 보내고, 보는 쪽 번호는 그대로 둔다(쪽 수만 는다).
  // 응답이 오기 전에 새 검색을 했거나 결과가 지워졌으면(세대 값이 달라짐) 응답을 버린다.
  // pageToken(2026-11-18): 직전 응답의 query_info.page_token. 서버가 기억해 둔 결과에서 바로 잘라 준다.
  const loadMorePublicResults = async (offset, pageToken) => {
    const params = publicSearchParamsRef.current;
    if (!params || loadMoreInFlightRef.current) return;
    if (!Number.isInteger(offset) || offset <= 0) return;
    const generation = publicSearchGenerationRef.current;
    loadMoreInFlightRef.current = true;
    setIsLoadingMorePublic(true);
    setLoadMoreError(null);
    try {
      const rawResults = await searchPublicAnimals(
        params.embedding,
        params.sido,
        params.threshold,
        params.animalType,
        params.breedCodes,
        offset,
        pageToken,
      );
      if (generation !== publicSearchGenerationRef.current) return;
      if (!rawResults || !Array.isArray(rawResults.results)) {
        throw new Error("invalid load-more response");
      }
      const moreResults = rawResults.results.map((item) => ({
        ...item,
        imageUrl: buildPublicImageUrl(item),
      }));
      setSearchResults((previous) => appendNewPublicRows(previous, moreResults));
      // next_offset이 다음 시작 번호로 바뀐다. 남은 행이 없으면 null이 되어 더 부르지 않는다.
      setPublicQueryInfo(rawResults.query_info || null);
    } catch (err) {
      console.error("공공 DB 검색 더 불러오기 실패:", err);
      if (generation !== publicSearchGenerationRef.current) return;
      setLoadMoreError({ offset, pageToken });
    } finally {
      if (generation === publicSearchGenerationRef.current) {
        loadMoreInFlightRef.current = false;
        setIsLoadingMorePublic(false);
      }
    }
  };

  // 페이지 변경 핸들러 함수
  // 마지막 쪽으로 가면(쪽 번호·"마지막"·"다음" 모두 여기를 지난다) 서버에 남은 행이 있을 때 다음 묶음을 부른다.
  // 쪽은 바로 옮기고, 받아 오는 일은 뒤에서 한다(2026-11-17, 기획 8.2).
  const handlePageChange = (pageNumber) => {
    const loadedPages = Array.isArray(searchResults)
      ? Math.ceil(searchResults.length / itemsPerPage)
      : 0;
    const nextOffset = publicQueryInfo ? publicQueryInfo.next_offset : null;
    if (
      searchMode === "public" &&
      loadedPages > 0 &&
      pageNumber === loadedPages &&
      Number.isInteger(nextOffset) &&
      !loadMoreInFlightRef.current
    ) {
      loadMorePublicResults(nextOffset, publicQueryInfo.page_token);
    }
    setCurrentPage(pageNumber);
    // 페이지 변경 시 검색 결과 섹션으로 스크롤 (애니메이션 제거)
    if (resultsContainerRef.current) {
      resultsContainerRef.current.scrollIntoView({ behavior: "instant" }); // behavior를 'instant'로 변경
    }
  };

  // primary 파일 미리보기 Object URL 관리
  useEffect(() => {
    if (!primaryFile) {
      setPrimaryPreviewUrl(null);
      return;
    }

    const objectUrl = URL.createObjectURL(primaryFile);
    setPrimaryPreviewUrl(objectUrl);
    console.info("[ImageUpload] role=primary preview=created");

    return () => URL.revokeObjectURL(objectUrl);
  }, [primaryFile]);

  // secondary 파일 미리보기 Object URL 관리
  useEffect(() => {
    if (!secondaryFile) {
      setSecondaryPreviewUrl(null);
      return;
    }

    const objectUrl = URL.createObjectURL(secondaryFile);
    setSecondaryPreviewUrl(objectUrl);
    console.info("[ImageUpload] role=secondary preview=created");

    return () => URL.revokeObjectURL(objectUrl);
  }, [secondaryFile]);

  // 진행 중인 사진 분석 결과를 버리고 분석 상태를 지운다.
  const cancelImageAnalysis = () => {
    analysisRequestRef.current += 1;
    setIsAnalyzingImage(false);
    setAnalysisError(null);
  };

  // 첫 번째 사진을 서버에 올려 벡터(검색용)와 AI 축종(축종 확인용)을 받아 온다.
  // 같은 사진은 서버가 기존 행을 돌려준다(SHA-256). 응답이 늦게 와도 지금 사진의 것이 아니면 버린다.
  const analyzePrimaryImage = async (file) => {
    const requestId = ++analysisRequestRef.current;
    setIsAnalyzingImage(true);
    setAnalysisError(null);
    try {
      const response = await uploadUserImage(file);
      if (requestId !== analysisRequestRef.current) return;
      if (
        !response ||
        !response.user_image_id ||
        !Array.isArray(response.embedding)
      ) {
        throw new Error("invalid upload response");
      }
      setUploadedImageInfo(buildUploadedImageInfo(response, file));
      // 이미 등록된 사진이면 알린다. 저장하면 그 기존 정보에 이어서 쓰이기 때문이다.
      if (response.is_duplicate) {
        setSuccessMessage(DUPLICATE_IMAGE_MESSAGE);
      }
    } catch (err) {
      console.error("사진 분석(업로드) 실패:", err);
      if (requestId !== analysisRequestRef.current) return;
      const serverMessage = err?.response?.data?.error;
      setAnalysisError(
        err?.response?.status === 400 && serverMessage
          ? serverMessage
          : "사진을 분석하지 못했어요.",
      );
    } finally {
      if (requestId === analysisRequestRef.current) {
        setIsAnalyzingImage(false);
        // 분석이 끝났으니 "분석하는 중" 저장 안내는 더 이상 맞지 않는다.
        setErrorMessage((previous) =>
          previous === ANALYZING_SAVE_MESSAGE ? "" : previous,
        );
      }
    }
  };

  const handlePrimarySelected = (file, validationError = null) => {
    if (file) {
      setPrimaryFile(file);
      setPrimaryError(validationError);
      setSecondaryError(null);
      setUploadedImageInfo(null);
      setError(null);
      // 이전 사진에 대한 저장 결과·안내는 새 사진과 관계없다.
      setSuccessMessage("");
      setErrorMessage("");
      analyzePrimaryImage(file);
      return;
    }

    if (validationError) {
      setPrimaryError(validationError);
      return;
    }

    setPrimaryFile(null);
    setPrimaryError(null);
    setUploadedImageInfo(null);
  };

  const handleSecondarySelected = (file, validationError = null) => {
    if (file) {
      setSecondaryFile(file);
      setSecondaryError(validationError);
      return;
    }

    if (validationError) {
      setSecondaryError(validationError);
      return;
    }

    setSecondaryFile(null);
    setSecondaryError(null);
  };

  const handlePrimaryDelete = () => {
    cancelImageAnalysis();
    setPrimaryFile(null);
    setPrimaryError(null);
    setUploadedImageInfo(null);
    setSuccessMessage("");
    setErrorMessage("");
  };

  const handleSecondaryDelete = () => {
    setSecondaryFile(null);
    setSecondaryError(null);
  };

  // 서버 상태 및 모델 정보 로드
  useEffect(() => {
    const initializeApp = async () => {
      try {
        // 사용 가능한 모델 목록 로드
        const modelsData = await getModels();
        // modelsData와 그 안의 속성들이 존재하는지 확인
        if (
          modelsData &&
          modelsData.models &&
          Array.isArray(modelsData.models) &&
          modelsData.default
        ) {
          // Removed: setModels(modelsData.models);
          // Removed: setSelectedModel(modelsData.default);
        } else {
          console.error(
            "Invalid or incomplete models data received:",
            modelsData,
          );
          // Removed: setModels([]); // 기본값으로 빈 배열 설정
          // Removed: setSelectedModel(null); // 기본값으로 null 설정
          // 사용자에게 알릴 수 있는 에러 상태 설정도 고려
          setError("모델 정보를 불러오는 데 실패했습니다.");
        }
      } catch (err) {
        console.error("서버 연결 중 오류 발생:", err);
        setError("서버에 연결할 수 없습니다. 서버가 실행 중인지 확인하세요.");
      }
    };

    initializeApp();
  }, []);

  // 시/도 목록 데이터 로드 및 가공 (컴포넌트 마운트 시 1회 실행)
  useEffect(() => {
    // .cursor/시도 조회 실제 값.json 내용을 기반으로 sidoList 구성
    // 실제 프로덕션에서는 API 호출 또는 정적 파일 로드를 통해 가져옵니다.
    const processedSidoList = rawSidoDataFromFile.response.body.items.item.map(
      (sido) => ({
        value: sido.orgCd,
        label: sido.orgdownNm,
      }),
    );
    setSidoList([{ value: "", label: "전체" }, ...processedSidoList]);
  }, []);

  // 다크 모드 감지
  useEffect(() => {
    const darkModeMediaQuery = window.matchMedia(
      "(prefers-color-scheme: dark)",
    );
    const handleChange = (e) => {
      setIsDarkMode(e.matches);
    };

    // 현대 브라우저용 이벤트 리스너
    if (darkModeMediaQuery.addEventListener) {
      darkModeMediaQuery.addEventListener("change", handleChange);
    } else {
      // 이전 브라우저용 이벤트 리스너 (Safari 13.0 이전)
      darkModeMediaQuery.addListener(handleChange);
    }

    return () => {
      // 이벤트 리스너 정리
      if (darkModeMediaQuery.removeEventListener) {
        darkModeMediaQuery.removeEventListener("change", handleChange);
      } else {
        darkModeMediaQuery.removeListener(handleChange);
      }
    };
  }, []);

  // 공공 API 동물 검색 수행
  const handlePublicSearch = async () => {
    // 이미지 업로드를 통한 임베딩 정보가 있는지 확인
    if (!uploadedImageInfo || !uploadedImageInfo.embedding) {
      setPublicSearchError("검색을 위해 먼저 이미지를 업로드해주세요.");
      return;
    }

    // 축종을 확인하기 전에는 검색하지 않는다(버튼도 막혀 있다).
    const animalTypeOption = findAnimalTypeOption(breedSelection.animalType);
    if (!animalTypeOption) {
      setPublicSearchError("축종을 먼저 확인해 주세요.");
      return;
    }

    setIsPublicSearchLoading(true); // 공공 API 검색 로딩 시작
    setError(null); // 기존 에러 초기화
    setPublicSearchError(null); // 공공 API 검색 에러 초기화
    setSearchResults([]); // 검색 시작 시 결과 초기화
    setPublicQueryInfo(null);
    setSearchMode("public"); // 검색 모드 설정
    setCurrentPage(1); // 검색 시 첫 페이지로 리셋
    setPublicSortOrder(PUBLIC_SORT_SIMILARITY); // 새 검색은 추천 순부터

    // 새 검색: 나가 있는 더 불러오기 응답은 버리고, 이 검색 조건을 기억해 더 불러올 때 그대로 쓴다(2026-11-17).
    // 고른 품종이 있으면 [고른 품종, AI 후보…]로 결과 순서를 정한다. 없으면 빈 목록(축종 전체를 유사도순으로).
    // 공공 검색의 축종 필터는 upkindnm('개'·'고양이'·'기타')으로 거른다.
    const generation = ++publicSearchGenerationRef.current;
    loadMoreInFlightRef.current = false;
    setIsLoadingMorePublic(false);
    setLoadMoreError(null);
    const searchParams = {
      embedding: uploadedImageInfo.embedding,
      sido: selectedSido,
      threshold: matchThreshold,
      animalType: animalTypeOption.upkindnm,
      breedCodes: breedSelection.priorityBreedCodes,
    };
    publicSearchParamsRef.current = searchParams;

    try {
      console.log("공공 DB 검색 호출:", {
        sido: selectedSido,
        animal_type: animalTypeOption.upkindnm,
        threshold: matchThreshold,
        // 임베딩 데이터는 너무 길 수 있으므로 직접 로깅하지 않음
      });
      // uploadedImageInfo 객체 전체가 아닌 .embedding 필드만 전달. 첫 요청은 offset을 보내지 않는다(0).
      const rawResults = await searchPublicAnimals(
        searchParams.embedding,
        searchParams.sido,
        searchParams.threshold,
        searchParams.animalType,
        searchParams.breedCodes,
      );
      console.log("Raw public API search results from backend:", rawResults); // 백엔드 원본 결과 로깅 추가
      // 기다리는 동안 결과가 지워졌으면(사진·축종·품종이 바뀜, 초기화) 이 응답은 지금 조건과 맞지 않아 버린다.
      // 그렇지 않으면 기억한 검색 조건이 지워진 채 결과만 보여 더 불러오기가 멈춘다(2026-11-17).
      if (generation !== publicSearchGenerationRef.current) return;

      if (
        rawResults &&
        rawResults.results &&
        Array.isArray(rawResults.results)
      ) {
        const processedResults = rawResults.results.map((item) => ({
          ...item,
          imageUrl: buildPublicImageUrl(item),
        }));
        setSearchResults(processedResults);
        setPublicQueryInfo(rawResults.query_info || null);
        setProcessingTime(rawResults.query_info?.processing_time_ms || 0); // 백엔드 응답 구조 변경에 맞춤
      } else if (rawResults && Array.isArray(rawResults)) {
        // 백엔드가 results 키 없이 배열만 반환하는 경우
        const processedResults = rawResults.map((item) => ({
          ...item,
          imageUrl: buildPublicImageUrl(item),
        }));
        setSearchResults(processedResults);
        // 이 경우 processingTime을 설정할 방법이 명확하지 않으므로, 필요하다면 백엔드 응답 구조를 일관되게 변경하는 것이 좋습니다.
      } else {
        setSearchResults([]); // 결과가 없거나 형식 오류 시 빈 배열
        console.warn("공공 DB 검색 결과 형식이 예상과 다릅니다:", rawResults);
      }
    } catch (err) {
      console.error("공공 DB 검색 중 오류 발생:", err);
      if (generation !== publicSearchGenerationRef.current) return;
      let errorMessage = "공공 DB 검색 중 오류가 발생했습니다.";
      if (err.response && err.response.data && err.response.data.error) {
        errorMessage = err.response.data.error;
      } else if (err.message) {
        errorMessage = err.message;
      }
      setPublicSearchError(errorMessage);
      setSearchResults([]); // 에러 발생 시 빈 배열
    } finally {
      setIsPublicSearchLoading(false);
    }
  };

  // 동물 데이터 저장 핸들러 (단계 6.2)
  const handleSaveAnimalData = async (animalData, newImageFile) => {
    console.log("[App.js] handleSaveAnimalData 호출됨");
    console.log(
      "[App.js] AnimalRegistrationCard로부터 받은 animalData:",
      animalData,
    );
    console.log(
      "[App.js] AnimalRegistrationCard로부터 받은 newImageFile:",
      newImageFile,
    );

    // 사진을 고르면서 시작한 분석이 끝나기 전에 저장하면 확인한 축종·품종이 사라질 수 있어 기다리게 한다.
    if (isAnalyzingImage) {
      setSuccessMessage("");
      setErrorMessage(ANALYZING_SAVE_MESSAGE);
      return;
    }

    setIsUploading(true);
    setSuccessMessage("");
    setErrorMessage("");

    let currentImageInfo = uploadedImageInfo; // 기존 업로드된 이미지 정보
    // let imageFileToUpload = newImageFile; // 새로 선택된 파일, 없으면 null // App.js 에서 직접 사용하지 않음

    try {
      // 1. 이미지 처리: 새 이미지가 있거나, 기존 이미지가 없는 경우에만 업로드 시도
      // AnimalRegistrationCard에서 onImageSelected를 통해 selectedImage가 이미 업데이트 되었어야 함.
      // newImageFile은 selectedImage와 동일한 파일을 참조할 것으로 예상.
      // 사진을 고를 때 이미 올렸다면(같은 파일) 다시 올리지 않고 그 결과를 쓴다.
      const alreadyUploaded =
        newImageFile &&
        currentImageInfo &&
        currentImageInfo.userImageId &&
        currentImageInfo.sourceFile === newImageFile;
      if (newImageFile && !alreadyUploaded) {
        // AnimalRegistrationCard에서 새 이미지를 전달한 경우
        console.log(
          "[App.js] 새 이미지 파일이 제공되어 업로드를 시도합니다.",
          newImageFile.name,
        );
        const uploadResponse = await uploadUserImage(newImageFile); // api.js의 uploadUserImage 사용
        if (uploadResponse && uploadResponse.user_image_id) {
          currentImageInfo = buildUploadedImageInfo(
            uploadResponse,
            newImageFile,
          );
          setUploadedImageInfo(currentImageInfo); // 새로 업로드된 이미지 정보로 상태 업데이트
          console.log("[App.js] 새 이미지 업로드/확인 성공:", currentImageInfo);
          // 중복 이미지인 경우 메시지를 successMessage에 설정할 수 있음
          if (currentImageInfo.isDuplicate) {
            setSuccessMessage(DUPLICATE_IMAGE_MESSAGE);
          }
        } else {
          throw new Error(
            uploadResponse.error ||
              "이미지 업로드 후 유효한 응답을 받지 못했습니다.",
          );
        }
      } else if (currentImageInfo && currentImageInfo.userImageId) {
        console.log(
          "[App.js] 새 이미지 파일은 없으나, 기존에 업로드된 이미지 정보를 사용합니다.",
          currentImageInfo.userImageId,
        );
      } else {
        console.error(
          "[App.js] 저장할 이미지 정보가 없습니다. (새 파일도, 기존 업로드 정보도 없음)",
        );
        throw new Error(
          "동물 사진이 선택되지 않았습니다. 이미지를 먼저 선택/업로드해주세요.",
        );
      }

      // 2. 메타데이터 저장 (이미지 ID와 함께)
      if (!currentImageInfo || !currentImageInfo.userImageId) {
        throw new Error("메타데이터를 저장하기 위한 이미지 ID가 없습니다.");
      }

      // 검색 옵션에서 확인한 축종·품종을 함께 저장한다(확인하지 않았으면 빈 값/null).
      const confirmedAnimalType = findAnimalTypeOption(
        breedSelection.animalType,
      );
      const confirmedBreed = breedSelection.breed;
      const payload = {
        ...animalData, // AnimalRegistrationCard에서 받은 모든 동물 정보
        upkindnm: confirmedAnimalType ? confirmedAnimalType.upkindnm : "",
        upkindcd: confirmedAnimalType ? confirmedAnimalType.upkindcd : "",
        kindnm: confirmedBreed ? confirmedBreed.name_ko : "",
        user_confirmed_breed_code: confirmedBreed
          ? confirmedBreed.breed_code
          : null,
        user_image_id: currentImageInfo.userImageId, // 이미지 ID 추가
      };

      console.log(
        "[App.js] 백엔드 /api/save_animal_metadata 로 전송할 최종 payload:",
        payload,
      );

      // api.js에 saveAnimalMetadata 함수가 정의되어 있다고 가정.
      // 정의되어 있지 않다면 아래 fetch 로직을 직접 사용하거나 api.js에 추가 필요.
      // const metadataResponse = await saveAnimalMetadata(payload);

      // 직접 fetch 호출 예시 (api.js에 함수가 없다면 사용)
      const backendUrl = process.env.REACT_APP_BACKEND_URL; // 여기서 직접 사용
      if (!backendUrl) {
        console.error(
          "CRITICAL: REACT_APP_BACKEND_URL is not set! Please check your .env file and restart the server.",
        );
        throw new Error("백엔드 URL이 설정되지 않았습니다.");
      }
      console.log("Using backend URL for save_animal_metadata:", backendUrl);

      // fetch API를 사용하여 백엔드에 POST 요청
      const response = await fetch(`${backendUrl}/api/save_animal_metadata`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "ngrok-skip-browser-warning": "true", // Cloudflare Tunnel을 위한 헤더
        },
        body: JSON.stringify(payload),
      });

      const responseData = await response.json();

      if (!response.ok) {
        // HTTP 상태 코드가 2xx가 아닐 경우 에러 처리
        console.error("Supabase 저장 실패 (API 응답 에러):", responseData);
        throw new Error(responseData.error || "데이터 저장 실패");
      }

      // 성공 메시지 설정
      setSuccessMessage("데이터가 성공적으로 저장되었습니다!");
      console.log("데이터 저장 성공:", responseData);
      // 성공 시 입력 필드 초기화 (필요하다면)
      // setSelectedImage(null);
      // setSelectedSido('');
      // setTextInput('');
    } catch (err) {
      console.error("데이터 저장 중 오류 발생:", err);
      setError(err.message || "데이터 저장 중 알 수 없는 오류가 발생했습니다.");
    } finally {
      setIsUploading(false);
    }
  };

  // 검색 초기화
  const handleReset = () => {
    cancelImageAnalysis();
    setPrimaryFile(null);
    setSecondaryFile(null);
    setPrimaryPreviewUrl(null);
    setSecondaryPreviewUrl(null);
    setPrimaryError(null);
    setSecondaryError(null);
    setUploadedImageInfo(null); // 업로드된 이미지 정보 초기화
    // 나가 있는 검색·더 불러오기 응답은 버린다(2026-11-17).
    publicSearchGenerationRef.current += 1;
    publicSearchParamsRef.current = null;
    loadMoreInFlightRef.current = false;
    setIsLoadingMorePublic(false);
    setLoadMoreError(null);
    setSearchResults(null);
    setPublicQueryInfo(null);
    setProcessingTime(null);
    setError(null);
    setPublicSearchError(null);
    setMatchThreshold(0.1);
    setMatchThresholdInput("0.1");
    setSelectedSido("");
    // 확인한 축종·품종은 uploadedImageInfo가 비면서 useBreedSelection이 함께 지운다.
    setCurrentPage(1);
    setPublicSortOrder(PUBLIC_SORT_SIMILARITY);
  };

  // OpenCV 앱으로 이동
  /* // Removed
  const handleGotoOpenCV = () => {
    window.open('http://localhost:5001', '_blank');
  };
  */

  const handleMatchThresholdChange = (e) => {
    const { value } = e.target;
    setMatchThresholdInput(value);

    if (value === "") {
      return; // 사용자가 입력을 지울 수 있도록 허용
    }

    const numericValue = Number(value);
    if (
      !Number.isNaN(numericValue) &&
      numericValue >= 0.0 &&
      numericValue <= 1.0
    ) {
      setMatchThreshold(numericValue);
    }
  };

  const validateAndSetThreshold = (e) => {
    const numericValue = Number(e.target.value);
    if (
      e.target.value !== "" &&
      !Number.isNaN(numericValue) &&
      numericValue >= 0 &&
      numericValue <= 1
    ) {
      setMatchThreshold(numericValue);
      setMatchThresholdInput(String(numericValue));
    } else {
      setMatchThreshold(0.1);
      setMatchThresholdInput("0.1");
    }
  };

  // 실종 동물 등록 카드 확장 상태 토글 함수
  const toggleRegistrationCard = () => {
    setIsRegistrationCardExpanded(!isRegistrationCardExpanded);
  };

  // 메인 페이지 UI를 만드는 함수. 컴포넌트가 아니라 화면 값(JSX)을 돌려주므로 훅을 쓰지 않는다.
  // 스크롤 위치 복원 훅은 App 밖의 MainPageFrame에 있다.
  const renderMainPage = () => {
    // 현재 페이지에 맞는 검색 결과만 필터링 (searchResults가 배열인지 확인)
    const currentItems = Array.isArray(displayedResults)
      ? displayedResults.slice(
          (currentPage - 1) * itemsPerPage,
          currentPage * itemsPerPage,
        )
      : [];
    const totalPages = Array.isArray(searchResults)
      ? Math.ceil(searchResults.length / itemsPerPage)
      : 0;

    // 사용자가 확인한 축종·품종 (등록 카드 표시와 검색 안내에 쓴다)
    const confirmedAnimalType = findAnimalTypeOption(breedSelection.animalType);
    const animalTypeBreedSummary = confirmedAnimalType
      ? [
          confirmedAnimalType.label,
          breedSelection.breed ? breedSelection.breed.name_ko : null,
        ]
          .filter(Boolean)
          .join(" · ")
      : "";

    // 사진 분석 상태: 축종 확인 칩을 눌러도 되는지 정한다.
    const imageState = uploadedImageInfo
      ? "ready"
      : isAnalyzingImage
        ? "analyzing"
        : analysisError
          ? "failed"
          : "none";

    // 검색 버튼 아래 안내 문구
    const selectedSidoLabel =
      sidoList.find((sido) => sido.value === selectedSido)?.label || "전체";
    // 품종 후보가 오기 전에 검색하면 AI 후보가 빠진 채 검색되고, 후보가 도착해도 결과가 다시 정렬되지 않는다.
    // 그래서 후보를 찾는 동안(보통 1초 안팎)은 검색을 막는다. 후보를 못 받으면(실패) 검색은 열린다.
    const isLoadingBreedCandidates = breedSelection.candidateStatus === "loading";
    let searchGuideText;
    if (!uploadedImageInfo) {
      searchGuideText = isAnalyzingImage
        ? "사진을 분석하는 중입니다…"
        : "먼저 위 등록 카드에서 사진을 올려 주세요.";
    } else if (!confirmedAnimalType) {
      searchGuideText = "축종을 먼저 확인해 주세요.";
    } else if (isLoadingBreedCandidates) {
      searchGuideText = "품종 후보를 찾는 중입니다…";
    } else {
      // 고른 품종은 결과 순서에 쓰이므로 조건 줄에 보여 준다(시안대로).
      const breedLabel = breedSelection.breed
        ? ` · 품종: ${breedSelection.breed.name_ko}`
        : "";
      searchGuideText = `검색 조건 — 축종: ${confirmedAnimalType.label}${breedLabel} · 시/도: ${selectedSidoLabel}`;
    }

    return (
      <div className="App-container">
        <div className="site-navigation">
          <Header
            isMobileMenuOpen={isMobileMenuOpen}
            onToggleMenu={handleToggleMobileMenu}
          />
          <MenuBar
            isMobileMenuOpen={isMobileMenuOpen}
            onCloseMenu={handleCloseMobileMenu}
          />
        </div>
        <main className="App-main-content">
          {error && <div className="error-message">{error}</div>}

          {/* 동물 등록 기능 섹션 */}
          <section className="animal-registration-section">
            <AnimalRegistrationCard
              primaryFile={primaryFile}
              secondaryFile={secondaryFile}
              primaryPreviewUrl={primaryPreviewUrl}
              secondaryPreviewUrl={secondaryPreviewUrl}
              primaryError={primaryError}
              secondaryError={secondaryError}
              onPrimarySelected={handlePrimarySelected}
              onSecondarySelected={handleSecondarySelected}
              onPrimaryDelete={handlePrimaryDelete}
              onSecondaryDelete={handleSecondaryDelete}
              isUploading={isUploading}
              uploadedImageInfo={uploadedImageInfo}
              onSaveAnimalData={handleSaveAnimalData}
              isExpanded={isRegistrationCardExpanded}
              toggleExpand={toggleRegistrationCard}
              handleReset={handleReset}
              successMessage={successMessage}
              setSuccessMessage={setSuccessMessage}
              errorMessage={errorMessage}
              setErrorMessage={setErrorMessage}
              animalTypeBreedSummary={animalTypeBreedSummary}
            />
          </section>

          {/* 검색 옵션 섹션 */}
          <section className="search-options-section">
            {/* 기존 ImageUpload 컴포넌트는 AnimalRegistrationCard로 이동했으므로 여기서는 제거하거나 주석 처리 */}
            {/* <ImageUpload onImageSelected={handleImageSelectedForUpload} isLoading={isUploading} initialPreviewUrl={imagePreviewForUpload} /> */}

            <div className="search-controls mx-auto flex max-w-5xl flex-col gap-5 rounded-lg p-4">
              <div className="search-controls-group search-option-row w-full">
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="searchSDate">날짜:</label>
                  <div className="grid w-full gap-2 sm:w-3/4 sm:grid-cols-[1fr_auto_1fr] sm:items-center sm:gap-0">
                    <input
                      type="date"
                      id="searchSDate"
                      name="searchSDate"
                      disabled
                      aria-label="시작일"
                      className="w-full rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
                    />
                    <span
                      aria-hidden="true"
                      className="hidden text-center sm:block"
                    >
                      ~
                    </span>
                    <input
                      type="date"
                      id="searchEDate"
                      name="searchEDate"
                      disabled
                      aria-label="종료일"
                      className="w-full rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
                    />
                  </div>
                </div>
              </div>

              <div className="search-controls-group search-option-row grid w-full gap-5 md:grid-cols-3">
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="sido">시/도 선택:</label>
                  <select
                    id="sido"
                    name="sido"
                    value={selectedSido}
                    onChange={(e) => setSelectedSido(e.target.value)}
                    disabled={isPublicSearchLoading}
                    style={
                      isDarkMode
                        ? {
                            backgroundColor: "#2c2c2c",
                            color: "#e0e0e0",
                            border: "1px solid #444",
                            borderRadius: "4px",
                            padding: "8px 12px",
                          }
                        : {}
                    }
                    className="sido-select search-option-field rounded border px-3 py-2"
                  >
                    {sidoList.map((sido) => (
                      <option
                        key={sido.value}
                        value={sido.value}
                        style={
                          isDarkMode
                            ? {
                                backgroundColor: "#2c2c2c",
                                color: "#e0e0e0",
                              }
                            : {}
                        }
                      >
                        {sido.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="sigungu">시/군/구:</label>
                  <select
                    id="sigungu"
                    name="sigungu"
                    defaultValue=""
                    disabled
                    className="search-option-field rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <option value="">전체</option>
                  </select>
                </div>
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="careCenter">보호센터:</label>
                  <select
                    id="careCenter"
                    name="careCenter"
                    defaultValue=""
                    disabled
                    className="search-option-field rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <option value="">전체</option>
                  </select>
                </div>
              </div>

              <div className="search-controls-group search-option-row grid w-full gap-5 md:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
                <div className="param-input flex flex-col gap-2">
                  <BreedSelector
                    imageState={imageState}
                    analysisError={analysisError}
                    onRetryAnalysis={() => analyzePrimaryImage(primaryFile)}
                    aiAnimalType={
                      uploadedImageInfo
                        ? uploadedImageInfo.aiPredictedAnimalType
                        : null
                    }
                    animalType={breedSelection.animalType}
                    onSelectAnimalType={breedSelection.selectAnimalType}
                    candidates={breedSelection.candidates}
                    candidateStatus={breedSelection.candidateStatus}
                    onRetryCandidates={breedSelection.retryCandidates}
                    breed={breedSelection.breed}
                    onToggleCandidate={breedSelection.toggleCandidate}
                    breedList={breedSelection.breedList}
                    breedListStatus={breedSelection.breedListStatus}
                    onSelectManualBreed={breedSelection.selectManualBreed}
                    onRetryBreedList={breedSelection.retryBreedList}
                    disabled={isPublicSearchLoading}
                    isDarkMode={isDarkMode}
                  />
                </div>
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="sex">성별:</label>
                  <select
                    id="sex"
                    name="sex"
                    defaultValue=""
                    disabled
                    className="search-option-field rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
                  >
                    <option value="">전체</option>
                  </select>
                </div>
              </div>

              {/*
              <div className="search-controls-group search-option-row grid w-full gap-5 md:grid-cols-2">
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="rfid">동물등록번호:</label>
                  <input
                    type="text"
                    id="rfid"
                    name="rfid"
                    disabled
                    placeholder=""
                    className="search-option-field rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
                  />
                </div>
              </div>
              */}

              <div className="search-controls-group search-option-row hidden w-full">
                <div className="param-input flex flex-col gap-2">
                  <label htmlFor="matchThreshold">
                    유사도 임계값 (0.0 ~ 1.0):
                  </label>
                  <input
                    type="number"
                    id="matchThreshold"
                    name="matchThreshold"
                    value={matchThresholdInput}
                    onChange={handleMatchThresholdChange}
                    onBlur={validateAndSetThreshold}
                    step="0.01"
                    min="0.0"
                    max="1.0"
                    disabled={isPublicSearchLoading}
                    className="search-option-field rounded border px-3 py-2"
                  />
                </div>
              </div>
              <div className="flex w-full flex-col items-center gap-2 pt-1">
                <button
                  className="btn-primary search-button w-full max-w-md rounded px-4 py-2"
                  onClick={handlePublicSearch}
                  disabled={
                    isPublicSearchLoading ||
                    !uploadedImageInfo ||
                    !confirmedAnimalType ||
                    isLoadingBreedCandidates
                  }
                  aria-describedby="search-guide-text"
                >
                  공공 DB에서 유기동물 찾기
                </button>
                <p id="search-guide-text" className="search-guide-text">
                  {searchGuideText}
                </p>
              </div>
            </div>

            {/* 검색 결과 섹션 (검색 옵션 하단으로 이동) */}
            {isPublicSearchLoading && (
              <div className="loading-container">
                <div className="loading-spinner"></div>
                <p>검색 중입니다...</p>
              </div>
            )}

            {publicSearchError && (
              <div className="error-message">{publicSearchError}</div>
            )}

            {searchResults && searchResults.length > 0 && (
              <section className="results-section" ref={resultsContainerRef}>
                <div className="results-header">
                  <h3>
                    {publicResultsHeading(searchResults.length, publicQueryInfo)}
                  </h3>
                  {/* {processingTime && <p className="processing-time">처리 시간: {processingTime.toFixed(2)}초</p>} */}
                </div>
                {searchMode === "public" && (
                  <PublicSortToggle
                    value={publicSortOrder}
                    onChange={handlePublicSortChange}
                    breedPriorityApplied={
                      publicQueryInfo?.breed_priority_applied === true
                    }
                  />
                )}
                <ResultView
                  results={currentItems}
                  searchType={searchMode}
                  processingTime={processingTime}
                />
                {totalPages > 1 && (
                  <Pagination
                    currentPage={currentPage}
                    totalPages={totalPages}
                    onPageChange={handlePageChange}
                  />
                )}
                {/* 더 불러오기 상태: 쪽 번호 아래(2026-11-17, 기획 8.2). 실패해도 받은 결과는 그대로 둔다. */}
                {/* 상태 글 칸은 늘 두고 글만 바꾼다. 글과 함께 나타나는 칸은 화면 읽기 프로그램이 읽지 않는 일이 있다. */}
                {searchMode === "public" && (
                  <p className="public-load-more-status" role="status">
                    {isLoadingMorePublic ? "다음 결과를 불러오는 중…" : ""}
                  </p>
                )}
                {/* 마지막 쪽인데 서버에 남은 행이 있고 불러오는 중이 아니면 버튼을 보인다. 받은 묶음이 모두 중복이라
                    쪽이 늘지 않았거나, 쪽 번호가 하나뿐이라 쪽 번호가 숨겨진 때에도 더 불러올 수 있게(2026-11-17 독립 검토). */}
                {searchMode === "public" &&
                  currentPage >= totalPages &&
                  Number.isInteger(publicQueryInfo?.next_offset) &&
                  !isLoadingMorePublic &&
                  !loadMoreError && (
                    <div className="public-load-more-action">
                      <button
                        type="button"
                        className="public-load-more-retry"
                        onClick={() =>
                          loadMorePublicResults(
                            publicQueryInfo.next_offset,
                            publicQueryInfo.page_token,
                          )
                        }
                      >
                        다음 결과 더 불러오기
                      </button>
                    </div>
                  )}
                {searchMode === "public" &&
                  loadMoreError &&
                  !isLoadingMorePublic && (
                    <div className="public-load-more-error" role="alert">
                      <span>{LOAD_MORE_ERROR_MESSAGE}</span>
                      <button
                        type="button"
                        className="public-load-more-retry"
                        onClick={() =>
                          loadMorePublicResults(
                            loadMoreError.offset,
                            loadMoreError.pageToken,
                          )
                        }
                      >
                        다시 시도
                      </button>
                    </div>
                  )}
              </section>
            )}

            {searchResults !== null &&
              searchResults.length === 0 &&
              !isPublicSearchLoading && (
                <section className="results-section no-results">
                  <p>검색 결과가 없습니다.</p>
                </section>
              )}
          </section>
        </main>
      </div>
    );
  };

  return (
    <div className={`app-container ${isDarkMode ? "dark-mode" : ""}`}>
      <Routes>
        <Route
          path="/"
          element={<MainPageFrame>{renderMainPage()}</MainPageFrame>}
        />
        <Route
          path="/public-animal/:desertionNo"
          element={
            <PublicDetailsWrapper
              searchResults={searchResults}
              searchMode={searchMode}
            />
          }
        />
      </Routes>
    </div>
  );
}

export default App;
