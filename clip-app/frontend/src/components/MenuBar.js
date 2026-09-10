// import { useState } from 'react';
import { Link } from 'react-router-dom';
// import '../styles/MenuBar.css';
import '../MenuBar.css'; // 경로 수정

function MenuBar() {
  // const [activeMenu, setActiveMenu] = useState(null);

  const menuItems = [
    {
      title: '실종동물찾기',
      path: '#', // 경로 수정
      sub: [
        { title: '실종 동물 등록', path: '#' },
        { title: '매칭 결과', path: '#' },
        { title: '등록 가이드', path: '#' },
      ],
    },
    {
      title: '보호소',
      externalUrl: 'https://www.animal.go.kr/front/awtis/vworld/vworldMap.do?menuNo=5000000027',
      sub: [
        { title: '보호 중인 동물', path: '#' },
        { title: '보호소 안내', path: '#' },
      ],
    },
    {
      title: '입양',
      externalUrl: 'https://www.animal.go.kr/front/awtis/protection/protectionList.do?menuNo=1000000060',
      sub: [
        { title: '입양 대상 동물', path: '#' },
        { title: '입양 등록', path: '#' },
        { title: '나랑 맞는 동물 찾기', path: '#' },
      ],
    },
    {
      title: '이용안내',
      path: '#', // 경로 수정
      sub: [
        { title: '공지사항', path: '#' },
        { title: 'FAQ', path: '#' },
        { title: '1:1 문의', path: '#' },
      ],
    },
    {
      title: '마이페이지', path: '#',
      sub: [
        { title: '정보수정', path: '#' },
        { title: '등록 및 매칭 내역', path: '#' },
        { title: '1:1 문의 내역', path: '#' },
      ],
    },
  ];

  return (
    <div className="menu-bar">
      {menuItems.map((menu, idx) => (
        <div
          key={idx}
          className="menu-container"
          // onMouseEnter={() => setActiveMenu(idx)}
          // onMouseLeave={() => setActiveMenu(null)}
        >
          {menu.externalUrl ? (
            <a
              href={menu.externalUrl}
              className={`menu-item ${false ? 'active' : ''}`}
              target="_blank"
              rel="noreferrer"
            >
              {menu.title}
            </a>
          ) : (
            <Link to={menu.path} className={`menu-item ${false ? 'active' : ''}`}>
              {menu.title}
            </Link>
          )}

          {/* {activeMenu === idx && ( */}
          {/*   <div className="dropdown"> */}
          {/*     {menu.sub.map((sub, subIdx) => ( */}
          {/*       <Link to={sub.path} className="dropdown-item" key={subIdx}> */}
          {/*         {sub.title} */}
          {/*       </Link> */}
          {/*     ))} */}
          {/*   </div> */}
          {/* )} */}
        </div>
      ))}
    </div>
  );
}

export default MenuBar;
