<<<<<<< HEAD
import React, { useRef } from 'react';
=======
import React, { useState, useRef, useEffect } from 'react';
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
import './ImageUpload.css';

/**
 * 이미지 업로드 컴포넌트
 * @param {Object} props - 컴포넌트 props
 * @param {Function} props.onImageSelected - 이미지 선택 시 호출될 콜백
 * @param {boolean} props.isLoading - 로딩 중 여부
<<<<<<< HEAD
 * @param {string | null} props.initialPreviewUrl - 부모로부터 전달받는 미리보기 URL
 * @returns {JSX.Element} 이미지 업로드 컴포넌트
 */
const ImageUpload = ({ onImageSelected, isLoading, initialPreviewUrl }) => {
  const [dragActive, setDragActive] = React.useState(false);
  const fileInputRef = useRef(null);

=======
 * @param {string | null} props.initialPreviewUrl - 부모로부터 전달받는 초기 미리보기 URL
 * @returns {JSX.Element} 이미지 업로드 컴포넌트
 */
const ImageUpload = ({ onImageSelected, isLoading, initialPreviewUrl }) => {
  const [dragActive, setDragActive] = useState(false);
  const [previewUrl, setPreviewUrl] = useState(null);
  const fileInputRef = useRef(null);

  // initialPreviewUrl prop이 변경되면 내부 previewUrl 상태 업데이트
  useEffect(() => {
    setPreviewUrl(initialPreviewUrl);
  }, [initialPreviewUrl]);

>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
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
    
<<<<<<< HEAD
    // 부모 컴포넌트에 파일 전달 (File 객체)
    // 상태 관리는 전적으로 부모(App.js)에게 위임합니다.
    if (onImageSelected) {
      onImageSelected(file);
=======
    // App.js의 selectedImage를 업데이트하면 App.js의 useEffect가 imagePreviewForUpload를 업데이트하고,
    // 그것이 initialPreviewUrl prop을 통해 이 컴포넌트의 useEffect를 트리거하여 previewUrl을 설정합니다.
    // 따라서 여기서 setPreviewUrl을 직접 호출할 필요가 없을 수도 있지만,
    // 사용자가 파일을 선택했을 때 즉각적인 UI 피드백을 위해 남겨두는 것이 좋습니다.
    // FileReader는 비동기이므로, 즉시 URL.createObjectURL을 사용하거나, FileReader 완료 후 설정합니다.
    const reader = new FileReader();
    reader.onload = () => {
      setPreviewUrl(reader.result); // 파일 선택 즉시 로컬 미리보기 업데이트 (Base64)
    };
    reader.readAsDataURL(file);
    
    // 부모 컴포넌트에 파일 전달 (File 객체)
    if (onImageSelected) {
      onImageSelected(file); // App.js의 selectedImage 상태 업데이트 -> App.js의 useEffect 트리거
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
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
<<<<<<< HEAD
    if (onImageSelected) {
      onImageSelected(null); // 부모의 상태를 null로 업데이트하도록 요청
=======
    // setPreviewUrl(null); // 이 로직은 initialPreviewUrl prop을 통해 관리됨
    if (onImageSelected) {
      onImageSelected(null); // App.js의 selectedImage를 null로 -> App.js의 useEffect가 initialPreviewUrl을 null로 만들고 -> 이 컴포넌트의 useEffect가 previewUrl을 null로 만듬
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
    }
    if (fileInputRef.current) {
      fileInputRef.current.value = null; // 파일 입력 필드 자체의 값도 초기화
    }
  };

  return (
    <div className="image-upload-container">
      <div
<<<<<<< HEAD
        className={`image-upload-area ${dragActive ? 'drag-active' : ''} ${initialPreviewUrl ? 'has-preview' : ''}`}
=======
        className={`image-upload-area ${dragActive ? 'drag-active' : ''} ${previewUrl ? 'has-preview' : ''}`}
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
<<<<<<< HEAD
        onClick={initialPreviewUrl ? undefined : handleButtonClick}
=======
        onClick={previewUrl ? undefined : handleButtonClick}
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
      >
        {isLoading ? (
          <div className="loading-indicator">
            <div className="spinner"></div>
            <p>처리 중...</p>
          </div>
<<<<<<< HEAD
        ) : initialPreviewUrl ? (
          <div className="image-preview">
            <img src={initialPreviewUrl} alt="Preview" />
=======
        ) : previewUrl ? (
          <div className="image-preview">
            <img src={previewUrl} alt="Preview" />
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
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
