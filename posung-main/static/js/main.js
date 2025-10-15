// 메인 페이지 JavaScript
const socket = io();

const findMatchBtn = document.getElementById('findMatchBtn');
const matchStatus = document.getElementById('matchStatus');

// 매칭 찾기 버튼 클릭
findMatchBtn.addEventListener('click', () => {
    findMatchBtn.style.display = 'none';
    matchStatus.style.display = 'block';
    
    // 서버에 매칭 요청
    socket.emit('find_match');
});

// 상대방 대기 중
socket.on('waiting_for_opponent', () => {
    matchStatus.innerHTML = `
        <div class="spinner"></div>
        <p>상대를 찾는 중...</p>
        <p style="font-size: 0.9rem; color: #718096; margin-top: 0.5rem;">
            잠시만 기다려주세요. 다른 플레이어가 접속할 때까지 대기합니다.
        </p>
    `;
});

// 게임 매칭 성공
socket.on('game_found', (data) => {
    matchStatus.innerHTML = `
        <div style="text-align: center;">
            <h3 style="color: #48bb78; margin-bottom: 1rem;">🎉 매칭 성공!</h3>
            <p>게임으로 이동합니다...</p>
        </div>
    `;
    
    // 1초 후 게임 페이지로 이동
    setTimeout(() => {
        window.location.href = `/game/${data.game_id}`;
    }, 1000);
});

// 연결 오류 처리
socket.on('connect_error', (error) => {
    console.error('연결 오류:', error);
    matchStatus.innerHTML = `
        <div style="text-align: center; color: #e53e3e;">
            <h3>❌ 연결 오류</h3>
            <p>서버에 연결할 수 없습니다. 페이지를 새로고침해주세요.</p>
        </div>
    `;
    findMatchBtn.style.display = 'block';
    setTimeout(() => {
        matchStatus.style.display = 'none';
    }, 3000);
});

// 연결 해제 처리
socket.on('disconnect', () => {
    console.log('서버와의 연결이 끊어졌습니다.');
    if (matchStatus.style.display !== 'none') {
        matchStatus.innerHTML = `
            <div style="text-align: center; color: #e53e3e;">
                <h3>⚠️ 연결 끊김</h3>
                <p>서버와의 연결이 끊어졌습니다. 페이지를 새로고침해주세요.</p>
            </div>
        `;
        findMatchBtn.style.display = 'block';
    }
});

// 페이지 로드시 실행
document.addEventListener('DOMContentLoaded', () => {
    console.log('보성고등학교 카드게임에 오신 것을 환영합니다!');
    
    // 게임 규칙을 로컬 스토리지에서 읽어본 적이 있는지 확인
    if (!localStorage.getItem('rules_read')) {
        setTimeout(() => {
            if (confirm('게임을 처음 플레이하시나요? 게임 규칙을 먼저 확인하시는 것을 권장합니다.')) {
                // 규칙 확인 창을 열거나 안내할 수 있습니다
                localStorage.setItem('rules_read', 'true');
            }
        }, 1000);
    }
});
