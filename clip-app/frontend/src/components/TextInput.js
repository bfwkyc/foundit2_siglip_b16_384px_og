import React from 'react';
import './TextInput.css';

/**
 * 텍스트 입력 컴포넌트
 * @param {Object} props - 컴포넌트 props
 * @param {string} props.value - 입력 값
 * @param {Function} props.onChange - 값 변경 시 호출될 콜백
 * @param {string} props.placeholder - 플레이스홀더
 * @param {string} props.label - 라벨 텍스트
 * @param {string} props.helpText - 도움말 텍스트
 * @param {boolean} props.disabled - 비활성화 여부
<<<<<<< HEAD
 * @param {boolean} props.isTextArea - 텍스트 에어리어 사용 여부 (추가됨)
=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
 * @returns {JSX.Element} 텍스트 입력 컴포넌트
 */
const TextInput = ({
  value,
  onChange,
  placeholder = '예: 흰색, 플러피한 꼬리',
  label = '텍스트 특징 설명:',
  helpText = '강아지의 색상, 모양, 특징 등을 입력하세요',
<<<<<<< HEAD
  disabled = false,
  isTextArea = false, // 기본값은 false
=======
  disabled = false
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
}) => {
  /**
   * 입력 값 변경 이벤트 처리
   * @param {React.ChangeEvent} e - 값 변경 이벤트
   */
  const handleChange = (e) => {
    if (onChange) {
      onChange(e.target.value);
    }
  };

<<<<<<< HEAD
  const InputElement = isTextArea ? 'textarea' : 'input';
  const inputType = isTextArea ? {} : { type: "text" }; // textarea는 type 속성을 사용하지 않음
  const dynamicProps = isTextArea ? { rows: 4 } : {}; // 텍스트 에어리어 기본 높이 설정 (원하는 높이로 조절 가능)

=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
  return (
    <div className="text-input-container">
      <label className="text-input-label">{label}</label>
      <div className="text-input-wrapper">
<<<<<<< HEAD
        <InputElement
          className={`text-input ${isTextArea ? 'text-area' : ''}`}
=======
        <input
          type="text"
          className="text-input"
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
          value={value || ''}
          onChange={handleChange}
          placeholder={placeholder}
          disabled={disabled}
<<<<<<< HEAD
          {...inputType}
          {...dynamicProps}
=======
>>>>>>> e9fa3a474d9ac295871e700c76e5c8fa7b6609de
        />
      </div>
      {helpText && <p className="text-input-help">{helpText}</p>}
    </div>
  );
};

export default TextInput;
