import React from "react";
import Chip from "@mui/material/Chip";
import Stack from "@mui/material/Stack";
import { ANIMAL_TYPE_OPTIONS, findAnimalTypeOption } from "../animalTypes";
import "./BreedSelector.css";

const darkSelectStyle = {
  backgroundColor: "#2c2c2c",
  color: "#e0e0e0",
  border: "1px solid #444",
  borderRadius: "4px",
  padding: "8px 12px",
};

// 축종 확인 → 품종 고르기. 상태는 부모(useBreedSelection)가 갖고, 이 컴포넌트는 그리기만 한다.
// 화면에 점수나 묶음 제목은 내보내지 않는다(기획 §12.2).
const BreedSelector = ({
  imageState, // 'none' | 'analyzing' | 'failed' | 'ready'
  analysisError,
  onRetryAnalysis,
  aiAnimalType, // 업로드 응답의 AI 추천 축종 (없으면 null)
  animalType,
  onSelectAnimalType,
  candidates,
  candidateStatus,
  onRetryCandidates,
  breed,
  onToggleCandidate,
  breedList,
  breedListStatus,
  onSelectManualBreed,
  onRetryBreedList,
  disabled,
  isDarkMode,
}) => {
  const canChoose = imageState === "ready" && !disabled;
  const aiOption = findAnimalTypeOption(aiAnimalType);

  const renderTypeHint = () => {
    if (imageState === "none") {
      return "사진을 올리면 AI가 축종 후보를 먼저 알려 줍니다.";
    }
    if (imageState === "analyzing") {
      return "사진을 분석하는 중입니다…";
    }
    if (imageState === "failed") {
      return null;
    }
    if (!aiOption) {
      return "AI가 축종을 추천하지 못했어요. 맞는 축종을 눌러 확인해 주세요.";
    }
    if (!animalType) {
      return `AI가 보기엔 '${aiOption.label}'일 가능성이 높아요. 맞는 축종을 눌러 확인해 주세요.`;
    }
    if (animalType !== aiOption.key) {
      return `AI 추천(${aiOption.label})과 다르게 선택하셨어요. 선택하신 대로 진행하고, 두 값은 따로 저장합니다.`;
    }
    return "AI 추천과 같은 축종으로 확인하셨어요.";
  };

  const renderBreedBlock = () => {
    if (!animalType) {
      return (
        <div className="breed-selector-box is-muted">
          축종을 먼저 확인하면 품종 후보를 보여 드려요.
        </div>
      );
    }
    if (animalType === "other") {
      return (
        <div className="breed-selector-box is-muted">
          기타 축종은 품종 없이, 사진이 비슷한 순서로 찾아요.
        </div>
      );
    }

    const manualValue =
      breed && !candidates.some((item) => item.breed_code === breed.breed_code)
        ? breed.breed_code
        : "";

    return (
      <>
        {candidateStatus === "loading" && (
          <div aria-busy="true">
            <div className="breed-selector-skeletons">
              <span className="breed-selector-skeleton" />
              <span className="breed-selector-skeleton" />
              <span className="breed-selector-skeleton" />
            </div>
            <p className="breed-selector-hint">후보를 찾는 중입니다…</p>
          </div>
        )}

        {candidateStatus === "failed" && (
          <div className="breed-selector-box is-warn" role="status">
            품종 추천을 불러오지 못했어요. 아래에서 직접 고르거나, 그대로
            검색하셔도 됩니다.{" "}
            <button
              type="button"
              className="breed-selector-link"
              onClick={onRetryCandidates}
              disabled={disabled}
            >
              다시 시도
            </button>
          </div>
        )}

        {candidateStatus === "ready" && (
          <div className="breed-selector-field">
            <span className="breed-selector-label">가능성이 높은 후보</span>
            <Stack direction="row" spacing={1} sx={{ flexWrap: "wrap", rowGap: 1 }}>
              {candidates.map((item, index) => {
                const selected = breed?.breed_code === item.breed_code;
                return (
                  <Chip
                    key={item.breed_code}
                    clickable
                    disabled={disabled}
                    color={selected ? "primary" : "default"}
                    aria-pressed={selected}
                    onClick={() => onToggleCandidate(item)}
                    label={
                      <>
                        <span className="breed-selector-num">{index + 1}</span>
                        {item.name_ko}
                      </>
                    }
                  />
                );
              })}
            </Stack>
          </div>
        )}

        <div className="breed-selector-field">
          <label htmlFor="breed_manual" className="breed-selector-label">
            다른 품종을 직접 고르기
          </label>
          <select
            id="breed_manual"
            name="breed_manual"
            value={manualValue}
            onChange={(event) => onSelectManualBreed(event.target.value)}
            disabled={disabled || breedListStatus !== "ready"}
            style={isDarkMode ? darkSelectStyle : {}}
            className="search-option-field rounded border px-3 py-2 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <option value="">
              {breedListStatus === "loading"
                ? "목록을 불러오는 중…"
                : breedListStatus === "failed"
                  ? "목록을 불러오지 못했어요"
                  : "선택 안 함"}
            </option>
            {breedList.map((item) => (
              <option key={item.breed_code} value={item.breed_code}>
                {item.name_ko}
              </option>
            ))}
          </select>
          {breedListStatus === "failed" && (
            <p className="breed-selector-hint">
              품종 목록을 불러오지 못했어요.{" "}
              <button
                type="button"
                className="breed-selector-link"
                onClick={onRetryBreedList}
                disabled={disabled}
              >
                다시 시도
              </button>
            </p>
          )}
        </div>

        <p className="breed-selector-hint">
          여기서 확인한 축종·품종은 위 등록 카드의 저장에도 같이 쓰입니다. 따로
          입력하지 않습니다.
        </p>
      </>
    );
  };

  return (
    <div className="breed-selector">
      <div className="breed-selector-field">
        <span className="breed-selector-label" id="animal-type-label">
          축종 확인
        </span>
        <Stack
          direction="row"
          spacing={1}
          sx={{ flexWrap: "wrap", rowGap: 1 }}
          role="group"
          aria-labelledby="animal-type-label"
        >
          {ANIMAL_TYPE_OPTIONS.map((option) => {
            const selected = animalType === option.key;
            return (
              <Chip
                key={option.key}
                clickable
                disabled={!canChoose}
                color={selected ? "primary" : "default"}
                aria-pressed={selected}
                onClick={() => onSelectAnimalType(option.key)}
                label={
                  <>
                    {option.label}
                    {aiOption?.key === option.key && (
                      <span className="breed-selector-tag">AI 추천</span>
                    )}
                  </>
                }
              />
            );
          })}
        </Stack>
        {imageState === "failed" && (
          <div className="breed-selector-box is-warn" role="status">
            {analysisError || "사진을 분석하지 못했어요."}{" "}
            <button
              type="button"
              className="breed-selector-link"
              onClick={onRetryAnalysis}
              disabled={disabled}
            >
              다시 시도
            </button>
          </div>
        )}
        {renderTypeHint() && (
          <p className="breed-selector-hint" aria-busy={imageState === "analyzing"}>
            {renderTypeHint()}
          </p>
        )}
      </div>

      <div className="breed-selector-field">
        <span className="breed-selector-label">품종</span>
        {renderBreedBlock()}
      </div>
    </div>
  );
};

export default BreedSelector;
