import { useState, useEffect, useRef } from 'react';
import { Routes, Route, useParams, useNavigate, useLocation } from 'react-router-dom'; // React Router DOM 추가
import './App.css';
import './DarkMode.css'; // 다크 모드 스타일시트 추가
import ImageUpload from './components/ImageUpload';
import TextInput from './components/TextInput';
import ResultView from './components/ResultView';
import PublicApiResultDetails from './components/PublicApiResultDetails'; // 상세 정보 컴포넌트 추가
import Pagination from './components/Pagination'; // Pagination 컴포넌트 import 추가
import { checkHealth, getModels, searchWithImageAndText, searchPublicAnimals, uploadUserImage } from './api'; // uploadUserImage 추가
import rawSidoDataFromFile from './data/sidoCodes.json'; // 시/도 데이터 임포트

// 상세 정보 페이지를 위한 래퍼 컴포넌트
const PublicDetailsWrapper = ({ searchResults, searchMode }) => {
  const { desertionNo } = useParams();
  const navigate = useNavigate();
  const location = useLocation();

  // console.log를 추가하여 모든 렌더링 시 최신 location.state 확인
  console.log("[PublicDetailsWrapper] Current location:", location);

  const itemData = searchResults?.find(item => item.desertionno === desertionNo);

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
  const [textInput, setTextInput] = useState('');
  const [isLoading, setIsLoading] = useState(false);
  const [serverStatus, setServerStatus] = useState(null);
  const [models, setModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState(null);
  const [searchResults, setSearchResults] = useState(null); // 이제 searchResults는 항상 배열이나 null
  const [processingTime, setProcessingTime] = useState(null);
  const [error, setError] = useState(null);
  const [uploadedImageInfo, setUploadedImageInfo] = useState(null); // 사용자 업로드 이미지 정보 (임베딩, ID 등)
  const [isUploading, setIsUploading] = useState(false); // 이미지 업로드 중 로딩 상태

  // 새로운 상태 변수 추가
  const [isPublicSearchLoading, setIsPublicSearchLoading] = useState(false);
  const [publicSearchError, setPublicSearchError] = useState(null);
  const [matchThreshold, setMatchThreshold] = useState(0.1);
  const [searchMode, setSearchMode] = useState('local'); // 기본값 'local' 또는 null
  const [selectedSido, setSelectedSido] = useState(''); // 시/도 선택 상태 추가 (초기값: 전체)
  const [sidoList, setSidoList] = useState([]); // 시/도 목록 상태 추가
  const [isDarkMode, setIsDarkMode] = useState(
    window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches
  );
  const [currentPage, setCurrentPage] = useState(1); // 페이지네이션 상태 추가
  const resultsContainerRef = useRef(null); // 검색 결과 컨테이너 참조 추가

  const itemsPerPage = 10; // 페이지당 항목 수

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

  // 이미지 선택 및 업로드 핸들러
  const handleImageSelectedForUpload = async (file) => {
    if (!file) {
      setSelectedImage(null);
      setUploadedImageInfo(null);
      return;
    }
    setSelectedImage(file); // 미리보기용으로 먼저 설정
    setIsUploading(true);
    setError(null); // 이전 에러 초기화
    setUploadedImageInfo(null); // 이전 업로드 정보 초기화

    try {
      const response = await uploadUserImage(file);
      // 응답 형식: {embedding: Array, user_image_id: string, message: string}
      if (response && response.embedding && response.user_image_id) {
        console.log('Type of response.embedding:', typeof response.embedding);
        console.log('Is response.embedding an Array?', Array.isArray(response.embedding));
        console.log('Content of response.embedding (first 10 elements):', response.embedding ? response.embedding.slice(0, 10) : 'null/undefined'); // 임베딩 전체 로깅은 길 수 있으므로 일부만

        setUploadedImageInfo({
          embedding: response.embedding,
          userImageId: response.user_image_id
        });
        console.log('User image uploaded and embedding received:', response);
      } else {
        // 응답은 성공했지만, 예상한 데이터가 없는 경우
        console.error('업로드 응답 데이터가 유효하지 않습니다:', response);
        setError('이미지 정보 처리 중 문제가 발생했습니다.');
        setUploadedImageInfo(null); // 정보 초기화
      }
    } catch (err) {
      console.error('이미지 업로드 실패:', err);
      setError('이미지 업로드 중 오류가 발생했습니다. 다시 시도해주세요.');
      setUploadedImageInfo(null); // 에러 시 정보 초기화
    } finally {
      setIsUploading(false);
    }
  };

  // 초기 searchResults를 빈 배열로 설정하여, PublicDetailsWrapper 등에서 타입 에러 방지
  useEffect(() => {
    setSearchResults([]);
  }, []);

  // 서버 상태 및 모델 정보 로드
  useEffect(() => {
    const initializeApp = async () => {
      try {
        // 서버 상태 확인
        const statusData = await checkHealth();
        setServerStatus(statusData);
        
        // 사용 가능한 모델 목록 로드
        const modelsData = await getModels();
        // modelsData와 그 안의 속성들이 존재하는지 확인
        if (modelsData && modelsData.models && Array.isArray(modelsData.models) && modelsData.default) {
          setModels(modelsData.models);
          setSelectedModel(modelsData.default);
        } else {
          console.error('Invalid or incomplete models data received:', modelsData);
          setModels([]); // 기본값으로 빈 배열 설정
          setSelectedModel(null); // 기본값으로 null 설정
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
    setSearchResults([]); // 검색 시작 시 결과 초기화
    setSearchMode('public'); // 검색 모드 설정
    setCurrentPage(1); // 검색 시 첫 페이지로 리셋

    try {
      console.log('공공 DB 검색 호출:', {
        sido: selectedSido,
        threshold: matchThreshold,
        // 임베딩 데이터는 너무 길 수 있으므로 직접 로깅하지 않음
      });
      // uploadedImageInfo 객체 전체가 아닌 .embedding 필드만 전달
      const result = await searchPublicAnimals(uploadedImageInfo.embedding, selectedSido, matchThreshold);
      console.log('공공 API 동물 검색 결과:', result);

      if (result && result.results && Array.isArray(result.results)) {
        setSearchResults(result.results);
        setProcessingTime(result.query_info?.processing_time_ms || 0); // 백엔드 응답 구조 변경에 맞춤
      } else if (result && Array.isArray(result)) {
        setSearchResults(result);
      } else {
        setSearchResults([]); // 결과가 없거나 형식 오류 시 빈 배열
        console.warn('공공 DB 검색 결과 형식이 예상과 다릅니다:', result);
      }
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

  // 검색 초기화
  const handleReset = () => {
    setSelectedImage(null);
    setTextInput('');
    setIsLoading(false);
    setSearchResults([]);
    setProcessingTime(null);
    setError(null);
    setPublicSearchError(null);
    setMatchThreshold(0.1);
    setSelectedSido('');
    setCurrentPage(1);
  };

  // OpenCV 앱으로 이동
  const handleGotoOpenCV = () => {
    window.open('http://localhost:5001', '_blank');
  };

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

  // 메인 페이지 UI를 렌더링하는 함수/컴포넌트
  const MainPage = () => {
    const location = useLocation();
    const navigate = useNavigate();
    const scrollRestoredRef = useRef(false);
    // const mainPageRef = useRef(null); // 스크롤 복원을 위한 ref - resultsContainerRef로 대체 또는 병합 가능성 검토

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
                onImageSelected={handleImageSelectedForUpload}
                isLoading={isUploading || isLoading || isPublicSearchLoading}
                initialPreviewUrl={imagePreviewForUpload}
              />
              {isUploading && (
                <div className="loading-message">
                  <p>이미지 처리 중... 잠시만 기다려 주세요.</p>
                </div>
              )}
              {error && !publicSearchError && ( // 일반 오류 메시지 (공공 DB 검색 오류가 아닐 때만 표시)
                <div className="error-message image-upload-error"> 
                  <p><strong>오류:</strong> {error}</p>
                </div>
              )}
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
                // imageUrl 필드는 ResultView 내부의 ResultItem 컴포넌트에서 이미 사용하고 있을 것으로 가정합니다.
                // 해당 컴포넌트에서 item.imageUrl 또는 item.popfile (공공API 경우) 등을 적절히 사용하고 있는지 확인 필요.
                // 현재 구조에서는 ResultView에 추가적인 props 전달은 필요 없어 보입니다.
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
    );
  };

  return (
    <div className="App">
      <Routes>
        <Route path="/" element={<MainPage />} />
        <Route 
          path="/public-animal/:desertionNo" 
          element={<PublicDetailsWrapper searchResults={searchResults} searchMode={searchMode} />} 
        />
      </Routes>
    </div>
  );
}

export default App;
