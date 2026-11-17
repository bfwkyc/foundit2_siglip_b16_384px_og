import axios from 'axios';

// 응답이 없을 때 기다리는 최대 시간(밀리초). 터널이 끊기면 요청이 끝없이 멈추고, 그동안 화면이 분석·추천 중 상태에 묶인다.
export const UPLOAD_TIMEOUT_MS = 120000; // 사진 올리기: 벡터 계산과 AI 축종까지 포함
export const BREED_API_TIMEOUT_MS = 30000; // 품종 후보·품종 목록

// API 클라이언트 인스턴스 (필요시 baseURL 설정)
// const apiClient = axios.create({
//   baseURL: 'http://localhost:5002', // 실제 백엔드 주소
// });

// 서버 상태 확인
export const checkHealth = async () => {
  console.log("checkHealth 호출");
  try {
    const response = await axios.get(`${process.env.REACT_APP_BACKEND_URL}/api/health`, {
      headers: { 'ngrok-skip-browser-warning': 'true' } 
    });
    return response.data; // 예: { status: 'healthy', device: 'cpu' }
  } catch (error) {
    console.error("서버 상태 확인 실패:", error);
    throw error;
  }
};

// 사용 가능한 모델 목록 로드
export const getModels = async () => {
  console.log("getModels 호출");
  const backendUrl = process.env.REACT_APP_BACKEND_URL;
  if (!backendUrl) {
    console.error("REACT_APP_BACKEND_URL is not defined. Please check your .env file and Vercel environment variables.");
    throw new Error("Backend URL is not configured.");
  }
  const apiUrl = `${backendUrl}/api/models`; // Ensure this is correct
  console.log(`Requesting models from: ${apiUrl}`);
  try {
    const response = await axios.get(apiUrl, {
      headers: { 'ngrok-skip-browser-warning': 'true' }
    });
    return response.data; // 예: { models: ['VIT-B-32', 'VIT-Large'], default: 'VIT-B-32' }
  } catch (error) {
    console.error("모델 목록 로드 실패:", error);
    throw error;
  }
};

// 이미지와 텍스트로 로컬 DB 검색 (기존 로직과 유사하게)
export const searchWithImageAndText = async (imageFile, textInput, modelName) => {
  console.log("searchWithImageAndText 호출", { imageFile, textInput, modelName });
  const formData = new FormData();
  if (imageFile) {
    formData.append('image', imageFile);
  }
  if (textInput) {
    formData.append('text', textInput);
  }
  if (modelName) { // 모델 이름도 함께 전송 (백엔드가 이를 처리한다면)
    formData.append('model_name', modelName);
  }

  try {
    // App.js에서 이미지를 서버로 보내는 /api/search 로직을 참고하여 일관성 있게 작성합니다.
    // 백엔드가 /api/search 또는 유사한 엔드포인트로 이 요청을 처리한다고 가정합니다.
    const response = await axios.post(`${process.env.REACT_APP_BACKEND_URL}/api/search`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
        'ngrok-skip-browser-warning': 'true'
      },
    });
    return response.data; // 예: { results: [...], processing_time_ms: ... }
  } catch (error) {
    console.error("로컬 DB 검색 실패:", error);
    if (error.response) {
        console.error('Error data:', error.response.data);
        console.error('Error status:', error.response.status);
        console.error('Error headers:', error.response.headers);
    } else if (error.request) {
        console.error('Error request:', error.request);
    } else {
        console.error('Error message:', error.message);
    }
    throw error;
  }
};

// 상세 결과 조회
export const getResultDetails = async (resultId) => {
    console.log("getResultDetails 호출, resultId:", resultId);
    if (!resultId) {
        console.error("getResultDetails: resultId가 제공되지 않았습니다.");
        throw new Error("유효한 결과 ID가 필요합니다.");
    }
    try {
        const response = await axios.get(`${process.env.REACT_APP_BACKEND_URL}/api/results/${resultId}`, {
          headers: { 'ngrok-skip-browser-warning': 'true' }
        });
        console.log("상세 결과 API 응답:", response.data);
        return response.data;
    } catch (error) {
        console.error("결과 조회 실패:", error);
        if (error.response) {
            console.error('Error data:', error.response.data);
            console.error('Error status:', error.response.status);
            console.error('Error headers:', error.response.headers);
        } else if (error.request) {
            console.error('Error request:', error.request);
        } else {
            console.error('Error message:', error.message);
        }
        throw error;
    }
};

// 공공 DB에서 유기동물 검색
export const searchPublicAnimals = async (
  embedding,
  sido,
  _clientThreshold,
  animalType,
  breedCodes,
  offset,
  pageToken,
) => {
  // const formData = new FormData(); // FormData를 사용하지 않음
  // formData.append('image', imageFile); // 이미지 파일 대신 임베딩 직접 전송
  
  const payload = {
    embedding: embedding, // 백엔드에서 받을 키 이름 (예: 'embedding')
  };

  // sido 값이 정의되어 있고 null이 아닐 때만 payload에 추가 (빈 문자열 ''도 유효한 값으로 전송)
  if (sido !== undefined && sido !== null) {
    payload.sido = sido; // 백엔드에서 받을 키 이름 (예: 'sido')
  }
  // animalType 값이 정의되어 있고 null이 아닐 때만 payload에 추가 (빈 문자열 ''도 유효한 값으로 전송)
  if (animalType !== undefined && animalType !== null) {
    payload.animal_type = animalType;
  }
  // 품종 우선순위: [사용자가 고른 품종, AI 후보…] 순서의 품종 코드. 비어 있으면 보내지 않는다(축종 전체를 이미지 유사도순으로).
  // 서버가 코드를 품종 묶음으로 바꿔 묶음 순서대로 결과를 다시 정렬한다. 점수·묶음 이름은 주고받지 않는다.
  if (Array.isArray(breedCodes) && breedCodes.length > 0) {
    payload.breed_codes = breedCodes;
  }
  // 더 불러오기(2026-11-17): 서버는 같은 검색을 다시 해 정렬한 뒤 offset번째부터 1,000개를 보낸다.
  // 첫 요청(0)은 보내지 않아 예전 요청 모양과 같다. 양의 정수일 때만 싣는다.
  if (Number.isInteger(offset) && offset > 0) {
    payload.offset = offset;
  }
  // 결과 기억(2026-11-18, 기획 261118_더불러오기_결과기억_기획.md): 첫 응답의 query_info.page_token을 함께 보내면
  // 서버는 기억해 둔 정렬 결과에서 바로 잘라 준다(DB를 다시 부르지 않음). 기억이 없으면 위 조건으로 다시 검색한다.
  // 비어 있지 않은 문자열일 때만 싣는다.
  if (typeof pageToken === "string" && pageToken.length > 0) {
    payload.page_token = pageToken;
  }

  try {
    // const response = await axios.post(`${process.env.REACT_APP_BACKEND_URL}/api/search_public_animals`, formData, { // FormData 대신 JSON 페이로드 사용
    const response = await axios.post(`${process.env.REACT_APP_BACKEND_URL}/api/search_public_animals`, payload, { // JSON 페이로드 전송
      headers: {
        // 'Content-Type': 'multipart/form-data', // Content-Type을 application/json으로 변경 (백엔드 설정에 따라 다를 수 있음)
        'Content-Type': 'application/json', 
        'ngrok-skip-browser-warning': 'true' 
      },
    });
    return response.data;
  } catch (error) {
    console.error("공공 API 동물 검색 실패:", error);
    if (error.response) {
        console.error('Error data:', error.response.data);
        console.error('Error status:', error.response.status);
        console.error('Error headers:', error.response.headers);
    } else if (error.request) {
        console.error('Error request:', error.request);
    } else {
        console.error('Error message:', error.message);
    }
    throw error;
  }
};

// 사용자 이미지 업로드 및 임베딩/ID 반환
export const uploadUserImage = async (imageFileOrFormData) => {
  console.log("uploadUserImage 호출", { imageFileOrFormData });
  let formDataToSend;

  if (imageFileOrFormData instanceof FormData) {
    // 인자가 이미 FormData 객체인 경우 (App.js의 handleSaveAnimalData에서 호출 시)
    formDataToSend = imageFileOrFormData;
    // FormData 내용을 확인하기 위한 로그 (주의: 실제 파일 내용은 로깅되지 않음)
    console.log("Received FormData directly:");
    for (let [key, value] of formDataToSend.entries()) {
      if (value instanceof File) {
        console.log(key, value.name, value.size, value.type);
      } else {
        console.log(key, value);
      }
    }
  } else if (imageFileOrFormData instanceof File) {
    // 인자가 파일 객체인 경우 (기존 ImageUpload 컴포넌트나 handleImageSelectedForUpload에서 직접 호출 시)
    formDataToSend = new FormData();
    formDataToSend.append('image', imageFileOrFormData);
    console.log("Created new FormData from File object.");
  } else {
    console.error("uploadUserImage: 유효하지 않은 인자입니다. File 또는 FormData 객체가 필요합니다.", imageFileOrFormData);
    throw new Error("이미지 업로드를 위한 파일 또는 FormData가 유효하지 않습니다.");
  }

  try {
    const response = await axios.post(`${process.env.REACT_APP_BACKEND_URL}/api/upload_user_image`, formDataToSend, {
      headers: {
        'Content-Type': 'multipart/form-data',
        'ngrok-skip-browser-warning': 'true'
      },
      // 사진을 고르면 바로 올리고 그 결과가 올 때까지 축종 선택과 저장이 막히므로, 응답이 없으면 실패로 끝낸다(다시 시도 가능).
      timeout: UPLOAD_TIMEOUT_MS,
    });
    console.log("사용자 이미지 업로드 API 응답:", response.data);
    // 백엔드 응답 형식: {"embedding": [0.1, ...], "user_image_id": "uuid", "message": "success"}
    return response.data; 
  } catch (error) {
    console.error("사용자 이미지 업로드 실패:", error);
    if (error.response) {
        console.error('Error data:', error.response.data);
        console.error('Error status:', error.response.status);
        console.error('Error headers:', error.response.headers);
    } else if (error.request) {
        console.error('Error request:', error.request);
    } else {
        console.error('Error message:', error.message);
    }
    throw error;
  }
};

// 직접 고르는 품종 목록 (축종: 'dog' | 'cat' | 'other')
// 응답: { animal_type, breeds: [{ breed_code, name_ko, breed_group_code }] } (이름 가나다순)
export const getBreeds = async (animalType) => {
  const response = await axios.get(`${process.env.REACT_APP_BACKEND_URL}/api/breeds`, {
    params: { animal_type: animalType },
    headers: { 'ngrok-skip-browser-warning': 'true' },
    timeout: BREED_API_TIMEOUT_MS,
  });
  return response.data;
};

// 저장된 이미지 벡터로 품종 후보 3개를 계산한다. 서버는 DB에 쓰지 않는다.
// 응답: { user_image_id, animal_type, status, breed_recommendations: [{ rank, breed_code, breed_group_code, name_ko, status }] }
export const classifyBreed = async (userImageId, animalType) => {
  const response = await axios.post(
    `${process.env.REACT_APP_BACKEND_URL}/api/classify_breed`,
    { user_image_id: userImageId, animal_type: animalType },
    {
      headers: {
        'Content-Type': 'application/json',
        'ngrok-skip-browser-warning': 'true',
      },
      timeout: BREED_API_TIMEOUT_MS,
    },
  );
  return response.data;
};
