import React, { useState } from 'react';
import ImageUpload from './ImageUpload';
import './AnimalRegistrationCard.css'; // CSS 파일도 생성 예정
import TextInput from './TextInput';
import Chip from '@mui/material/Chip';
import Stack from '@mui/material/Stack';
import TextField from '@mui/material/TextField';
import { AdapterDateFns } from '@mui/x-date-pickers/AdapterDateFns';
import { LocalizationProvider } from '@mui/x-date-pickers/LocalizationProvider';
import { DatePicker } from '@mui/x-date-pickers/DatePicker';
import ko from 'date-fns/locale/ko';

const AnimalRegistrationCard = ({
  onImageSelected,
  selectedImage,
  imagePreviewForUpload,
  isUploading,
  uploadedImageInfo,
  // TODO: 여기에 동물 정보 필드 관련 props 추가 (상태와 핸들러 함수들)
  // 예:
  // animalName, setAnimalName,
  // upkind, setUpkind, // (upkindnm)
  // kind, setKind, // (kindnm)
  // sex, setSex, // (sexcd)
  // color, setColor, // (colorcd)
  // neutered, setNeutered, // (neuteryn)
  // specialMark, setSpecialMark,
  // missingDate, setMissingDate,
  // missingLocation, setMissingLocation,
  // missingDetails, setMissingDetails,
  // handleSave, handleResetAll,
  isExpanded, // App.js에서 전달받은 확장 상태
  toggleExpand, // App.js에서 전달받은 확장 상태 토글 함수
  handleResetImage, // 부모로부터 이미지 초기화 함수를 prop으로 받습니다.
}) => {
  // isExpanded 상태를 더 이상 내부에서 관리하지 않습니다.
  // const [isExpanded, setIsExpanded] = useState(true);

  // toggleExpand 함수를 더 이상 내부에서 정의하지 않습니다.
  // const toggleExpand = () => {
  //   setIsExpanded(!isExpanded);
  // };

  // react-select 옵션 정의 -> MUI Chip 옵션으로 변경
  const upkindOptions = [
    { key: 'dog', label: '개' },
    { key: 'cat', label: '고양이' },
    { key: 'etc', label: '기타' },
  ];

  const sexOptions = [
    { key: 'male', label: '수컷' },
    { key: 'female', label: '암컷' },
    { key: 'unknown', label: '미상' },
  ];

  const colorOptions = [
    { key: 'white', label: '흰색' },
    { key: 'black', label: '검정' },
    { key: 'grey', label: '회색' },
    { key: 'brown', label: '갈색' },
    { key: 'yellow', label: '노랑' },
    { key: 'orange', label: '주황' },
    { key: 'cream', label: '크림' },
    { key: 'darkbrown', label: '고동' },
    { key: 'beige', label: '베이지' },
  ];

  const neuterOptions = [
    { key: 'yes', label: '예' },
    { key: 'no', label: '아니오' },
  ];

  // TODO: 아래 value 및 onChange는 App.js에서 상태 관리 후 props로 받아야 합니다.
  // 임시로 useState를 사용하여 각 컴포넌트의 동작을 확인합니다. (나중에 제거 또는 App.js로 이전)
  const [animalName, setAnimalName] = useState('');
  const [kind, setKind] = useState('');
  const [specialMark, setSpecialMark] = useState('');
  const [missingLocation, setMissingLocation] = useState('');
  const [missingDetails, setMissingDetails] = useState('');

  const [selectedUpkind, setSelectedUpkind] = useState(''); // 단일 선택으로 변경
  const [selectedSex, setSelectedSex] = useState(''); // 단일 선택
  const [selectedColors, setSelectedColors] = useState([]); // 다중 선택 유지 (Chip은 여러 개 선택 가능)
  const [selectedNeuter, setSelectedNeuter] = useState(''); // 단일 선택
  const [selectedMissingDate, setSelectedMissingDate] = useState(new Date()); // 초기값으로 오늘 날짜 설정

  // 전체 초기화 핸들러
  const handleResetAll = () => {
    // 텍스트 입력 필드 초기화
    setAnimalName('');
    setKind('');
    setSpecialMark('');
    setMissingLocation('');
    setMissingDetails('');

    // MUI Chip 선택 필드 초기화
    setSelectedUpkind(''); // 단일 선택 초기화
    setSelectedSex('');    // 단일 선택 초기화
    setSelectedColors([]); // 다중 선택 초기화
    setSelectedNeuter(''); // 단일 선택 초기화

    // MUI DatePicker 초기화
    setSelectedMissingDate(new Date()); // 또는 null

    // 이미지 상태 초기화 (부모로부터 받은 prop 함수 호출)
    if (handleResetImage) {
      handleResetImage();
    }

    console.log("모든 입력 필드 및 이미지 상태 초기화 완료"); // 디버깅 로그
  };

  // MUI Chip 클릭 핸들러 (단일 선택용)
  const handleChipClick = (setter, value) => {
    setter(prevValue => (prevValue === value ? '' : value)); // 이미 선택된 칩을 다시 클릭하면 선택 해제
  };

  // MUI Chip 클릭 핸들러 (다중 선택용 - 색상)
  const handleColorChipClick = (colorKey) => {
    setSelectedColors(prevColors =>
      prevColors.includes(colorKey)
        ? prevColors.filter(c => c !== colorKey)
        : [...prevColors, colorKey]
    );
  };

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
          {/* TODO: TextInput 및 새로운 태그 선택, 날짜 선택 컴포넌트 추가 */}
          {/* 동물 이름 필드: 라벨과 입력칸을 좌우로 배치 */}
          <div className="form-field">
            <label className="form-label">동물 이름:</label>
            <TextField
              fullWidth
              margin="dense"
              placeholder="예: 보리"
              value={animalName} // 임시 상태 연결
              onChange={(e) => setAnimalName(e.target.value)} // 임시 핸들러
              sx={{ backgroundColor: '#f5f5f5' }}
            />
          </div>
          <div className="form-field">
            <label className="form-label">품종:</label>
            <TextField
              fullWidth
              margin="dense"
              placeholder="예: 말티즈"
              value={kind} // 임시 상태 연결
              onChange={(e) => setKind(e.target.value)} // 임시 핸들러
              sx={{ backgroundColor: '#f5f5f5' }}
            />
          </div>

          <div className="form-field form-field-chip-select">
            <label className="form-label">동물 종류:</label>
            <Stack direction="row" spacing={1}>
              {upkindOptions.map((option) => (
                <Chip
                  key={option.key}
                  label={option.label}
                  clickable
                  color={selectedUpkind === option.key ? "primary" : "default"}
                  onClick={() => handleChipClick(setSelectedUpkind, option.key)}
                />
              ))}
            </Stack>
          </div>

          <div className="form-field form-field-chip-select">
            <label className="form-label">성별:</label>
            <Stack direction="row" spacing={1}>
              {sexOptions.map((option) => (
                <Chip
                  key={option.key}
                  label={option.label}
                  clickable
                  color={selectedSex === option.key ? "primary" : "default"}
                  onClick={() => handleChipClick(setSelectedSex, option.key)}
                />
              ))}
            </Stack>
          </div>

          <div className="form-field form-field-chip-select">
            <label className="form-label">털 색깔:</label>
            <Stack direction="row" spacing={1} sx={{ flexWrap: 'wrap' }}>
              {colorOptions.map((option) => (
                <Chip
                  key={option.key}
                  label={option.label}
                  clickable
                  color={selectedColors.includes(option.key) ? "primary" : "default"}
                  onClick={() => handleColorChipClick(option.key)}
                  sx={{ marginBottom: '8px' }} // Chip 간 간격 확보
                />
              ))}
            </Stack>
          </div>

          <div className="form-field form-field-chip-select">
            <label className="form-label">중성화 여부:</label>
            <Stack direction="row" spacing={1}>
              {neuterOptions.map((option) => (
                <Chip
                  key={option.key}
                  label={option.label}
                  clickable
                  color={selectedNeuter === option.key ? "primary" : "default"}
                  onClick={() => handleChipClick(setSelectedNeuter, option.key)}
                />
              ))}
            </Stack>
          </div>

          <div className="form-field">
            <label className="form-label">특징:</label>
            <TextField
              fullWidth
              margin="dense"
              placeholder="예: 오른쪽 눈가에 작은 점이 있어요."
              multiline
              rows={4} // 적절한 높이 설정
              value={specialMark} // 임시 상태 연결
              onChange={(e) => setSpecialMark(e.target.value)} // 임시 핸들러
              sx={{ backgroundColor: '#f5f5f5' }}
            />
          </div>

          <div className="form-field">
            <label className="form-label">실종/발견 날짜:</label>
            <LocalizationProvider dateAdapter={AdapterDateFns} adapterLocale={ko}>
              <DatePicker
                label="날짜 선택"
                value={selectedMissingDate}
                onChange={(newValue) => {
                  setSelectedMissingDate(newValue);
                }}
                renderInput={(params) => <TextField {...params} fullWidth margin="dense" helperText="날짜 형식: YYYY/MM/DD" />}
                inputFormat="yyyy/MM/dd"
                mask="____/__/__"
                PopperProps={{
                    placement: 'bottom-start', // 캘린더가 아래에 나타나도록 설정
                }}
              />
            </LocalizationProvider>
          </div>

          <div className="form-field">
            <label className="form-label">실종/발견 장소:</label>
            <TextField
              fullWidth
              margin="dense"
              placeholder="예: 강남역 3번 출구 앞"
              value={missingLocation} // 임시 상태 연결
              onChange={(e) => setMissingLocation(e.target.value)} // 임시 핸들러
              sx={{ backgroundColor: '#f5f5f5' }}
            />
          </div>
          <div className="form-field">
            <label className="form-label">실종 상황/세부 특징:</label>
            <TextField
              fullWidth
              margin="dense"
              placeholder="예: 산책 중에 목줄이 풀렸어요. 사람을 잘 따릅니다."
              multiline
              rows={4} // 적절한 높이 설정
              value={missingDetails} // 임시 상태 연결
              onChange={(e) => setMissingDetails(e.target.value)} // 임시 핸들러
              sx={{ backgroundColor: '#f5f5f5' }}
            />
          </div>

          {/* 
            TODO: Tag Select 필드 및 Calendar Picker 필드 추가
            upkindnm (동물 종류): Tag Select ("개", "고양이", "기타") - 완료
            sexcd (성별): Tag Select (수컷, 암컷, 미상) - 완료
            colorcd (털 색깔): Tag Select (흰색, 검정, 회색, 갈색, 노랑, 주황, 크림, 고동, 베이지) - 완료
            neuteryn (중성화 여부): Tag Select (예, 아니오) - 완료
            missing_date (실종/발견 날짜): Calendar Picker - 완료
          */}

          <div className="form-actions">
            <button type="button" /* onClick={handleSave} */ className="save-button">저장</button>
            <button type="button" onClick={handleResetAll} className="reset-all-button">전체 초기화</button>
          </div>
        </div>
      )}
    </div>
  );
};

export default AnimalRegistrationCard; 