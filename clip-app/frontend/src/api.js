import axios from 'axios';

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
export const searchPublicAnimals = async (imageFile, sido, threshold) => {
  const formData = new FormData();
  formData.append('image', imageFile);
  if (sido) {
    formData.append('sido', sido);
  }
  if (threshold !== undefined && threshold !== null) {
    formData.append('match_threshold', threshold);
  }

  try {
    const response = await axios.post(`${process.env.REACT_APP_BACKEND_URL}/api/search_public_animals`, formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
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

// 모델 목록 가져오기
// ... existing code ...

// ... existing code ... 