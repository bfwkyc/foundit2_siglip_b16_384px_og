import React, { useState } from 'react';
import ImageUpload from './ImageUpload';
import './AnimalRegistrationCard.css'; // CSS 파일도 생성 예정

const AnimalRegistrationCard = ({
  onImageSelected,
  selectedImage,
  imagePreviewForUpload,
  isUploading,
  uploadedImageInfo,
  // TODO: 여기에 동물 정보 필드 관련 props 추가
  isExpanded, // App.js에서 전달받은 확장 상태
  toggleExpand, // App.js에서 전달받은 확장 상태 토글 함수
}) => {
  // isExpanded 상태를 더 이상 내부에서 관리하지 않습니다.
  // const [isExpanded, setIsExpanded] = useState(true);

  // toggleExpand 함수를 더 이상 내부에서 정의하지 않습니다.
  // const toggleExpand = () => {
  //   setIsExpanded(!isExpanded);
  // };

  return (
    <div className={`animal-registration-card ${isExpanded ? 'expanded' : ''}`}>
      <div className="card-header" onClick={toggleExpand}> {/* App.js에서 전달받은 toggleExpand 함수 사용 */}
        <h3>동물 정보 등록</h3>
        <button className="expand-button">
          {isExpanded ? '접기' : '펼치기'}
        </button>
      </div>

      {/* 이미지 업로드는 항상 표시 */}
      <div className="image-upload-section-in-card">
        <ImageUpload
          onImageSelected={onImageSelected}
          isLoading={isUploading} /* App.js의 isUploading 상태 사용 */
          initialPreviewUrl={imagePreviewForUpload} /* App.js의 imagePreviewForUpload 상태 사용 */
        />
      </div>

      {isExpanded && (
        <div className="animal-info-form">
          <p>여기에 동물 정보 입력 필드가 표시됩니다.</p>
          {/* TODO: TextInput 및 새로운 태그 선택, 날짜 선택 컴포넌트 추가 */}
          {/* 
            name (동물 이름): TextInput
            upkindnm (동물 종류): Tag Select ("개", "고양이", "기타")
            kindnm (품종): TextInput
            sexcd (성별): Tag Select (수컷, 암컷, 미상)
            colorcd (털 색깔): Tag Select (흰색, 검정, 회색, 갈색, 노랑, 주황, 크림, 고동, 베이지)
            neuteryn (중성화 여부): Tag Select (예, 아니오)
            specialmark (특징): TextInput (TextArea)
            missing_date (실종/발견 날짜): Calendar Picker
            missing_location (실종/발견 장소): TextInput
            missing_details (실종 상황/세부 특징): TextInput (TextArea)
          */}
          <div className="form-actions">
            <button type="button" /* onClick={handleSave} */ className="save-button">저장</button>
            <button type="button" /* onClick={handleResetAll} */ className="reset-all-button">전체 초기화</button>
          </div>
        </div>
      )}
    </div>
  );
};

export default AnimalRegistrationCard; 