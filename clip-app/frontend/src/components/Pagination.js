import React, { useEffect, useState } from 'react';
import './Pagination.css'; // 페이지네이션 스타일 import

const MOBILE_BREAKPOINT = 480;

const Pagination = ({ currentPage, totalPages, onPageChange }) => {
  const [isMobile, setIsMobile] = useState(
    () => typeof window !== 'undefined' && window.innerWidth <= MOBILE_BREAKPOINT,
  );

  useEffect(() => {
    const handleResize = () => {
      setIsMobile(window.innerWidth <= MOBILE_BREAKPOINT);
    };

    window.addEventListener('resize', handleResize);
    return () => window.removeEventListener('resize', handleResize);
  }, []);

  if (totalPages === 0) {
    return null; // 페이지가 없으면 아무것도 표시하지 않음
  }

  const getPageNumbers = () => {
    const pageNumbers = [];
    const maxPagesToShow = isMobile ? 5 : 10;
    const halfPagesToShow = Math.floor(maxPagesToShow / 2);

    if (totalPages <= maxPagesToShow) {
      // 전체 페이지 수가 최대 표시 수보다 작거나 같으면 모든 페이지 번호 표시
      for (let i = 1; i <= totalPages; i++) {
        pageNumbers.push(i);
      }
    } else {
      // 현재 페이지를 중심으로 페이지 번호 표시
      let startPage = Math.max(1, currentPage - halfPagesToShow);
      let endPage = Math.min(totalPages, currentPage + halfPagesToShow - (maxPagesToShow % 2 === 0 ? 1 : 0));

      // 시작 페이지 조정 (항상 maxPagesToShow 개수를 채우도록)
      if (currentPage - halfPagesToShow < 1) {
        endPage = Math.min(totalPages, maxPagesToShow);
      }
      // 끝 페이지 조정
      if (currentPage + halfPagesToShow > totalPages) {
        startPage = Math.max(1, totalPages - maxPagesToShow + 1);
      }
      
      // 조정 후에도 endPage가 startPage보다 작아지는 예외 처리 (totalPages가 매우 작을 때)
      if (endPage < startPage) {
        if (totalPages < maxPagesToShow) {
            startPage = 1;
            endPage = totalPages;
        } else {
            // 기본값으로 돌리거나, 한쪽 기준으로 고정
            if (currentPage <= halfPagesToShow) {
                startPage = 1;
                endPage = maxPagesToShow;
            } else {
                endPage = totalPages;
                startPage = totalPages - maxPagesToShow + 1;
            }
        }
      }


      for (let i = startPage; i <= endPage; i++) {
        pageNumbers.push(i);
      }
    }
    return pageNumbers;
  };

  const pageNumbers = getPageNumbers();

  return (
    <div className="pagination-controls">
      <button
        onClick={() => onPageChange(1)}
        disabled={currentPage === 1}
        className="pagination-button page-first"
      >
        처음
      </button>
      <button
        onClick={() => onPageChange(currentPage - 1)}
        disabled={currentPage === 1}
        className="pagination-button page-prev"
      >
        이전
      </button>
      {pageNumbers.map(number => (
        <button
          key={number}
          onClick={() => onPageChange(number)}
          className={`pagination-button page-number ${currentPage === number ? 'active' : ''}`}
        >
          {number}
        </button>
      ))}
      <button
        onClick={() => onPageChange(currentPage + 1)}
        disabled={currentPage === totalPages}
        className="pagination-button page-next"
      >
        다음
      </button>
      <button
        onClick={() => onPageChange(totalPages)}
        disabled={currentPage === totalPages}
        className="pagination-button page-last"
      >
        마지막
      </button>
    </div>
  );
};

export default Pagination; 