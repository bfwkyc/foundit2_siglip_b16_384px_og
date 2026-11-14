import React, { useRef, useState } from "react";
import "./ImageUpload.css";

const ACCEPTED_FILE_TYPES = new Set(["image/png", "image/jpg", "image/jpeg"]);
const ACCEPT_ATTRIBUTE = "image/png,image/jpg,image/jpeg";

const calculateFileHash = async (file) => {
  const buffer = await file.arrayBuffer();
  const digest = await window.crypto.subtle.digest("SHA-256", buffer);
  return Array.from(new Uint8Array(digest))
    .map((byte) => byte.toString(16).padStart(2, "0"))
    .join("");
};

const validateImageFile = (file) =>
  new Promise((resolve) => {
    if (!file || !ACCEPTED_FILE_TYPES.has(file.type)) {
      resolve("PNG, JPG, JPEG 형식만 지원합니다.");
      return;
    }

    const objectUrl = URL.createObjectURL(file);
    const image = new Image();
    image.onload = () => {
      URL.revokeObjectURL(objectUrl);
      resolve(null);
    };
    image.onerror = () => {
      URL.revokeObjectURL(objectUrl);
      resolve("손상된 이미지입니다.");
    };
    image.src = objectUrl;
  });

const ImageUpload = ({
  primaryFile,
  secondaryFile,
  primaryPreviewUrl,
  secondaryPreviewUrl,
  primaryError,
  secondaryError,
  onPrimarySelected,
  onSecondarySelected,
  onPrimaryDelete,
  onSecondaryDelete,
  isLoading,
}) => {
  const [dragActive, setDragActive] = useState(null);
  const [activeImageIndex, setActiveImageIndex] = useState(0);
  const galleryRef = useRef(null);
  const primaryInputRef = useRef(null);
  const secondaryInputRef = useRef(null);

  const setFileInputValue = (inputRef) => {
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  const reportError = (role, message) => {
    if (role === "primary") {
      onPrimarySelected(null, message);
    } else {
      onSecondarySelected(null, message);
    }
  };

  const processPrimaryFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;

    const selectedFiles = primaryFile ? files.slice(0, 1) : files.slice(0, 2);
    const primaryValidationError = await validateImageFile(selectedFiles[0]);

    if (primaryValidationError) {
      reportError("primary", primaryValidationError);
      if (!primaryFile) {
        onSecondarySelected(null, "첫 번째 이미지를 먼저 선택해주세요.");
      }
      return;
    }

    console.info("[ImageUpload] role=primary validation=passed");
    onPrimarySelected(selectedFiles[0], null);

    if (!primaryFile && selectedFiles[1]) {
      const secondaryValidationError = await validateImageFile(
        selectedFiles[1],
      );
      if (secondaryValidationError) {
        reportError("secondary", secondaryValidationError);
        return;
      }

      console.info("[ImageUpload] role=secondary validation=passed");
      const [primaryHash, secondaryHash] = await Promise.all([
        calculateFileHash(selectedFiles[0]),
        calculateFileHash(selectedFiles[1]),
      ]);

      if (primaryHash === secondaryHash) {
        reportError("secondary", "첫 번째 이미지와 동일한 이미지입니다.");
        return;
      }

      onSecondarySelected(selectedFiles[1], null);
    } else if (files.length > selectedFiles.length) {
      reportError("secondary", "이미지는 최대 2장까지 선택할 수 있습니다.");
    }
  };

  const processSecondaryFiles = async (fileList) => {
    const files = Array.from(fileList || []);
    if (files.length === 0) return;

    const candidates = files.slice(0, 2);
    let validFile = null;
    let validFileIndex = -1;
    let firstError = null;

    for (const [index, file] of candidates.entries()) {
      const validationError = await validateImageFile(file);
      if (!validationError) {
        validFile = file;
        validFileIndex = index;
        break;
      }
      if (!firstError) {
        firstError = validationError;
      }
    }

    if (!validFile) {
      reportError("secondary", firstError || "이미지를 선택해주세요.");
      return;
    }

    console.info("[ImageUpload] role=secondary validation=passed");
    if (primaryFile) {
      const [primaryHash, secondaryHash] = await Promise.all([
        calculateFileHash(primaryFile),
        calculateFileHash(validFile),
      ]);

      if (primaryHash === secondaryHash) {
        reportError("secondary", "첫 번째 이미지와 동일한 이미지입니다.");
        return;
      }
    }

    let selectionMessage = null;
    if (files.length > 1 && validFileIndex === 0) {
      selectionMessage = "두 번째 파일은 사용하지 않았습니다.";
    } else if (files.length > 1 && validFileIndex === 1) {
      selectionMessage = "첫 번째 파일이 잘못되어 두 번째 파일을 사용했습니다.";
    }

    onSecondarySelected(validFile, selectionMessage);
  };

  const handleFiles = (role, fileList) => {
    if (role === "primary") {
      processPrimaryFiles(fileList);
    } else if (primaryFile) {
      processSecondaryFiles(fileList);
    } else {
      onSecondarySelected(null, "먼저 첫 번째 이미지를 선택해주세요.");
      primaryInputRef.current?.click();
    }
  };

  const handleDrag = (event, role) => {
    event.preventDefault();
    event.stopPropagation();
    if (event.type === "dragleave") {
      setDragActive(null);
    } else {
      setDragActive(role);
    }
  };

  const handleDrop = (event, role) => {
    event.preventDefault();
    event.stopPropagation();
    setDragActive(null);
    handleFiles(role, event.dataTransfer.files);
  };

  const handleInputChange = (event, role, inputRef) => {
    event.preventDefault();
    handleFiles(role, event.target.files);
    setFileInputValue(inputRef);
  };

  const handleGalleryScroll = () => {
    const gallery = galleryRef.current;
    if (!gallery || gallery.clientWidth === 0) return;
    setActiveImageIndex(Math.round(gallery.scrollLeft / gallery.clientWidth));
  };

  const scrollToImage = (index) => {
    galleryRef.current?.scrollTo({
      left: galleryRef.current.clientWidth * index,
      behavior: "smooth",
    });
    setActiveImageIndex(index);
  };

  const renderCard = (role) => {
    const isPrimary = role === "primary";
    const previewUrl = isPrimary ? primaryPreviewUrl : secondaryPreviewUrl;
    const error = isPrimary ? primaryError : secondaryError;
    const isDisabled = !isPrimary && !primaryFile;
    const inputRef = isPrimary ? primaryInputRef : secondaryInputRef;
    const onDelete = isPrimary ? onPrimaryDelete : onSecondaryDelete;

    return (
      <div
        className={`image-upload-card ${isDisabled ? "is-disabled" : ""} ${dragActive === role ? "drag-active" : ""}`}
        onDragEnter={(event) => !isDisabled && handleDrag(event, role)}
        onDragLeave={(event) => !isDisabled && handleDrag(event, role)}
        onDragOver={(event) => !isDisabled && handleDrag(event, role)}
        onDrop={(event) => !isDisabled && handleDrop(event, role)}
        onClick={() => {
          if (isDisabled) {
            onSecondarySelected(null, "먼저 첫 번째 이미지를 선택해주세요.");
          } else {
            inputRef.current?.click();
          }
        }}
      >
        {isLoading ? (
          <div className="loading-indicator">
            <div className="spinner"></div>
            <p>처리 중...</p>
          </div>
        ) : previewUrl ? (
          <div className="image-preview">
            <img
              src={previewUrl}
              alt={`${role} 미리보기`}
              onLoad={() =>
                console.info(`[ImageUpload] role=${role} image=loaded`)
              }
              onError={() =>
                console.error(`[ImageUpload] role=${role} image=load-failed`)
              }
            />
            <button
              type="button"
              className="delete-image-button"
              aria-label={`${role} 이미지 삭제`}
              onClick={(event) => {
                event.stopPropagation();
                onDelete();
              }}
            >
              ×
            </button>
          </div>
        ) : (
          <div className="upload-prompt">
            {isPrimary && (
              <>
                <p className="upload-prompt-headline">정면 사진을 선택해주세요</p>
                <p className="upload-prompt-reason">
                  얼굴이 잘 보일수록 더 잘 찾아요
                </p>
              </>
            )}
            <p>
              {isDisabled
                ? "먼저 첫 번째 이미지를 추가하세요."
                : `+ ${isPrimary ? "첫 번째" : "두 번째"} 이미지 추가`}
            </p>
            <small>
              {isPrimary ? (
                <>
                  최대 2장의 사진을 등록할 수 있습니다.
                  <br />
                  PNG, JPG, JPEG 형식만 지원합니다.
                </>
              ) : (
                "PNG, JPG, JPEG 형식만 지원합니다."
              )}
            </small>
          </div>
        )}
        {error && <p className="image-upload-error">{error}</p>}
      </div>
    );
  };

  return (
    <div className="image-upload-container">
      <div
        ref={galleryRef}
        className="image-upload-gallery"
        onScroll={handleGalleryScroll}
      >
        {renderCard("primary")}
        {renderCard("secondary")}
      </div>

      <div className="image-upload-indicators" aria-label="이미지 선택 위치">
        {[0, 1].map((index) => (
          <button
            type="button"
            key={index}
            className={activeImageIndex === index ? "active" : ""}
            aria-label={`${index + 1}번째 이미지 카드로 이동`}
            onClick={() => scrollToImage(index)}
          />
        ))}
      </div>

      <input
        ref={primaryInputRef}
        type="file"
        accept={ACCEPT_ATTRIBUTE}
        multiple={!primaryFile}
        onChange={(event) =>
          handleInputChange(event, "primary", primaryInputRef)
        }
        className="file-input"
      />
      <input
        ref={secondaryInputRef}
        type="file"
        accept={ACCEPT_ATTRIBUTE}
        onChange={(event) =>
          handleInputChange(event, "secondary", secondaryInputRef)
        }
        className="file-input"
      />
    </div>
  );
};

export default ImageUpload;
