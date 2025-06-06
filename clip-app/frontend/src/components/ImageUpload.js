import React, { useRef } from 'react';
import './ImageUpload.css';

/**
 * 이미지 업로드 컴포넌트
 * @param {Object} props - 컴포넌트 props
 * @param {Function} props.onImageSelected - 이미지 선택 시 호출될 콜백
 * @param {boolean} props.isLoading - 로딩 중 여부
 * @param {string | null} props.initialPreviewUrl - 부모로부터 전달받는 미리보기 URL
 * @returns {JSX.Element} 이미지 업로드 컴포넌트
 */
const ImageUpload = ({ onImageSelected, isLoading, initialPreviewUrl }) => {
  const [dragActive, setDragActive] = React.useState(false);
  const fileInputRef = useRef(null);

  /**
   * 드래그 이벤트 처리
   * @param {React.DragEvent} e - 드래그 이벤트
   */
  const handleDrag = (e) => {
    e.preventDefault();
    e.stopPropagation();
    
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  /**
   * 드롭 이벤트 처리
   * @param {React.DragEvent} e - 드롭 이벤트
   */
  const handleDrop = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFile(e.dataTransfer.files[0]);
    }
  };

  /**
   * 파일 선택 이벤트 처리
   * @param {React.ChangeEvent} e - 파일 선택 이벤트
   */
  const handleChange = (e) => {
    e.preventDefault();
    
    if (e.target.files && e.target.files[0]) {
      handleFile(e.target.files[0]);
    }
  };

  /**
   * 파일 처리
   * @param {File} file - 처리할 파일
   */
  const handleFile = (file) => {
    // 이미지 파일만 허용
    if (!file.type.match('image.*')) {
      alert('이미지 파일만 업로드할 수 있습니다.');
      return;
    }
    
    // 부모 컴포넌트에 파일 전달 (File 객체)
    // 상태 관리는 전적으로 부모(App.js)에게 위임합니다.
    if (onImageSelected) {
      onImageSelected(file);
    }
  };

  /**
   * 파일 인풋 클릭 이벤트 처리
   */
  const handleButtonClick = () => {
    fileInputRef.current.click();
  };

  /**
   * 이미지 리셋 처리
   */
  const handleReset = () => {
    if (onImageSelected) {
      onImageSelected(null); // 부모의 상태를 null로 업데이트하도록 요청
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = null; // 파일 입력 필드 자체의 값도 초기화
    }
  };

  return (
    <div className="image-upload-container">
      <div
        className={`image-upload-area ${dragActive ? 'drag-active' : ''} ${initialPreviewUrl ? 'has-preview' : ''}`}
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
        onClick={initialPreviewUrl ? undefined : handleButtonClick}
      >
        {isLoading ? (
          <div className="loading-indicator">
            <div className="spinner"></div>
            <p>처리 중...</p>
          </div>
        ) : initialPreviewUrl ? (
          <div className="image-preview">
            <img src={initialPreviewUrl} alt="Preview" />
            <button className="reset-button" onClick={handleReset}>
              초기화
            </button>
          </div>
        ) : (
          <div className="upload-prompt">
            <svg xmlns="http://www.w3.org/2000/svg" width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"></path>
              <polyline points="17 8 12 3 7 8"></polyline>
              <line x1="12" y1="3" x2="12" y2="15"></line>
            </svg>
            <p>이미지를 여기에 끌어다 놓거나 클릭하세요</p>
            <small>지원 형식: JPG, PNG, GIF</small>
          </div>
        )}
      </div>
      
      <input
        ref={fileInputRef}
        type="file"
        accept="image/*"
        onChange={handleChange}
        className="file-input"
      />
    </div>
  );
};

export default ImageUpload;
