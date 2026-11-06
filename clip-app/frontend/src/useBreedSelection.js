import { useCallback, useEffect, useRef, useState } from "react";
import { classifyBreed, getBreeds } from "./api";

// 사용자가 확인한 축종과 품종을 한곳에서 관리한다.
// - 축종: 'dog' | 'cat' | 'other' | '' (확인 전). 눌러서 확인하고, 같은 칩을 다시 누르면 해제한다.
// - 품종 후보: 축종을 확인하면 /api/classify_breed로 3개를 받아 온다(점수는 오지 않는다).
// - 직접 고르는 품종 목록: /api/breeds (축종별로 한 번만 받아 둔다).
// - 사진이 바뀌면(userImageId가 바뀌면) 모든 선택을 지운다.
// 서버 응답이 늦게 와도 지금 화면과 다른 요청의 응답은 버린다.
const useBreedSelection = (userImageId) => {
  const [animalType, setAnimalType] = useState("");
  const [candidates, setCandidates] = useState([]);
  // idle | loading | ready | failed | not_applicable
  const [candidateStatus, setCandidateStatus] = useState("idle");
  const [breed, setBreed] = useState(null); // { breed_code, name_ko } | null
  const [breedList, setBreedList] = useState([]);
  // idle | loading | ready | failed
  const [breedListStatus, setBreedListStatus] = useState("idle");

  const candidateRequestRef = useRef(0);
  const breedListRequestRef = useRef(0);
  const breedListCacheRef = useRef({});

  const loadCandidates = useCallback(async (type, imageId) => {
    const requestId = ++candidateRequestRef.current;
    setCandidates([]);
    setCandidateStatus("loading");
    try {
      const data = await classifyBreed(imageId, type);
      if (requestId !== candidateRequestRef.current) return;
      const items = Array.isArray(data?.breed_recommendations)
        ? data.breed_recommendations
        : [];
      if (data?.status === "predicted" && items.length > 0) {
        setCandidates(items);
        setCandidateStatus("ready");
      } else {
        setCandidateStatus("failed");
      }
    } catch (error) {
      console.warn("품종 후보를 받지 못했습니다:", error?.message || error);
      if (requestId === candidateRequestRef.current) {
        setCandidateStatus("failed");
      }
    }
  }, []);

  const loadBreedList = useCallback(async (type) => {
    const requestId = ++breedListRequestRef.current;
    const cached = breedListCacheRef.current[type];
    if (cached) {
      setBreedList(cached);
      setBreedListStatus("ready");
      return;
    }
    setBreedList([]);
    setBreedListStatus("loading");
    try {
      const data = await getBreeds(type);
      if (!Array.isArray(data?.breeds)) {
        throw new Error("품종 목록 형식이 올바르지 않습니다.");
      }
      breedListCacheRef.current[type] = data.breeds;
      if (requestId !== breedListRequestRef.current) return;
      setBreedList(data.breeds);
      setBreedListStatus("ready");
    } catch (error) {
      console.warn("품종 목록을 받지 못했습니다:", error?.message || error);
      if (requestId === breedListRequestRef.current) {
        setBreedListStatus("failed");
      }
    }
  }, []);

  // 사진이 바뀌면(없어지는 경우 포함) 선택을 모두 지우고, 진행 중인 요청의 응답은 버린다.
  useEffect(() => {
    candidateRequestRef.current += 1;
    breedListRequestRef.current += 1;
    setAnimalType("");
    setCandidates([]);
    setCandidateStatus("idle");
    setBreed(null);
    setBreedList([]);
    setBreedListStatus("idle");
  }, [userImageId]);

  const selectAnimalType = (type) => {
    if (!userImageId) return;
    const next = type === animalType ? "" : type;
    // 축종이 바뀌면 이전 품종은 지우고 새 후보를 받아 온다.
    candidateRequestRef.current += 1;
    breedListRequestRef.current += 1;
    setAnimalType(next);
    setBreed(null);
    setCandidates([]);
    setBreedList([]);
    setBreedListStatus("idle");
    if (next === "dog" || next === "cat") {
      loadCandidates(next, userImageId);
      loadBreedList(next);
    } else {
      // 기타축종은 품종 분류를 하지 않는다.
      setCandidateStatus(next === "other" ? "not_applicable" : "idle");
    }
  };

  const toggleCandidate = (item) => {
    setBreed((previous) =>
      previous && previous.breed_code === item.breed_code
        ? null
        : { breed_code: item.breed_code, name_ko: item.name_ko },
    );
  };

  const selectManualBreed = (breedCode) => {
    const found = breedList.find((item) => item.breed_code === breedCode);
    setBreed(
      found ? { breed_code: found.breed_code, name_ko: found.name_ko } : null,
    );
  };

  const retryCandidates = () => {
    if (userImageId && (animalType === "dog" || animalType === "cat")) {
      loadCandidates(animalType, userImageId);
    }
  };

  const retryBreedList = () => {
    if (animalType === "dog" || animalType === "cat") {
      loadBreedList(animalType);
    }
  };

  return {
    animalType,
    candidates,
    candidateStatus,
    breed,
    breedList,
    breedListStatus,
    selectAnimalType,
    toggleCandidate,
    selectManualBreed,
    retryCandidates,
    retryBreedList,
  };
};

export default useBreedSelection;
