import React, { useState, useEffect } from 'react';
import { getResultDetails } from '../api';
import './ResultView.css';
import { useLocation, useNavigate } from 'react-router-dom';

/**
 * 검색 결과 항목 컴포넌트
 * @param {Object} props - 컴포넌트 props
 * @param {Object} props.result - 검색 결과 항목
 * @param {Function} props.onViewDetails - 로컬 DB 상세 보기 클릭 시 콜백
 * @param {string} props.searchType - 검색 유형 ('local' 또는 'public')
 * @returns {JSX.Element} 검색 결과 항목 컴포넌트
 */
const ResultItem = ({ result, onViewDetails, searchType }) => {
  const location = useLocation();
  const navigate = useNavigate(); // useNavigate 훅 추가

  // 방어적 코딩: result가 없는 경우 처리
  if (!result) {
    return (
      <div className="result-item error">
        <p>결과 데이터를 불러올 수 없습니다.</p>
      </div>
    );
  }

  // 백엔드 응답 구조에 맞게 직접 필드 접근 (콘솔 로그 기준 밑줄 없는 스네이크 케이스 사용)
  const { 
    // 로컬 DB용 필드 (기존 유지 또는 필요시 콘솔 로그와 비교하여 수정)
    // breed = '알 수 없음',  // 로컬DB용. 공공API는 kind_nm 또는 up_kind_nm 사용
    // color = '정보 없음',   // 로컬DB용. 공공API는 color_cd 사용
    // features = '정보 없음',// 로컬DB용. 공공API는 special_mark 사용
    // age_group = '성체',    // 로컬DB용. 공공API는 age 사용
    // animal_type = '기타 동물', // 로컬DB용. 공공API는 up_kind_nm 또는 kind_nm 사용
    // image_url = null,      // 로컬DB용. 공공API는 popfile1 사용
    id = null,             // 로컬 DB 검색 결과의 ID

    // 공통 및 공공 API 결과 필드 (콘솔 로그 기준)
    similarity = 0,
    age = '정보 없음',           // 콘솔: age
    careaddr = '정보 없음',     // 콘솔: careaddr
    carenm = '정보 없음',       // 콘솔: carenm
    colorcd = '정보 없음',      // 콘솔: colorcd
    desertionno = null,     // 콘솔: desertionno (공공 API 결과 식별자)
    happendt = '정보 없음',     // 콘솔: happendt
    happenplace = '정보 없음',  // 콘솔: happenplace
    kindnm = '알 수 없음',      // 콘솔: kindnm
    neuteryn = '정보 없음',     // 콘솔: neuteryn
<<<<<<< HEAD
    // noticeno, orgnm, popfile1, processstate were here
=======
    noticeno = '정보 없음',     // 콘솔: noticeno
    orgnm = '정보 없음',        // 콘솔: orgnm
    popfile1 = null,           // 콘솔: popfile1 (공공 API 이미지 URL)
    processstate = '정보 없음', // 콘솔: processstate
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    sexcd = '정보 없음',        // 콘솔: sexcd
    specialmark = '정보 없음',  // 콘솔: specialmark
    upkindnm = '기타 동물',    // 콘솔: upkindnm
    weight = '정보 없음',        // 콘솔: weight
    // 더 필요한 필드가 있다면 콘솔 로그를 참고하여 추가
  } = result;

  // 공공 API 결과의 경우, 표시할 데이터를 공공 API 필드 기준으로 설정
  // desertionno의 존재 여부로 공공 API 결과인지 판단
  const isPublicApiResult = !!desertionno; 

  const displayBreed = isPublicApiResult ? (kindnm || upkindnm || '정보 없음') : (result.breed || '알 수 없음');
<<<<<<< HEAD
  // 이미지 프록시 URL 생성 로직 변경: 백엔드에서 통일된 imageUrl 필드 사용
  const displayImageUrl = result.imageUrl; // 백엔드에서 제공하는 imageUrl 필드를 직접 사용
=======
  const displayImageUrl = isPublicApiResult 
    ? (popfile1 ? `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(popfile1)}` : null) 
    : (result.image_url ? `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(result.image_url)}` : null);
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  // 로컬 DB 검색 결과의 features를 사용하려면 result.features 직접 접근
  const displayFeatures = isPublicApiResult ? specialmark : (result.features || '정보 없음');
  const displayColor = isPublicApiResult ? colorcd : (result.color || '정보 없음');
  const displayAge = isPublicApiResult ? age : (result.age_group || '정보 없음');
  const displayAnimalType = isPublicApiResult ? upkindnm : (result.animal_type || '기타 동물');

<<<<<<< HEAD
=======
  // 이미지 프록시 URL 생성 로직 변경: 직접 URL 사용
  const imageUrl = result.similarity // 로컬 이미지 결과인 경우
    ? popfile1 // popfile1 우선 사용 (직접 URL 사용)
    : result.image_url; // 공공 API 결과인 경우 image_url 사용 (직접 URL 사용)

>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  // Helper function to display sex
  const getSexDisplay = (sexCode) => {
    if (sexCode === 'M') return '수컷';
    if (sexCode === 'F') return '암컷';
    if (sexCode === 'Q') return '미상';
    return sexCode || '정보 없음';
  };

  // Helper function to display neuter status
  const getNeuterDisplay = (neuterCode) => {
    if (neuterCode === 'Y') return '예';
    if (neuterCode === 'N') return '아니오';
    if (neuterCode === 'U') return '미상';
    return neuterCode || '정보 없음';
  };

  // 우리 시스템 상세 페이지로 이동하는 함수
  const handleViewDetailInOurSystem = () => {
    // 클릭 시점의 정확한 스크롤 위치 저장
    const currentScrollY = window.scrollY;
    
    console.log('[ResultItem] Navigating to /public-animal/:desertion_no. Saving state:', {
      from: location.pathname + location.search,
      scrollPosition: currentScrollY,
      desertionNoForNav: desertionno // 스네이크 케이스 변수 사용
    });
    
    // 네비게이션 실행 (desertionno 사용)
    navigate(`/public-animal/${desertionno}`, {
      state: { 
        from: location.pathname + location.search,
        scrollPosition: currentScrollY
      }
    });
  };

  return (
    <div className={`result-item ${isPublicApiResult ? 'public-result-item' : ''}`}>
      {/* 이미지 표시 영역 추가 */} 
      {displayImageUrl && (
        <div className="result-image-container">
          <img 
            src={displayImageUrl} 
            alt={`${displayBreed} 이미지`} 
            className="result-image"
            onError={(e) => { 
              e.target.style.display = 'none'; 
              const errorDiv = document.createElement('div');
              errorDiv.textContent = '이미지 로드 실패';
              errorDiv.className = 'image-load-error';
              e.target.parentNode.appendChild(errorDiv);
            }} 
          />
        </div>
      )}
      {!displayImageUrl && (
        <div className="result-image-container placeholder">
          <span>이미지 없음</span>
        </div>
      )}
      
      <div className="result-info">
        <div className="result-header">
          <h3>{displayBreed}</h3>
          {similarity !== undefined && similarity !== null && (
            <div className="similarity-badge">
              <span>{((similarity || 0) * 100).toFixed(1)}% 일치</span>
            </div>
          )}
        </div>
        
        <div className="result-content">
          <div className="result-details">
            {/* 공공 API 결과 필드 표시 */} 
            {isPublicApiResult ? (
              <>
                {/* <p><strong>유기번호:</strong> {desertionno}</p> */}
                {upkindnm && <p><strong>동물종류:</strong> {upkindnm}</p>}
                {/* <p><strong>품종:</strong> {kindnm || '정보 없음'}</p> */}
                {happendt && <p><strong>발견일:</strong> {happendt}</p>}
                {happenplace && <p><strong>발견장소:</strong> {happenplace}</p>}
                {age && <p><strong>나이:</strong> {age}</p>}
                {colorcd && <p><strong>색상:</strong> {colorcd}</p>}
                {sexcd && <p><strong>성별:</strong> {getSexDisplay(sexcd)}</p>}
                {neuteryn && <p><strong>중성화:</strong> {getNeuterDisplay(neuteryn)}</p>}
                {weight && <p><strong>체중:</strong> {weight}</p>}
                {specialmark && <p><strong>특징:</strong> {specialmark}</p>}
<<<<<<< HEAD
                {/* 추가 정보 */}
=======
                {processstate && <p><strong>상태:</strong> {processstate}</p>}
                {noticeno && <p><strong>공고번호:</strong> {noticeno}</p>}
                {/* 추가 정보 */}
                {orgnm && <p><strong>관할기관:</strong> {orgnm}</p>}
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
                {carenm && <p><strong>보호소명:</strong> {carenm}</p>}
                {careaddr && <p><strong>보호장소:</strong> {careaddr}</p>}
              </>
            ) : (
              <>
                <p><strong>동물:</strong> {displayAnimalType}</p>
                <p><strong>색상:</strong> {displayColor}</p>
                <p><strong>특징:</strong> {displayFeatures}</p>
                <p><strong>연령:</strong> {displayAge}</p>
                {result.source && <p><strong>소스:</strong> {result.source}</p>}
                {result.has_mask && <p><strong>마스크 적용:</strong> {'예'}</p>}
                {result.has_bbox && <p><strong>바운딩 박스 적용:</strong> {'예'}</p>}
              </>
            )}
          </div>
        </div>
        
        {/* 상세 정보 보기 버튼은 로컬 검색 결과에만 표시 (공공 API는 이미 상세 정보) */}
        {isPublicApiResult && desertionno ? (
            <div className="result-actions">
                {/* animal.go.kr 상세 페이지로 이동하는 버튼 추가 */}
                <button
                    className="view-external-details-btn"
                    onClick={() => window.open(`https://www.animal.go.kr/front/awtis/public/publicDtl.do?desertionNo=${desertionno}`, '_blank')}
                    style={{ marginRight: '10px' }} // 버튼 사이에 간격 추가
                >
                    공식 홈페이지에서 보기
                </button>
                {/* Link 대신 버튼으로 변경하고 handleViewDetailInOurSystem 함수 사용 */}
                <button 
                    onClick={handleViewDetailInOurSystem}
                    className="view-details-btn"
                >
                    상세 정보 보기 (우리 시스템)
                </button>
            </div>
        ) : (!isPublicApiResult && id && ( // 로컬 DB 결과의 경우 id 사용
            <div className="result-actions">
                <button 
                    className="view-details-btn" 
                    onClick={() => onViewDetails && onViewDetails(id, similarity)}
                >
                    상세 정보 보기
                </button>
            </div>
        ))}
      </div>
    </div>
  );
};

/**
 * 결과 상세 정보 컴포넌트
 * @param {Object} props - 컴포넌트 props
 * @param {string} props.resultId - 결과 ID
 * @param {number} props.initialSimilarity - 초기 유사도 값 (ResultItem에서 전달받음)
 * @param {Function} props.onBack - 뒤로 가기 클릭 시 콜백
 * @returns {JSX.Element} 결과 상세 정보 컴포넌트
 */
const ResultDetails = ({ resultId, initialSimilarity = 0, onBack }) => {
  const [details, setDetails] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    const fetchDetails = async () => {
      try {
        setLoading(true);
        const data = await getResultDetails(resultId);
        // API 응답과 초기 유사도를 합쳐서 상태 설정
        setDetails({ ...data, similarity: initialSimilarity }); 
        setError(null);
      } catch (err) {
        setError('상세 정보를 불러오는데 실패했습니다.');
        console.error('Error fetching result details:', err);
      } finally {
        setLoading(false);
      }
    };

    if (resultId) {
      fetchDetails();
    }
  }, [resultId, initialSimilarity]); // initialSimilarity 의존성 추가

  if (loading) {
    return (
      <div className="result-details-container loading">
        <div className="spinner"></div>
        <p>상세 정보를 불러오는 중...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="result-details-container error">
        <p className="error-message">{error}</p>
        <button className="back-btn" onClick={onBack}>
          결과 목록으로 돌아가기
        </button>
      </div>
    );
  }

  if (!details) {
    return null;
  }

  // 백엔드 응답 구조에 맞게 직접 필드 접근 (image_url 추가)
  const { 
    breed = '알 수 없음', 
    color = '정보 없음',
    features = '정보 없음',
    source = '정보 없음',
    has_mask = false,
    has_bbox = false,
    similarity, // useEffect에서 설정됨
    age_group = '성체',
    animal_type = '기타 동물',
    image_url = null // image_url 추가
  } = details;

  const proxiedImageUrl = image_url; // 직접 URL 사용

  return (
    <div className="result-details-container">
      <button className="back-btn" onClick={onBack}>
        &lt; 결과 목록으로 돌아가기
      </button>
      
      <h2>매칭 상세 정보</h2>
      
      {/* 상세 정보 이미지 표시 추가 */} 
      {proxiedImageUrl && (
        <div className="details-image-container">
          <img 
            src={proxiedImageUrl} 
            alt={`${breed} 상세 이미지`} 
            className="details-image"
            onError={(e) => { 
              e.target.style.display = 'none';
              const errorDiv = document.createElement('div');
              errorDiv.textContent = '이미지 로드 실패';
              errorDiv.className = 'image-load-error';
              e.target.parentNode.appendChild(errorDiv);
            }}
          />
        </div>
      )}
       {!proxiedImageUrl && (
        <div className="details-image-container placeholder">
          <span>이미지 없음</span>
        </div>
      )}

      <div className="details-content">
        {/* 유사도 표시 섹션 (기존 위치 또는 이미지 아래로 이동 가능) */}
        <div className="details-section similarity-display">
          <h3>유사도 분석</h3>
          <div className="similarity-section">
            <div className="similarity-bar-container">
              <span className="similarity-label">전체 유사도:</span>
              <div className="similarity-bar-wrapper">
                <div 
                  className="similarity-bar"
                  style={{ width: `${(similarity * 100).toFixed(1)}%` }}
                />
              </div>
              <span className="similarity-value">{`${(similarity * 100).toFixed(1)}%`}</span>
            </div>
            {/* 필요 시 추가적인 유사도 분석 정보 표시 */}
          </div>
        </div>
        
        <div className="details-section">
          <h3>기본 정보</h3>
          {/* 기존 테이블 정보 */}
          <table className="details-table">
            <tbody>
              <tr>
                <td>ID:</td>
                <td>{details.id || '정보 없음'}</td>
              </tr>
              <tr>
                <td>동물:</td>
                <td>{animal_type}</td>
              </tr>
              <tr> 
                <td>품종:</td>
                <td>{breed}</td>
              </tr>
              <tr>
                <td>색상:</td>
                <td>{color}</td>
              </tr>
              <tr>
                <td>특징:</td>
                <td>{features}</td>
              </tr>
              <tr>
                <td>연령:</td>
                <td>{age_group}</td>
              </tr>
              <tr>
                <td>소스:</td>
                <td>{source}</td>
              </tr>
              {details.original_path && ( // original_path 추가 (선택적 표시)
                <tr>
                  <td>원본 경로:</td>
                  {/* 보안상 전체 경로는 숨기고 파일명만 표시하는 것을 권장 */}
                  <td>{details.original_path.split(/[\\/]/).pop()}</td>
                </tr>
              )}
              {has_mask && (
                <tr>
                  <td>마스크 적용:</td>
                  <td>예</td>
                </tr>
              )}
              {has_bbox && (
                <tr>
                  <td>바운딩 박스 적용:</td>
                  <td>예</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>

        {/* 필요 시 추가적인 상세 정보 섹션 */}
        
      </div>
    </div>
  );
};

/**
 * 검색 결과 표시 컴포넌트
 * @param {Object} props - 컴포넌트 props
 * @param {Array} props.results - 검색 결과 배열
 * @param {number} props.processingTime - 처리 시간 (ms)
 * @param {string} props.searchType - 검색 유형 ('local' 또는 'public')
 * @returns {JSX.Element} 검색 결과 표시 컴포넌트
 */
const ResultView = ({ results, processingTime, searchType = 'local' }) => {
  const [selectedResultId, setSelectedResultId] = useState(null);
  const [selectedSimilarity, setSelectedSimilarity] = useState(0); // 유사도 상태 추가
  const [isViewingDetails, setIsViewingDetails] = useState(false); // 상세 정보 화면 표시 상태

  // 상세 정보 보기 핸들러 (로컬 DB)
  const handleViewDetails = (resultId, similarity) => {
    setSelectedResultId(resultId);
    setSelectedSimilarity(similarity); // 유사도 설정
    setIsViewingDetails(true);
  };

  // 목록으로 돌아가기 핸들러 (로컬 DB)
  const handleBack = () => {
    setIsViewingDetails(false);
    setSelectedResultId(null);
    setSelectedSimilarity(0); // 유사도 초기화
  };

  // 검색 결과가 없거나 비어있는 경우
  if (!results || results.length === 0) {
    return (
      <div className="results-container no-results">
        <p>검색 결과가 없습니다.</p>
      </div>
    );
  }

  // 상세 정보 화면 또는 공공 API 상세 정보 화면을 보여주는 경우
  if (isViewingDetails && selectedResultId) {
    return (
      <ResultDetails 
        resultId={selectedResultId} 
        initialSimilarity={selectedSimilarity} // 유사도 전달
        onBack={handleBack} 
      />
    );
  }
  
  const resultTitle = searchType === 'public' 
    ? "공공 API 유기동물 검색 결과"
<<<<<<< HEAD
    : "실종 동물 찾기 결과";
=======
    : "나의 반려동물 찾기 결과";
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

  return (
    <div className="results-container">
      <div className="results-header">
        <h2>{resultTitle}</h2>
<<<<<<< HEAD
        {/* {processingTime !== null && (
          <p className="processing-time">
            처리 시간: {processingTime.toFixed(2)} ms
          </p>
        )} */}
=======
        {processingTime !== null && (
          <p className="processing-time">
            처리 시간: {processingTime.toFixed(2)} ms
          </p>
        )}
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
      </div>
      <div className="results-grid">
        {results.map((result, index) => (
          <ResultItem 
            key={index} 
            result={result} 
            onViewDetails={handleViewDetails}
            searchType={searchType}
          />
        ))}
      </div>
    </div>
  );
};

export default ResultView;
