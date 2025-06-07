import React, { useRef, useEffect, useState } from 'react';
import './ResultView.css'; // 경로는 이미 ResultView.css로 되어있음

const PublicApiResultDetails = ({ itemData, onBackToList }) => {
<<<<<<< HEAD
  console.log("PublicApiResultDetails rendered with itemData:", itemData); // itemData 상태 확인 로그 추가
=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  const galleryRef = useRef(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const [imagesToDisplay, setImagesToDisplay] = useState([]);

  // 컴포넌트 마운트 시 최상단으로 스크롤
  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
<<<<<<< HEAD
    console.log("PublicApiResultDetails useEffect triggered. itemData:", itemData); // useEffect 시작 로그 추가
    const availableImages = [];
    if (itemData && itemData.popfile1) availableImages.push({ key: 'popfile1', src: `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(itemData.popfile1)}` });
    if (itemData && itemData.popfile2) availableImages.push({ key: 'popfile2', src: `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(itemData.popfile2)}` });
    setImagesToDisplay(availableImages);
    setActiveIndex(0); // Reset active index when images change
    console.log('REACT_APP_BACKEND_URL in PublicApiResultDetails:', process.env.REACT_APP_BACKEND_URL);
  }, [itemData]);
=======
    const availableImages = [];
    if (itemData.popfile1) availableImages.push({ key: 'popfile1', src: `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(itemData.popfile1)}` });
    if (itemData.popfile2) availableImages.push({ key: 'popfile2', src: `${process.env.REACT_APP_BACKEND_URL}/api/image-proxy?url=${encodeURIComponent(itemData.popfile2)}` });
    setImagesToDisplay(availableImages);
    setActiveIndex(0); // Reset active index when images change
  }, [itemData.popfile1, itemData.popfile2, process.env.REACT_APP_BACKEND_URL]);
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de

  useEffect(() => {
    const galleryElement = galleryRef.current;
    if (!galleryElement || imagesToDisplay.length <= 1) {
      // No scroll needed or only one image, or no images
      return;
    }

    const handleScroll = () => {
      if (galleryElement) {
        // Assuming each item takes up the full width of the gallery in mobile view
        const itemWidth = galleryElement.scrollWidth / imagesToDisplay.length;
        const newActiveIndex = Math.round(galleryElement.scrollLeft / itemWidth);
        if (newActiveIndex !== activeIndex) {
          setActiveIndex(newActiveIndex);
        }
      }
    };

    // Debounce scroll handler for performance
    let scrollTimeout;
    const debouncedScrollHandler = () => {
      clearTimeout(scrollTimeout);
      scrollTimeout = setTimeout(handleScroll, 100); // Adjust delay as needed
    };

    galleryElement.addEventListener('scroll', debouncedScrollHandler);
    return () => {
      clearTimeout(scrollTimeout);
      galleryElement.removeEventListener('scroll', debouncedScrollHandler);
    };
  }, [imagesToDisplay, activeIndex]); // Include activeIndex to potentially re-bind if needed, though imagesToDisplay is key

  if (!itemData) {
    return null;
  }

  // 성별 코드 변환
  const getSexDisplay = (sexCd) => {
    if (sexCd === 'M') return '수컷';
    if (sexCd === 'F') return '암컷';
    if (sexCd === 'Q') return '미상';
    return sexCd; // 코드가 없는 경우 그대로 표시
  };

  // 중성화 여부 코드 변환
  const getNeuterDisplay = (neuterYn) => {
    if (neuterYn === 'Y') return '예';
    if (neuterYn === 'N') return '아니오';
    if (neuterYn === 'U') return '미상';
    return neuterYn; // 코드가 없는 경우 그대로 표시
  };

  return (
    // result-details-container 클래스를 사용하여 전체적인 스타일 통일
    <div className="result-details-container">
      <button className="back-btn" onClick={onBackToList}>
        &lt; 결과 목록으로 돌아가기
      </button>
      
      <h2>공공 API 상세 정보</h2> {/* 제목 수정 */}
      
      {/* details-content 와 그 하위 구조는 기존 ResultDetails와 유사하게 유지 */}
      <div className="details-content">
        {/* responsive-image-gallery 클래스를 가진 div로 두 이미지 컨테이너를 감쌉니다. */}
        <div className="responsive-image-gallery" ref={galleryRef}>
          {imagesToDisplay.map((img, index) => (
            <div className="details-image-container" key={img.key} data-index={index}>
<<<<<<< HEAD
              <img 
                src={img.src} 
                alt={`동물 이미지 ${index + 1}`} 
                className="details-image"
                onError={(e) => {
                  console.error(`Image load failed for src: ${img.src}`, e);
                  e.target.style.display = 'none'; // 이미지를 숨김
                  const errorDiv = e.target.parentNode.querySelector('.image-load-error-placeholder');
                  if (errorDiv) {
                    errorDiv.style.display = 'flex'; // 에러 메시지 표시
                  } else {
                    const newErrorDiv = document.createElement('div');
                    newErrorDiv.textContent = '이미지를 표시할 수 없습니다.';
                    newErrorDiv.className = 'image-load-error-placeholder'; // 아래 CSS와 일치
                    newErrorDiv.style.display = 'flex';
                    newErrorDiv.style.justifyContent = 'center';
                    newErrorDiv.style.alignItems = 'center';
                    newErrorDiv.style.width = '100%';
                    newErrorDiv.style.height = '200px'; // 이미지 컨테이너 높이에 맞게 조절
                    newErrorDiv.style.border = '1px dashed #ccc';
                    newErrorDiv.style.color = '#888';
                    e.target.parentNode.appendChild(newErrorDiv);
                  }
                }}
              />
              {/* 에러 메시지를 위한 플레이스홀더 (초기에는 숨김) */}
              <div className="image-load-error-placeholder" style={{display: 'none', justifyContent: 'center', alignItems: 'center', width: '100%', height: '200px', border: '1px dashed #ccc', color: '#888'}}>
                이미지를 표시할 수 없습니다.
              </div>
=======
              <img src={img.src} alt={`동물 이미지 ${index + 1}`} className="details-image" />
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
            </div>
          ))}
          {imagesToDisplay.length === 0 && (
            <div className="details-image-container placeholder" style={{width: '100%', minWidth: '100%'}}> 
              <span>이미지 없음</span>
            </div>
          )}
        </div>

        {imagesToDisplay.length > 1 && ( // Only show indicators if more than one image
          <div className="swipe-indicators">
            {imagesToDisplay.map((img, index) => (
              <span
                key={img.key}
                className={`indicator-dot ${activeIndex === index ? 'active' : ''}`}
              ></span>
            ))}
          </div>
        )}

        {/* details-section 과 details-table을 사용하여 정보 표시 */}
        <div className="details-section">
          <h3>기본 정보</h3>
          <table className="details-table">
            <tbody>
              <tr><td>발견일:</td><td>{itemData.happendt}</td></tr>
              <tr><td>발견장소:</td><td>{itemData.happenplace}</td></tr>
              <tr><td>동물종류:</td><td>{itemData.upkindnm}</td></tr>
              <tr><td>나이:</td><td>{itemData.age}</td></tr>
              <tr><td>색상:</td><td>{itemData.colorcd}</td></tr>
              <tr><td>품종:</td><td>{itemData.kindnm}</td></tr>
              <tr><td>성별:</td><td>{getSexDisplay(itemData.sexcd)}</td></tr>
              <tr><td>중성화 여부:</td><td>{getNeuterDisplay(itemData.neuteryn)}</td></tr>
              <tr><td>체중:</td><td>{itemData.weight}</td></tr>
              <tr><td>특징:</td><td>{itemData.specialmark}</td></tr>
<<<<<<< HEAD
=======
              <tr><td>공고번호:</td><td>{itemData.noticeno}</td></tr>
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
              <tr><td>공고 시작일:</td><td>{itemData.noticesdt}</td></tr>
              <tr><td>공고 종료일:</td><td>{itemData.noticeedt}</td></tr>
              <tr><td>상태:</td><td>{itemData.processstate}</td></tr>
              <tr><td>보호소 이름:</td><td>{itemData.carenm}</td></tr>
              <tr><td>보호소 전화번호:</td><td>{itemData.caretel}</td></tr>
              <tr><td>보호소 주소:</td><td>{itemData.careaddr}</td></tr>
<<<<<<< HEAD
=======
              <tr><td>관할기관:</td><td>{itemData.orgnm}</td></tr>
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default PublicApiResultDetails; 