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
 * @returns {JSX.Element} 텍스트 입력 컴포넌트
 */
const TextInput = ({
  value,
  onChange,
  placeholder = '예: 흰색, 플러피한 꼬리',
  label = '텍스트 특징 설명:',
  helpText = '강아지의 색상, 모양, 특징 등을 입력하세요',
  disabled = false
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

  return (
    <div className="text-input-container">
      <label className="text-input-label">{label}</label>
      <div className="text-input-wrapper">
        <input
          type="text"
          className="text-input"
          value={value || ''}
          onChange={handleChange}
          placeholder={placeholder}
          disabled={disabled}
        />
      </div>
      {helpText && <p className="text-input-help">{helpText}</p>}
    </div>
  );
};

export default TextInput;
