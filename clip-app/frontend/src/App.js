import { useState, useEffect, useRef } from 'react';
import { Routes, Route, useParams, useNavigate, useLocation } from 'react-router-dom'; // React Router DOM 추가
import './App.css';
import './DarkMode.css'; // 다크 모드 스타일시트 추가
<<<<<<< HEAD
import ResultView from './components/ResultView';
import PublicApiResultDetails from './components/PublicApiResultDetails'; // 상세 정보 컴포넌트 추가
import Pagination from './components/Pagination'; // Pagination 컴포넌트 import 추가
import Header from './components/Header'; // Header 컴포넌트 import 추가
import MenuBar from './components/MenuBar'; // MenuBar 컴포넌트 import 추가
import AnimalRegistrationCard from './components/AnimalRegistrationCard'; // 동물 등록 카드 컴포넌트 추가
import { getModels, searchPublicAnimals, uploadUserImage } from './api'; // uploadUserImage 추가
=======
import ImageUpload from './components/ImageUpload';
import TextInput from './components/TextInput';
import ResultView from './components/ResultView';
import PublicApiResultDetails from './components/PublicApiResultDetails'; // 상세 정보 컴포넌트 추가
import Pagination from './components/Pagination'; // Pagination 컴포넌트 import 추가
import { checkHealth, getModels, searchWithImageAndText, searchPublicAnimals } from './api';
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
import rawSidoDataFromFile from './data/sidoCodes.json'; // 시/도 데이터 임포트

// 상세 정보 페이지를 위한 래퍼 컴포넌트
const PublicDetailsWrapper = ({ searchResults, searchMode }) => {
  const { desertionNo } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  // console.log를 추가하여 모든 렌더링 시 최신 location.state 확인
  console.log("[PublicDetailsWrapper] Current location:", location);

<<<<<<< HEAD
  // 추가된 로그: searchResults와 desertionNo 확인
  console.log("[PublicDetailsWrapper] Received searchResults (length):", searchResults ? searchResults.length : 'searchResults is null or undefined');
  if (searchResults && searchResults.length > 0) {
    console.log("[PublicDetailsWrapper] First 3 items of searchResults:", searchResults.slice(0, 3));
  }
  console.log("[PublicDetailsWrapper] desertionNo from URL params:", desertionNo);

  const itemData = searchResults?.find(item => item.desertionno === desertionNo);

  // 추가된 로그: itemData 확인
  console.log("[PublicDetailsWrapper] Found itemData:", itemData);

=======
  const itemData = searchResults?.find(item => item.desertionno === desertionNo);

>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  const handleBackToList = () => {
    console.log("[PublicDetailsWrapper] handleBackToList called.");
    // 항상 current location에서 최신 state를 직접 가져옴
    const currentState = location.state;
    console.log("[PublicDetailsWrapper] Current location.state (received from ResultItem Link):", currentState);

    if (currentState && currentState.from) {
      const pathToGo = currentState.from;
      const scrollPositionToRestore = currentState.scrollPosition;
      console.log(`[PublicDetailsWrapper] Navigating to: ${pathToGo}, with state: `, { scrollPosition: scrollPositionToRestore });
      navigate(pathToGo, { 
        state: { scrollPosition: scrollPositionToRestore } 
      });
    } else {
      // 상태 정보가 없으면 홈으로 이동
      console.log("[PublicDetailsWrapper] No location state found, navigating to home.");
      navigate('/');
    }
  };

  // itemData 없는 경우 처리
  if (!itemData) {
    // 초기 로드 시 searchResults가 null일 수 있으므로, 로딩 상태를 명확히 하는 것이 좋습니다.
    if (!searchResults && searchMode === 'public') {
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
        <button onClick={handleBackToList} className="back-button">결과 목록으로 돌아가기</button>
      </div>
    );
  }

  return (
    <div className="public-details-container">
      <PublicApiResultDetails itemData={itemData} onBackToList={handleBackToList} />
    </div>
  );
};

function App() {
  const [selectedImage, setSelectedImage] = useState(null);
  const [imagePreviewForUpload, setImagePreviewForUpload] = useState(null);
<<<<<<< HEAD
  const [searchResults, setSearchResults] = useState(null);
  const [processingTime, setProcessingTime] = useState(null);
  const [error, setError] = useState(null);
  const [uploadedImageInfo, setUploadedImageInfo] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
=======
  const [textInput, setTextInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [serverStatus, setServerStatus] = useState(null);
  const [models, setModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState(null);
  const [searchResults, setSearchResults] = useState(null); // 이제 searchResults는 항상 배열이나 null
  const [processingTime, setProcessingTime] = useState(null);
  const [error, setError] = useState(null);
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

  // 새로운 상태 변수 추가
  const [isPublicSearchLoading, setIsPublicSearchLoading] = useState(false);
  const [publicSearchError, setPublicSearchError] = useState(null);
  const [matchThreshold, setMatchThreshold] = useState(0.1);
<<<<<<< HEAD
  const [searchMode, setSearchMode] = useState('public');
  const [selectedSido, setSelectedSido] = useState('');
  const [sidoList, setSidoList] = useState([]);
  const [animalTypes, setAnimalTypes] = useState([]); // 축종 목록
  const [selectedAnimalType, setSelectedAnimalType] = useState(''); // 선택된 축종, '전체'는 ''
  const [isDarkMode, setIsDarkMode] = useState(
    window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
  );
  const [currentPage, setCurrentPage] = useState(1);
  const resultsContainerRef = useRef(null);

  // 실종 동물 등록 카드 확장 상태 추가
  const [isRegistrationCardExpanded, setIsRegistrationCardExpanded] = useState(true); // 기본값은 펼쳐진 상태로 설정

  // 성공/에러 메시지 상태 추가 (동물 등록용)
  const [successMessage, setSuccessMessage] = useState('');
  const [errorMessage, setErrorMessage] = useState('');

  const itemsPerPage = 10;
=======
  const [searchMode, setSearchMode] = useState('local'); // 기본값 'local' 또는 null
  const [selectedSido, setSelectedSido] = useState(''); // 시/도 선택 상태 추가 (초기값: 전체)
  const [sidoList, setSidoList] = useState([]); // 시/도 목록 상태 추가
  const [isDarkMode, setIsDarkMode] = useState(
    window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
  );
  const [currentPage, setCurrentPage] = useState(1); // 페이지네이션 상태 추가
  const resultsContainerRef = useRef(null); // 검색 결과 컨테이너 참조 추가

  const itemsPerPage = 10; // 페이지당 항목 수
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

  // 페이지 변경 핸들러 함수
  const handlePageChange = (pageNumber) => {
    setCurrentPage(pageNumber);
    // 페이지 변경 시 검색 결과 섹션으로 스크롤 (애니메이션 제거)
    if (resultsContainerRef.current) {
      resultsContainerRef.current.scrollIntoView({ behavior: 'instant' }); // behavior를 'instant'로 변경
    }
  };

  // selectedImage가 변경될 때 imagePreviewForUpload 업데이트
  useEffect(() => {
    if (!selectedImage) {
      setImagePreviewForUpload(null);
      return;
    }

    // File 객체로부터 URL 생성
    const objectUrl = URL.createObjectURL(selectedImage);
    setImagePreviewForUpload(objectUrl);

    // 컴포넌트 언마운트 또는 selectedImage 변경 시 object URL 해제
    return () => URL.revokeObjectURL(objectUrl);
  }, [selectedImage]);

<<<<<<< HEAD
  // 이미지 선택 및 업로드 핸들러
  const handleImageSelectedForUpload = (file) => {
    if (!file) {
      setSelectedImage(null);
      setImagePreviewForUpload(null);
      setUploadedImageInfo(null);
      return;
    }
    setSelectedImage(file);
    setUploadedImageInfo(null);
    setError(null);
  };
=======
  // 초기 searchResults를 빈 배열로 설정하여, PublicDetailsWrapper 등에서 타입 에러 방지
  useEffect(() => {
    setSearchResults([]);
  }, []);
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

  // 서버 상태 및 모델 정보 로드
  useEffect(() => {
    const initializeApp = async () => {
      try {
<<<<<<< HEAD
=======
        // 서버 상태 확인
        const statusData = await checkHealth();
        setServerStatus(statusData);
        
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
        // 사용 가능한 모델 목록 로드
        const modelsData = await getModels();
        // modelsData와 그 안의 속성들이 존재하는지 확인
        if (modelsData && modelsData.models && Array.isArray(modelsData.models) && modelsData.default) {
<<<<<<< HEAD
          // Removed: setModels(modelsData.models);
          // Removed: setSelectedModel(modelsData.default);
        } else {
          console.error('Invalid or incomplete models data received:', modelsData);
          // Removed: setModels([]); // 기본값으로 빈 배열 설정
          // Removed: setSelectedModel(null); // 기본값으로 null 설정
=======
          setModels(modelsData.models);
          setSelectedModel(modelsData.default);
        } else {
          console.error('Invalid or incomplete models data received:', modelsData);
          setModels([]); // 기본값으로 빈 배열 설정
          setSelectedModel(null); // 기본값으로 null 설정
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
          // 사용자에게 알릴 수 있는 에러 상태 설정도 고려
          setError('모델 정보를 불러오는 데 실패했습니다.'); 
        }
      } catch (err) {
        console.error('서버 연결 중 오류 발생:', err);
        setError('서버에 연결할 수 없습니다. 서버가 실행 중인지 확인하세요.');
      }
    };

    initializeApp();
  }, []);

  // 시/도 목록 데이터 로드 및 가공 (컴포넌트 마운트 시 1회 실행)
  useEffect(() => {
    // .cursor/시도 조회 실제 값.json 내용을 기반으로 sidoList 구성
    // 실제 프로덕션에서는 API 호출 또는 정적 파일 로드를 통해 가져옵니다.
    const processedSidoList = rawSidoDataFromFile.response.body.items.item.map(sido => ({
      value: sido.orgCd,
      label: sido.orgdownNm,
    }));
    setSidoList([{ value: '', label: '전체' }, ...processedSidoList]);
  }, []);

<<<<<<< HEAD
  // 동물 축종 목록 로드
  useEffect(() => {
    const fetchAnimalTypes = async () => {
      try {
        const backendUrl = process.env.REACT_APP_BACKEND_URL;
        if (!backendUrl) {
            console.error("백엔드 URL이 설정되지 않았습니다.");
            return;
        }
        // '/api/animal_types'는 백엔드에서 ['개', '고양이', '기타'] 같은 배열을 반환한다고 가정
        const response = await fetch(`${backendUrl}/api/animal_types`);
        if (!response.ok) {
          throw new Error('축종 목록을 불러오는 데 실패했습니다.');
        }
        const data = await response.json();
        // 프론트엔드에서 사용하기 좋은 객체 배열 형태로 가공
        const processedAnimalTypes = data.map(type => ({ value: type, label: type }));
        // '전체' 옵션을 맨 앞에 추가
        setAnimalTypes([{ value: '', label: '전체' }, ...processedAnimalTypes]);
      } catch (err) {
        console.error('축종 목록을 가져오는 중 오류 발생:', err);
        // 사용자에게 보여줄 에러 메시지 상태를 설정할 수 있습니다.
        // setPublicSearchError('축종 목록을 불러올 수 없습니다.');
      }
    };
    fetchAnimalTypes();
  }, []);

=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  // 다크 모드 감지
  useEffect(() => {
    const darkModeMediaQuery = window.matchMedia('(prefers-color-scheme: dark)');
    const handleChange = (e) => {
      setIsDarkMode(e.matches);
    };
    
    // 현대 브라우저용 이벤트 리스너
    if (darkModeMediaQuery.addEventListener) {
      darkModeMediaQuery.addEventListener('change', handleChange);
    } else {
      // 이전 브라우저용 이벤트 리스너 (Safari 13.0 이전)
      darkModeMediaQuery.addListener(handleChange);
    }

    return () => {
      // 이벤트 리스너 정리
      if (darkModeMediaQuery.removeEventListener) {
        darkModeMediaQuery.removeEventListener('change', handleChange);
      } else {
        darkModeMediaQuery.removeListener(handleChange);
      }
    };
  }, []);

<<<<<<< HEAD
  // 공공 API 동물 검색 수행
  const handlePublicSearch = async () => {
    // 이미지 업로드를 통한 임베딩 정보가 있는지 확인
    if (!uploadedImageInfo || !uploadedImageInfo.embedding) {
      setPublicSearchError('검색을 위해 먼저 이미지를 업로드해주세요.');
      return;
    }

    setIsPublicSearchLoading(true); // 공공 API 검색 로딩 시작
    setError(null); // 기존 에러 초기화
    setPublicSearchError(null); // 공공 API 검색 에러 초기화
=======
  // 로컬 검색 수행
  const handleSearch = async () => {
    if (!selectedImage && !textInput) {
      setError('검색을 위해 이미지나 텍스트를 입력해주세요.');
      return;
    }

    setIsLoading(true);
    setError(null);
    setPublicSearchError(null); // 다른 검색 에러 초기화
    setSearchResults([]); // 검색 시작 시 결과 초기화
    setSearchMode('local'); // 검색 모드 설정
    setCurrentPage(1); // 검색 시 첫 페이지로 리셋

    try {
      const result = await searchWithImageAndText(selectedImage, textInput); // selectedModel 파라미터가 필요하다면 추가해야 함
      console.log('로컬 검색 결과:', result);
      
      if (result && result.results && Array.isArray(result.results)) {
        setSearchResults(result.results);
        setProcessingTime(result.processing_time_ms || 0);
      } else if (result && Array.isArray(result)) { // 혹시 results 키 없이 배열로만 올 경우
        setSearchResults(result);
        setProcessingTime(0);
      } else {
        setSearchResults([]); // 결과가 없거나 형식 오류 시 빈 배열
        console.warn('로컬 검색 응답 형식이 예상과 다릅니다:', result);
        // throw new Error('응답 형식이 예상과 다릅니다'); // 에러를 던지기보다 빈 결과로 처리
      }
    } catch (err) {
      console.error('로컬 검색 중 오류 발생:', err);
      setError('로컬 검색 중 오류가 발생했습니다. 다시 시도해주세요.');
      setSearchResults([]); // 에러 발생 시 빈 배열
    } finally {
      setIsLoading(false);
    }
  };

  // 공공 DB 검색 수행
  const handlePublicSearch = async () => {
    if (!selectedImage) {
      setPublicSearchError('공공 DB 검색을 위해서는 이미지를 먼저 업로드해야 합니다.');
      return;
    }

    setIsPublicSearchLoading(true);
    setPublicSearchError(null);
    setError(null); // 다른 검색 에러 초기화
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    setSearchResults([]); // 검색 시작 시 결과 초기화
    setSearchMode('public'); // 검색 모드 설정
    setCurrentPage(1); // 검색 시 첫 페이지로 리셋

    try {
<<<<<<< HEAD
      console.log('공공 DB 검색 호출:', {
        sido: selectedSido,
        animal_type: selectedAnimalType,
        threshold: matchThreshold,
        // 임베딩 데이터는 너무 길 수 있으므로 직접 로깅하지 않음
      });
      // uploadedImageInfo 객체 전체가 아닌 .embedding 필드만 전달
      const rawResults = await searchPublicAnimals(uploadedImageInfo.embedding, selectedSido, matchThreshold, selectedAnimalType);
      console.log('Raw public API search results from backend:', rawResults); // 백엔드 원본 결과 로깅 추가

      if (rawResults && rawResults.results && Array.isArray(rawResults.results)) {
        const processedResults = rawResults.results.map(item => ({
          ...item,
          // 백엔드가 popfile1, popfile2 등을 이미지 원본 URL로 제공한다고 가정
          // 상세 페이지에서는 popfile1, popfile2를 모두 사용하지만, 목록에서는 첫 번째 이미지만 사용
          imageUrl: item.popfile1 ? `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(item.popfile1)}` : (item.imageUrl || null) 
        }));
        setSearchResults(processedResults);
        setProcessingTime(rawResults.query_info?.processing_time_ms || 0); // 백엔드 응답 구조 변경에 맞춤
      } else if (rawResults && Array.isArray(rawResults)) { // 백엔드가 results 키 없이 배열만 반환하는 경우
        const processedResults = rawResults.map(item => ({
          ...item,
          imageUrl: item.popfile1 ? `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(item.popfile1)}` : (item.imageUrl || null)
        }));
        setSearchResults(processedResults);
        // 이 경우 processingTime을 설정할 방법이 명확하지 않으므로, 필요하다면 백엔드 응답 구조를 일관되게 변경하는 것이 좋습니다.
      } else {
        setSearchResults([]); // 결과가 없거나 형식 오류 시 빈 배열
        console.warn('공공 DB 검색 결과 형식이 예상과 다릅니다:', rawResults);
      }
=======
      console.log(`공공 DB 검색 호출: sido=${selectedSido}, threshold=${matchThreshold}`);
      const result = await searchPublicAnimals(selectedImage, selectedSido, matchThreshold);
      console.log('공공 DB 검색 결과:', result);

      if (result && result.results && Array.isArray(result.results)) {
        setSearchResults(result.results);
      } else if (result && Array.isArray(result)) {
        setSearchResults(result);
      } else {
        setSearchResults([]); // 결과가 없거나 형식 오류 시 빈 배열
        console.warn('공공 DB 검색 결과 형식이 예상과 다릅니다:', result);
      }
      setProcessingTime(result?.processing_time_ms || result?.query_info?.processing_time_ms || null);

>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    } catch (err) {
      console.error('공공 DB 검색 중 오류 발생:', err);
      let errorMessage = '공공 DB 검색 중 오류가 발생했습니다.';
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

<<<<<<< HEAD
  // 동물 데이터 저장 핸들러 (단계 6.2)
  const handleSaveAnimalData = async (animalData, newImageFile) => {
    console.log("[App.js] handleSaveAnimalData 호출됨");
    console.log("[App.js] AnimalRegistrationCard로부터 받은 animalData:", animalData);
    console.log("[App.js] AnimalRegistrationCard로부터 받은 newImageFile:", newImageFile);

    setIsUploading(true);
    setSuccessMessage('');
    setErrorMessage('');

    let currentImageInfo = uploadedImageInfo; // 기존 업로드된 이미지 정보
    // let imageFileToUpload = newImageFile; // 새로 선택된 파일, 없으면 null // App.js 에서 직접 사용하지 않음

    try {
      // 1. 이미지 처리: 새 이미지가 있거나, 기존 이미지가 없는 경우에만 업로드 시도
      // AnimalRegistrationCard에서 onImageSelected를 통해 selectedImage가 이미 업데이트 되었어야 함.
      // newImageFile은 selectedImage와 동일한 파일을 참조할 것으로 예상.
      if (newImageFile) { // AnimalRegistrationCard에서 새 이미지를 전달한 경우
        console.log("[App.js] 새 이미지 파일이 제공되어 업로드를 시도합니다.", newImageFile.name);
        const uploadResponse = await uploadUserImage(newImageFile); // api.js의 uploadUserImage 사용
        if (uploadResponse && uploadResponse.user_image_id) {
          currentImageInfo = {
            userImageId: uploadResponse.user_image_id,
            embedding: uploadResponse.embedding, 
            isDuplicate: uploadResponse.is_duplicate || false, // 백엔드 응답에 따라
          };
          setUploadedImageInfo(currentImageInfo); // 새로 업로드된 이미지 정보로 상태 업데이트
          console.log("[App.js] 새 이미지 업로드/확인 성공:", currentImageInfo);
          // 중복 이미지인 경우 메시지를 successMessage에 설정할 수 있음
          if (currentImageInfo.isDuplicate) {
            setSuccessMessage('이미지가 이미 등록되어 있습니다. 기존 이미지 정보를 사용합니다.');
          }
        } else {
          throw new Error(uploadResponse.error || '이미지 업로드 후 유효한 응답을 받지 못했습니다.');
        }
      } else if (currentImageInfo && currentImageInfo.userImageId) {
        console.log("[App.js] 새 이미지 파일은 없으나, 기존에 업로드된 이미지 정보를 사용합니다.", currentImageInfo.userImageId);
      } else {
        console.error("[App.js] 저장할 이미지 정보가 없습니다. (새 파일도, 기존 업로드 정보도 없음)");
        throw new Error('동물 사진이 선택되지 않았습니다. 이미지를 먼저 선택/업로드해주세요.');
      }

      // 2. 메타데이터 저장 (이미지 ID와 함께)
      if (!currentImageInfo || !currentImageInfo.userImageId) {
        throw new Error('메타데이터를 저장하기 위한 이미지 ID가 없습니다.');
      }

      const payload = {
        ...animalData, // AnimalRegistrationCard에서 받은 모든 동물 정보
        user_image_id: currentImageInfo.userImageId, // 이미지 ID 추가
      };

      console.log("[App.js] 백엔드 /api/save_animal_metadata 로 전송할 최종 payload:", payload);

      // api.js에 saveAnimalMetadata 함수가 정의되어 있다고 가정.
      // 정의되어 있지 않다면 아래 fetch 로직을 직접 사용하거나 api.js에 추가 필요.
      // const metadataResponse = await saveAnimalMetadata(payload); 

      // 직접 fetch 호출 예시 (api.js에 함수가 없다면 사용)
      const backendUrl = process.env.REACT_APP_BACKEND_URL; // 여기서 직접 사용
      if (!backendUrl) {
        console.error("CRITICAL: REACT_APP_BACKEND_URL is not set! Please check your .env file and restart the server.");
        throw new Error("백엔드 URL이 설정되지 않았습니다.");
      }
      console.log("Using backend URL for save_animal_metadata:", backendUrl);

      // fetch API를 사용하여 백엔드에 POST 요청
      const response = await fetch(`${backendUrl}/api/save_animal_metadata`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'ngrok-skip-browser-warning': 'true' // Cloudflare Tunnel을 위한 헤더
        },
        body: JSON.stringify(payload)
      });

      const responseData = await response.json();

      if (!response.ok) {
        // HTTP 상태 코드가 2xx가 아닐 경우 에러 처리
        console.error("Supabase 저장 실패 (API 응답 에러):", responseData);
        throw new Error(responseData.error || '데이터 저장 실패');
      }
      
      // 성공 메시지 설정
      setSuccessMessage('데이터가 성공적으로 저장되었습니다!');
      console.log('데이터 저장 성공:', responseData);
      // 성공 시 입력 필드 초기화 (필요하다면)
      // setSelectedImage(null);
      // setSelectedSido('');
      // setTextInput('');

    } catch (err) {
      console.error('데이터 저장 중 오류 발생:', err);
      setError(err.message || '데이터 저장 중 알 수 없는 오류가 발생했습니다.');
    } finally {
      setIsUploading(false);
    }
  };

  // 검색 초기화
  const handleReset = () => {
    setSelectedImage(null);
    setImagePreviewForUpload(null); // 이미지 미리보기 상태 초기화
    setUploadedImageInfo(null); // 업로드된 이미지 정보 초기화
    setSearchResults(null);
=======
  // 검색 초기화
  const handleReset = () => {
    setSelectedImage(null);
    setTextInput('');
    setIsLoading(false);
    setSearchResults([]);
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    setProcessingTime(null);
    setError(null);
    setPublicSearchError(null);
    setMatchThreshold(0.1);
    setSelectedSido('');
<<<<<<< HEAD
    setSelectedAnimalType(''); // 축종 필터 초기화 추가
=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    setCurrentPage(1);
  };

  // OpenCV 앱으로 이동
<<<<<<< HEAD
  /* // Removed
  const handleGotoOpenCV = () => {
    window.open('http://localhost:5001', '_blank');
  };
  */
=======
  const handleGotoOpenCV = () => {
    window.open('http://localhost:5001', '_blank');
  };
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

  const handleMatchThresholdChange = (e) => {
    const value = parseFloat(e.target.value);
    if (value >= 0.0 && value <= 1.0) {
      setMatchThreshold(value);
    } else if (e.target.value === '') {
      setMatchThreshold(''); // 사용자가 입력을 지울 수 있도록 허용
    }
  };

  const validateAndSetThreshold = (e) => {
    const value = parseFloat(e.target.value);
    if (value >= 0 && value <= 1) { // Threshold is 0-1
      setMatchThreshold(value);
    } else {
      // Threshold is not within 0-1, set to default
      setMatchThreshold(0.1);
    }
  };

<<<<<<< HEAD
  // 실종 동물 등록 카드 확장 상태 토글 함수
  const toggleRegistrationCard = () => {
    setIsRegistrationCardExpanded(!isRegistrationCardExpanded);
  };

=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  // 메인 페이지 UI를 렌더링하는 함수/컴포넌트
  const MainPage = () => {
    const location = useLocation();
    const navigate = useNavigate();
    const scrollRestoredRef = useRef(false);
<<<<<<< HEAD
=======
    // const mainPageRef = useRef(null); // 스크롤 복원을 위한 ref - resultsContainerRef로 대체 또는 병합 가능성 검토
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

    useEffect(() => {
      console.log("[MainPage] useEffect for scroll restoration triggered. location.state:", location.state);
      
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
        state: {} // 빈 상태로 교체
      });
    }, [location, navigate]);

    // 상세 페이지에서 돌아올 때 스크롤 위치 복원 로직
    useEffect(() => {
      if (location.state && location.state.scrollPosition) {
        // 상태에서 scrollPosition을 읽어 window.scrollTo 호출
        // console.log(`[MainPage useEffect] Restoring scroll to: ${location.state.scrollPosition}`);
        window.scrollTo(0, location.state.scrollPosition);
        // 스크롤 복원 후에는 상태를 정리하여, 새로고침 등으로 다시 복원되는 것을 방지 (선택적)
        // navigate(location.pathname, { replace: true, state: {} }); 
      } else if (scrollRestoredRef.current && (!location.state || !location.state.preventScrollReset)) {
        // 상세 페이지에서 돌아온 경우가 아니고, preventScrollReset 상태가 없을 때만 최상단으로 스크롤
        // console.log("[MainPage useEffect] Scrolling to top as no scrollPosition state found or preventScrollReset is not set.");
        // scrollRestoredRef.current.scrollIntoView({ behavior: 'smooth' }); // 부드럽게
        window.scrollTo(0, 0); // 즉시
      }
    }, [location]); // location 객체 전체를 의존성 배열에 추가

<<<<<<< HEAD
    // 현재 페이지에 맞는 검색 결과만 필터링 (searchResults가 배열인지 확인)
    const currentItems = Array.isArray(searchResults) ? searchResults.slice((currentPage - 1) * itemsPerPage, currentPage * itemsPerPage) : [];
    const totalPages = Array.isArray(searchResults) ? Math.ceil(searchResults.length / itemsPerPage) : 0;

    return (
      <div className="App-container">
        <Header />
        <MenuBar />
        <main className="App-main-content">
          {error && <div className="error-message">{error}</div>}
          
          {/* 동물 등록 기능 섹션 */}
          <section className="animal-registration-section">
            <AnimalRegistrationCard
              onImageSelected={handleImageSelectedForUpload}
              selectedImage={selectedImage}
              imagePreviewForUpload={imagePreviewForUpload}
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
            />
          </section>

          {/* 검색 옵션 섹션 */}
          <section className="search-options-section">
            <h2>검색 옵션</h2>
            {/* 기존 ImageUpload 컴포넌트는 AnimalRegistrationCard로 이동했으므로 여기서는 제거하거나 주석 처리 */}
            {/* <ImageUpload onImageSelected={handleImageSelectedForUpload} isLoading={isUploading} initialPreviewUrl={imagePreviewForUpload} /> */}
            
            <div className="search-controls">
              <div className="search-controls-group">
                <div className="param-input">
                  <label htmlFor="sido">시/도 선택:</label>
                  <select 
                    id="sido"
                    name="sido"
                    value={selectedSido}
                    onChange={(e) => setSelectedSido(e.target.value)}
                    disabled={isPublicSearchLoading}
                    style={isDarkMode ? {
                      backgroundColor: '#2c2c2c', 
                      color: '#e0e0e0',
                      border: '1px solid #444',
                      borderRadius: '4px',
                      padding: '8px 12px'
                    } : {}}
                    className="sido-select"
                  >
                    {sidoList.map(sido => (
                      <option 
                        key={sido.value} 
                        value={sido.value}
                        style={isDarkMode ? {
                          backgroundColor: '#2c2c2c',
                          color: '#e0e0e0'
                        } : {}}
                      >
                        {sido.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="param-input">
                  <label htmlFor="animal_type">축종 선택:</label>
                  <select
                    id="animal_type"
                    name="animal_type"
                    value={selectedAnimalType}
                    onChange={(e) => setSelectedAnimalType(e.target.value)}
                    disabled={isPublicSearchLoading}
                    style={isDarkMode ? {
                      backgroundColor: '#2c2c2c', 
                      color: '#e0e0e0',
                      border: '1px solid #444',
                      borderRadius: '4px',
                      padding: '8px 12px'
                    } : {}}
                    className="animal-type-select" // 일관성을 위해 sido-select와 같은 클래스 사용 가능
                  >
                    {animalTypes.map(type => (
                      <option 
                        key={type.value} 
                        value={type.value}
                        style={isDarkMode ? {
                          backgroundColor: '#2c2c2c',
                          color: '#e0e0e0'
                        } : {}}
                      >
                        {type.label}
                      </option>
                    ))}
                  </select>
                </div>
                {/*
                <div className="param-input">
                  <label htmlFor="matchThreshold">유사도 임계값 (0.0 ~ 1.0):</label>
                  <input
                    type="number"
                    id="matchThreshold"
                    name="matchThreshold"
                    value={matchThreshold}
                    onChange={handleMatchThresholdChange}
                    onBlur={validateAndSetThreshold}
                    step="0.01"
                    min="0.0"
                    max="1.0"
                    disabled={isPublicSearchLoading}
                  />
                </div>
                */}
              </div>
              <button
                className="search-button"
                onClick={handlePublicSearch}
                disabled={isPublicSearchLoading || !uploadedImageInfo}
                style={{ marginTop: '10px' }}
              >
                공공 DB에서 유기동물 찾기
              </button>
            </div>

            {/* 검색 결과 섹션 (검색 옵션 하단으로 이동) */}
            {(isPublicSearchLoading) && (
              <div className="loading-container">
                <div className="loading-spinner"></div>
                <p>검색 중입니다...</p>
              </div>
            )}

            {publicSearchError && <div className="error-message">{publicSearchError}</div>}

            {searchResults && searchResults.length > 0 && (
              <section className="results-section" ref={resultsContainerRef}>
                <div className="results-header">
                  <h3>검색 결과 ({searchResults.length}개)</h3>
                  {/* {processingTime && <p className="processing-time">처리 시간: {processingTime.toFixed(2)}초</p>} */}
                </div>
                <ResultView results={currentItems} searchMode={searchMode} processingTime={processingTime} />
                {totalPages > 1 && (
                  <Pagination
                    currentPage={currentPage}
                    totalPages={totalPages}
                    onPageChange={handlePageChange}
                  />
                )}
              </section>
            )}
            
            {searchResults !== null && searchResults.length === 0 && !isPublicSearchLoading && (
              <section className="results-section no-results">
                <p>검색 결과가 없습니다.</p>
              </section>
            )}
          </section>
        </main>
      </div>
=======
    // 페이지네이션을 위해 현재 페이지에 해당하는 데이터만 잘라내기
    const indexOfLastItem = currentPage * itemsPerPage;
    const indexOfFirstItem = indexOfLastItem - itemsPerPage;
    const currentItems = searchResults && searchResults.length > 0 
      ? searchResults.slice(indexOfFirstItem, indexOfLastItem) 
      : [];

    // 전체 페이지 수 계산
    const totalPages = searchResults && searchResults.length > 0 
      ? Math.ceil(searchResults.length / itemsPerPage) 
      : 0;

    return (
    <>
      <header className="App-header">
        <h1>CLIP 이미지-텍스트 매칭 시스템</h1>
        {serverStatus && (
          <div className="server-status">
            <span className={`status-badge ${serverStatus.status === 'healthy' ? 'online' : 'offline'}`}>
              {serverStatus.status === 'healthy' ? '✓' : '✗'} CLIP 모델 로드됨
            </span>
            <span className="model-info">({selectedModel || '로드 중...'})</span>
            <span className="device-info">실행 모드: {serverStatus.device}</span>
          </div>
        )}
      </header>
      <main className="App-main">
        <div className="search-container">
          <div className="search-inputs">
            <div className="input-column image-upload-column">
              <h2>이미지 업로드</h2>
              <ImageUpload
                onImageSelected={setSelectedImage}
                isLoading={isLoading || isPublicSearchLoading}
                initialPreviewUrl={imagePreviewForUpload}
              />
            </div>
            
            <div className="input-column options-actions-column">
              <h2>검색 옵션</h2>
              <div className="search-options-group">
                <h3>로컬 DB 검색 (텍스트 함께 검색)</h3>
                <div className="model-selector">
                  <div className="radio-options">
                    {models.map(model => (
                      <label key={model} className="radio-label">
                        <input
                          type="radio"
                          name="model"
                          value={model}
                          checked={selectedModel === model}
                          onChange={() => setSelectedModel(model)}
                          disabled={isLoading || isPublicSearchLoading}
                        />
                        <span className="radio-text">
                          {model} {model === 'VIT-Large' ? '(고정확도)' : '(고성능)'}
                        </span>
                      </label>
                    ))}
                  </div>
                </div>
                <TextInput
                  value={textInput}
                  onChange={setTextInput}
                  disabled={isLoading || isPublicSearchLoading}
                />
                <button
                  className="search-button local-search-button"
                  onClick={handleSearch}
                  disabled={isLoading || isPublicSearchLoading || (!selectedImage && !textInput)}
                >
                  {isLoading ? '로컬 검색 중...' : '로컬 DB에서 검색'}
                </button>
              </div>

              <div className="search-options-group public-search-options">
                <h3>공공 DB 유기동물 검색 (이미지 전용)</h3>
                <div className="public-api-params">
                  <div className="param-input">
                    <label htmlFor="sido">시/도 선택:</label>
                    <select 
                      id="sido"
                      name="sido"
                      value={selectedSido}
                      onChange={(e) => setSelectedSido(e.target.value)}
                      disabled={isPublicSearchLoading}
                      style={isDarkMode ? {
                        backgroundColor: '#2c2c2c', 
                        color: '#e0e0e0',
                        border: '1px solid #444',
                        borderRadius: '4px',
                        padding: '8px 12px'
                      } : {}}
                      className="sido-select"
                    >
                      {sidoList.map(sido => (
                        <option 
                          key={sido.value} 
                          value={sido.value}
                          style={isDarkMode ? {
                            backgroundColor: '#2c2c2c',
                            color: '#e0e0e0'
                          } : {}}
                        >
                          {sido.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="param-input">
                    <label htmlFor="matchThreshold">유사도 임계값 (0.0 ~ 1.0):</label>
                    <input
                      type="number"
                      id="matchThreshold"
                      name="matchThreshold"
                      value={matchThreshold}
                      onChange={handleMatchThresholdChange}
                      onBlur={validateAndSetThreshold}
                      step="0.01"
                      min="0.0"
                      max="1.0"
                      disabled={isPublicSearchLoading}
                    />
                  </div>
                </div>
                <button
                  className="search-button public-search-button"
                  onClick={handlePublicSearch}
                  disabled={isPublicSearchLoading || isLoading || !selectedImage}
                >
                  {isPublicSearchLoading ? '공공 DB 검색 중...' : '공공 DB에서 유기동물 찾기'}
                </button>
              </div>
              
              <div className="search-actions-common">
                <button
                  className="reset-button"
                  onClick={handleReset}
                  disabled={isLoading || isPublicSearchLoading}
                >
                  전체 초기화
                </button>
              </div>
            </div>
          </div>
          
          {error && (
            <div className="error-message local-error">
              <p><strong>로컬 검색 오류:</strong> {error}</p>
            </div>
          )}
          {publicSearchError && (
            <div className="error-message public-error">
              <p><strong>공공 DB 검색 오류:</strong> {publicSearchError}</p>
            </div>
          )}
          
          {(isLoading || isPublicSearchLoading) && (!searchResults || searchResults.length === 0) && ( // searchResults가 없거나 비어있을때만 로딩 표시
            <div className="loading-indicator">
              <p>검색 중입니다. 잠시만 기다려주세요...</p>
            </div>
          )}

          {/* 검색 결과 및 페이지네이션을 감싸는 컨테이너 */}
          <div ref={resultsContainerRef}>
            {currentItems && currentItems.length > 0 && (
              <ResultView 
                results={currentItems} 
                searchType={searchMode} 
                processingTime={processingTime} 
                // selectedItemData 및 isViewingDetails 관련 props는 ResultView 내부 또는 라우팅으로 처리
              />
            )}
            {/* 검색 결과가 있을 때만 Pagination 컴포넌트 렌더링 */}
            {searchResults && searchResults.length > 0 && totalPages > 1 && (
              <Pagination 
                currentPage={currentPage}
                totalPages={totalPages}
                onPageChange={handlePageChange}
              />
            )}
          </div>
          
          {searchResults && searchResults.length === 0 && !(isLoading || isPublicSearchLoading) && ( // 결과가 없고 로딩중도 아닐 때
            <div className="no-results-message">
              <p>검색 결과가 없습니다.</p>
            </div>
          )}
        </div>
      </main>

      <footer className="App-footer">
        <div className="links">
          <button className="link-button" onClick={handleGotoOpenCV}>
            OpenCV 이미지 비교로 이동 (포트 5001)
          </button>
        </div>
        <p className="copyright">
          © {new Date().getFullYear()} CLIP 이미지-텍스트 매칭 시스템
        </p>
      </footer>
    </>
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    );
  };

  return (
<<<<<<< HEAD
    <div className={`app-container ${isDarkMode ? 'dark-mode' : ''}`}>
      <Routes>
        <Route
          path="/"
          element={
            <MainPage
              successMessage={successMessage}
              setSuccessMessage={setSuccessMessage}
              errorMessage={errorMessage}
              setErrorMessage={setErrorMessage}
            />
          }
        />
=======
    <div className="App">
      <Routes>
        <Route path="/" element={<MainPage />} />
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
        <Route 
          path="/public-animal/:desertionNo" 
          element={<PublicDetailsWrapper searchResults={searchResults} searchMode={searchMode} />} 
        />
      </Routes>
    </div>
  );
}

export default App;
