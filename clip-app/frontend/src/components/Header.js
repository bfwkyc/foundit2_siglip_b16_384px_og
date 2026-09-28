import { Link } from "react-router-dom";
import "../Header.css";

function Header({ isMobileMenuOpen, onToggleMenu }) {
  return (
    <header className="header">
      <div className="header-left">
        <button
          type="button"
          className="menu-btn"
          onClick={onToggleMenu}
          aria-label={isMobileMenuOpen ? "메뉴 닫기" : "메뉴 열기"}
          aria-expanded={isMobileMenuOpen}
          aria-controls="mobile-navigation"
        >
          {isMobileMenuOpen ? "×" : "☰"}
        </button>
      </div>

      <div className="header-center">
        <Link to="/" className="logo">
          <img
            src="/logo.png"
            alt="돌아올개 · 돌아올고양 로고"
            className="logo-image"
          />
          <span className="logo-label-full">
            돌아올개 · 돌아올고양 : 유기동물 검색 서비스
          </span>
          <span className="logo-label-short">돌아올개 · 돌아올고양</span>
        </Link>
      </div>

      <div className="header-right">
        <Link to="#" className="login">
          <span className="label">로그인</span>
        </Link>
      </div>
    </header>
  );
}

export default Header;
