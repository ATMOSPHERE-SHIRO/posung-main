// 게임 플레이 JavaScript
const socket = io();

// 게임 상태 변수
let currentGameState = null;
let selectedCard = null;
let actionMode = null;

// 게임 ID 가져오기
const gameId = window.gameId;

console.log('게임 JavaScript 로드됨, 게임 ID:', gameId);

// DOM 요소들
const turnInfo = document.getElementById('turnInfo');
const turnCounter = document.getElementById('turnCounter');
const playerName = document.getElementById('playerName');
const opponentName = document.getElementById('opponentName');
const playerHandCount = document.getElementById('playerHandCount');
const playerItemCount = document.getElementById('playerItemCount');
const playerDefenseCount = document.getElementById('playerDefenseCount');
const opponentHandCount = document.getElementById('opponentHandCount');
const opponentItemCount = document.getElementById('opponentItemCount');
const opponentDefenseCount = document.getElementById('opponentDefenseCount');

const playerTable = document.getElementById('playerTable');
const opponentTable = document.getElementById('opponentTable');
const targetDeck = document.getElementById('targetDeck');
const playerHand = document.getElementById('playerHand');
const playerItems = document.getElementById('playerItems');
const logContent = document.getElementById('logContent');

// 액션 버튼들
const drawCardBtn = document.getElementById('drawCardBtn');
const drawItemBtn = document.getElementById('drawItemBtn');
const exchangeCardBtn = document.getElementById('exchangeCardBtn');

// 모달들
const winModal = document.getElementById('winModal');
const selectionModal = document.getElementById('selectionModal');
const cancelSelection = document.getElementById('cancelSelection');

// 게임 참가
socket.emit('join_game', { game_id: gameId });

// 게임 상태 업데이트 수신
socket.on('game_update', (gameState) => {
    console.log('게임 상태 업데이트 수신:', gameState);
    currentGameState = gameState;
    updateUI(gameState);
});

// 게임 참가 확인
socket.on('connect', () => {
    console.log('서버에 연결되었습니다. 게임 ID:', gameId);
    // 연결되자마자 게임 참가 시도
    socket.emit('join_game', { game_id: gameId });
});

// 액션 에러 처리
socket.on('action_error', (data) => {
    console.error('액션 에러:', data.message);
    alert(data.message);
});

// 페이지 로드 시에도 게임 참가 시도
if (typeof gameId !== 'undefined') {
    console.log('페이지 로드 시 게임 참가 시도:', gameId);
    socket.emit('join_game', { game_id: gameId });
}

// UI 업데이트 함수
function updateUI(gameState) {
    console.log('UI 업데이트 시작:', gameState);
    
    // 기본 정보 업데이트
    turnCounter.textContent = `턴 ${gameState.turn_count}`;
    
    if (gameState.your_turn) {
        turnInfo.textContent = '당신의 턴입니다';
        turnInfo.className = 'turn-indicator';
    } else {
        turnInfo.textContent = '상대방의 턴입니다';
        turnInfo.className = 'waiting-indicator';
    }

    // 플레이어 정보 업데이트
    playerName.textContent = gameState.player.name;
    opponentName.textContent = gameState.opponent.name;
    
    playerHandCount.textContent = gameState.player.hand ? gameState.player.hand.length : 0;
    playerItemCount.textContent = gameState.player.items ? gameState.player.items.length : 0;
    playerDefenseCount.textContent = gameState.player.auto_defense_count || 0;
    
    opponentHandCount.textContent = gameState.opponent.hand_count || 0;
    opponentItemCount.textContent = gameState.opponent.items_count || 0;
    opponentDefenseCount.textContent = gameState.opponent.auto_defense_count || 0;

    // 버튼 활성화/비활성화 (내 턴일 때만 활성화)
    const isMyTurn = gameState.your_turn;
    drawCardBtn.disabled = !isMyTurn;
    drawItemBtn.disabled = !isMyTurn;
    exchangeCardBtn.disabled = !isMyTurn;

    // 카드 영역 업데이트
    if (gameState.player.table) {
        updateCards(playerTable, gameState.player.table, 'table');
    }
    if (gameState.opponent.table) {
        updateCards(opponentTable, gameState.opponent.table, 'opponent-table');
    }
    if (gameState.player.target_deck) {
        updateCards(targetDeck, gameState.player.target_deck, 'target');
    }
    if (gameState.player.hand) {
        updateCards(playerHand, gameState.player.hand, 'hand');
    }
    
    // 아이템 업데이트
    if (gameState.player.items) {
        updateItems(playerItems, gameState.player.items);
    }
    
    // 게임 로그 업데이트
    if (gameState.game_log) {
        updateLog(gameState.game_log);
    }
    
    // 액션 버튼 상태 업데이트
    updateActionButtons(gameState.your_turn && gameState.phase === 'main_phase');
    
    // 승리 확인
    if (gameState.winner) {
        showWinModal(gameState.winner === gameState.player.id);
    }
    
    console.log('UI 업데이트 완료');
}

// 카드 표시 업데이트
function updateCards(container, cards, area) {
    container.innerHTML = '';
    
    // 테이블인 경우 드롭 인디케이터 추가
    if (area === 'table') {
        // 맨 앞 인디케이터
        const beforeIndicator = document.createElement('div');
        beforeIndicator.className = 'drop-indicator before';
        beforeIndicator.dataset.position = '0';
        container.appendChild(beforeIndicator);
    }
    
    cards.forEach((card, index) => {
        const cardElement = createCardElement(card, area, index);
        container.appendChild(cardElement);
        
        // 테이블 카드 사이에 드롭 인디케이터 추가
        if (area === 'table') {
            const afterIndicator = document.createElement('div');
            afterIndicator.className = 'drop-indicator after';
            afterIndicator.dataset.position = (index + 1).toString();
            container.appendChild(afterIndicator);
        }
    });
}

// 카드 요소 생성
function createCardElement(card, area, index) {
    const div = document.createElement('div');
    div.className = 'card';
    div.dataset.cardId = card.id;
    div.dataset.area = area;
    
    // 드래그 가능 설정 (손패와 테이블 카드만)
    if (area === 'hand' || area === 'table') {
        div.draggable = true;
        div.classList.add('draggable');
    }
    
    // 카드 색상 설정
    if (card.suit === '♥' || card.suit === '♦') {
        div.classList.add('red');
    } else {
        div.classList.add('black');
    }
    
    // 함정 표시
    if (card.has_trap) {
        div.classList.add('has-trap');
    }
    
    div.innerHTML = `
        <div class="card-suit">${card.suit}</div>
        <div class="card-rank">${card.rank}</div>
    `;
    
    // 드래그 이벤트 리스너
    if (area === 'hand' || area === 'table') {
        div.addEventListener('dragstart', handleDragStart);
        div.addEventListener('dragend', handleDragEnd);
        
        // 클릭 이벤트 (카드 교환용으로만)
        if (area === 'hand') {
            div.addEventListener('click', () => selectCard(card.id, area));
        }
    }
    
    return div;
}

// 아이템 표시 업데이트
function updateItems(container, items) {
    container.innerHTML = '';
    
    items.forEach(item => {
        const itemElement = createItemElement(item);
        container.appendChild(itemElement);
    });
}

// 아이템 요소 생성
function createItemElement(item) {
    const div = document.createElement('div');
    div.className = 'item';
    div.textContent = item;
    div.dataset.item = item;
    
    // 클릭 시 자동으로 아이템 사용
    div.addEventListener('click', () => {
        if (currentGameState && currentGameState.your_turn) {
            useItemDirectly(item);
        }
    });
    
    return div;
}

// 게임 로그 업데이트
function updateLog(logs) {
    logContent.innerHTML = '';
    
    logs.forEach(log => {
        const p = document.createElement('p');
        p.textContent = log;
        logContent.appendChild(p);
    });
    
    // 스크롤을 맨 아래로
    logContent.scrollTop = logContent.scrollHeight;
}

// 액션 버튼 상태 업데이트
function updateActionButtons(enabled) {
    // 드래그 앤 드롭으로 대부분 기능을 대체하므로 단순화
}

// 드래그 앤 드롭 관련 변수
let draggedElement = null;
let draggedCardId = null;
let draggedArea = null;

// 드래그 시작
function handleDragStart(e) {
    if (!currentGameState || !currentGameState.your_turn) {
        e.preventDefault();
        return;
    }
    
    draggedElement = e.target;
    draggedCardId = e.target.dataset.cardId;
    draggedArea = e.target.dataset.area;
    
    e.target.classList.add('dragging');
    
    console.log('드래그 시작:', draggedCardId, draggedArea);
}

// 드래그 종료
function handleDragEnd(e) {
    e.target.classList.remove('dragging');
    
    // 모든 드롭 존의 효과 제거
    document.querySelectorAll('.drop-zone').forEach(zone => {
        zone.classList.remove('drag-over');
    });
    
    document.querySelectorAll('.drop-indicator').forEach(indicator => {
        indicator.classList.remove('show');
    });
    
    draggedElement = null;
    draggedCardId = null;
    draggedArea = null;
}

// 드롭 가능 영역 이벤트 설정
function setupDropZones() {
    const dropZones = document.querySelectorAll('.drop-zone');
    
    dropZones.forEach(zone => {
        zone.addEventListener('dragover', handleDragOver);
        zone.addEventListener('dragenter', handleDragEnter);
        zone.addEventListener('dragleave', handleDragLeave);
        zone.addEventListener('drop', handleDrop);
    });
}

// 드래그 오버
function handleDragOver(e) {
    e.preventDefault();
    
    if (!draggedCardId) return;
    
    const dropType = e.currentTarget.dataset.dropType;
    
    // 드롭 가능한지 확인
    if (canDrop(draggedArea, dropType)) {
        e.currentTarget.classList.add('drag-over');
        
        // 테이블인 경우 위치 인디케이터 표시
        if (dropType === 'table') {
            showDropIndicators(e);
        }
    }
}

// 드래그 진입
function handleDragEnter(e) {
    e.preventDefault();
}

// 드래그 이탈
function handleDragLeave(e) {
    if (!e.currentTarget.contains(e.relatedTarget)) {
        e.currentTarget.classList.remove('drag-over');
        
        // 인디케이터 숨기기
        e.currentTarget.querySelectorAll('.drop-indicator').forEach(indicator => {
            indicator.classList.remove('show');
        });
    }
}

// 드롭 처리
function handleDrop(e) {
    e.preventDefault();
    
    if (!draggedCardId) return;
    
    const dropType = e.currentTarget.dataset.dropType;
    
    if (!canDrop(draggedArea, dropType)) return;
    
    if (dropType === 'table' && draggedArea === 'hand') {
        // 손패에서 테이블로 - 카드 배치
        const position = getDropPosition(e);
        placeCard(draggedCardId, position);
    } else if (dropType === 'hand' && draggedArea === 'table') {
        // 테이블에서 손패로 - 카드 회수
        recallCard(draggedCardId);
    }
    
    // 드롭 존 효과 제거
    e.currentTarget.classList.remove('drag-over');
    e.currentTarget.querySelectorAll('.drop-indicator').forEach(indicator => {
        indicator.classList.remove('show');
    });
}

// 드롭 가능한지 확인
function canDrop(fromArea, toArea) {
    return (fromArea === 'hand' && toArea === 'table') || 
           (fromArea === 'table' && toArea === 'hand');
}

// 드롭 위치 인디케이터 표시
function showDropIndicators(e) {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const cards = e.currentTarget.querySelectorAll('.card');
    
    // 모든 인디케이터 숨기기
    e.currentTarget.querySelectorAll('.drop-indicator').forEach(indicator => {
        indicator.classList.remove('show');
    });
    
    // 가장 가까운 위치 찾기
    let closestPosition = 0;
    let minDistance = Infinity;
    
    cards.forEach((card, index) => {
        const cardRect = card.getBoundingClientRect();
        const cardX = cardRect.left - rect.left;
        const distance = Math.abs(x - cardX);
        
        if (distance < minDistance) {
            minDistance = distance;
            closestPosition = x < cardX ? index : index + 1;
        }
    });
    
    // 해당 위치의 인디케이터 표시
    const indicator = e.currentTarget.querySelector(`[data-position="${closestPosition}"]`);
    if (indicator) {
        indicator.classList.add('show');
    }
}

// 드롭 위치 계산
function getDropPosition(e) {
    const rect = e.currentTarget.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const cards = e.currentTarget.querySelectorAll('.card');
    
    if (cards.length === 0) return 0;
    
    let position = 0;
    let minDistance = Infinity;
    
    cards.forEach((card, index) => {
        const cardRect = card.getBoundingClientRect();
        const cardX = cardRect.left - rect.left;
        const distance = Math.abs(x - cardX);
        
        if (distance < minDistance) {
            minDistance = distance;
            position = x < cardX ? index : index + 1;
        }
    });
    
    return position;
}

// 아이템 직접 사용
function useItemDirectly(itemName) {
    console.log('아이템 직접 사용:', itemName);
    
    // 특정 아이템들은 추가 선택이 필요
    if (itemName === '원하는 카드 1장 뽑기') {
        showDesiredCardSelectionModal(itemName);
    } else if (itemName === '카드 1장에 함정 심기') {
        showTrapCardSelectionModal(itemName);
    } else if (itemName === '원하는 아이템 1개 뽑기') {
        showItemSelectionModal(itemName);
    } else {
        // 즉시 사용 가능한 아이템
        useItem(itemName);
    }
}

// 카드 선택 (카드 교환용으로만 사용)
function selectCard(cardId, area) {
    console.log('카드 선택:', cardId, area);
    
    // 기존 선택 해제
    document.querySelectorAll('.card.selected').forEach(card => {
        card.classList.remove('selected');
    });
    
    // 새로운 카드 선택
    const cardElement = document.querySelector(`[data-card-id="${cardId}"][data-area="${area}"]`);
    if (cardElement) {
        cardElement.classList.add('selected');
        selectedCard = { id: cardId, area: area };
        console.log('카드 선택됨:', selectedCard);
    } else {
        console.log('카드 요소를 찾을 수 없음:', cardId, area);
    }
}

// 아이템 선택 (더 이상 사용하지 않음)
function selectItem(item) {
    // 아이템은 클릭 시 자동으로 사용되므로 선택 기능 제거
}

// 액션 버튼 이벤트 리스너들
drawCardBtn.addEventListener('click', () => {
    socket.emit('draw_card', {
        game_id: gameId
    });
    clearSelections();
});

drawItemBtn.addEventListener('click', () => {
    socket.emit('draw_item', {
        game_id: gameId
    });
    clearSelections();
});

exchangeCardBtn.addEventListener('click', () => {
    if (!selectedCard || selectedCard.area !== 'hand') {
        alert('손패에서 교환할 카드를 선택해주세요.');
        return;
    }
    
    if (confirm(`${selectedCard.id} 카드를 교환하시겠습니까? 이 카드는 게임에서 영구히 제거됩니다.`)) {
        exchangeCard(selectedCard.id);
    }
});

// 게임 액션 함수들
function placeCard(cardId, position = null) {
    console.log('카드 배치 시도:', cardId, position);
    socket.emit('place_card', {
        game_id: gameId,
        card_id: cardId,
        position: position
    });
    clearSelections();
}

function useItem(itemName, targetData = {}) {
    console.log('아이템 사용 시도:', itemName);
    
    // 특정 아이템은 추가 입력이 필요
    if (itemName === "카드 1장에 함정 심기") {
        if (!currentGameState.player.hand || currentGameState.player.hand.length === 0) {
            alert("손패에 카드가 없어 함정을 심을 수 없습니다.");
            return;
        }
        
        // 손패 카드 목록 표시
        let cardList = "함정을 심을 카드를 선택하세요:\n";
        currentGameState.player.hand.forEach((card, index) => {
            cardList += `${index + 1}. ${card.suit} ${card.rank} (ID: ${card.id})\n`;
        });
        
        const selection = prompt(cardList + "\n카드 번호를 입력하세요:");
        const cardIndex = parseInt(selection) - 1;
        
        if (cardIndex < 0 || cardIndex >= currentGameState.player.hand.length) {
            alert("유효하지 않은 카드 번호입니다.");
            return;
        }
        
        targetData.card_id = currentGameState.player.hand[cardIndex].id;
    } else if (itemName === "내 카드 상대방 덱에 강제 배치") {
        if (!currentGameState.player.hand || currentGameState.player.hand.length === 0) {
            alert("손패에 카드가 없어 배치할 수 없습니다.");
            return;
        }
        
        // 손패 카드 목록 표시
        let cardList = "상대방 테이블에 배치할 카드를 선택하세요:\n";
        currentGameState.player.hand.forEach((card, index) => {
            cardList += `${index + 1}. ${card.suit} ${card.rank} (ID: ${card.id})\n`;
        });
        
        const selection = prompt(cardList + "\n카드 번호를 입력하세요:");
        const cardIndex = parseInt(selection) - 1;
        
        if (cardIndex < 0 || cardIndex >= currentGameState.player.hand.length) {
            alert("유효하지 않은 카드 번호입니다.");
            return;
        }
        
        targetData.card_id = currentGameState.player.hand[cardIndex].id;
    }
    
    console.log('아이템 사용 데이터:', { item: itemName, target: targetData });
    
    socket.emit('use_item', {
        game_id: gameId,
        item_name: itemName,
        target_data: targetData
    });
    clearSelections();
}

function exchangeCard(cardId) {
    socket.emit('exchange_card', {
        game_id: gameId,
        card_id: cardId
    });
    clearSelections();
}

function recallCard(cardId) {
    socket.emit('recall_card', {
        game_id: gameId,
        card_id: cardId
    });
    clearSelections();
}

// 선택 초기화
function clearSelections() {
    document.querySelectorAll('.selected').forEach(el => {
        el.classList.remove('selected');
    });
    selectedCard = null;
    actionMode = null;
}

// 카드 선택 모달
function showCardSelectionModal(itemName) {
    const suits = ['♠', '♥', '♦', '♣'];
    const ranks = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];
    
    document.getElementById('selectionTitle').textContent = '원하는 카드를 선택하세요';
    const content = document.getElementById('selectionContent');
    content.innerHTML = '';
    
    // 일반 카드들
    suits.forEach(suit => {
        ranks.forEach(rank => {
            const option = document.createElement('div');
            option.className = 'selection-option';
            option.innerHTML = `<span style="color: ${suit === '♥' || suit === '♦' ? '#e53e3e' : '#2d3748'}">${suit} ${rank}</span>`;
            option.addEventListener('click', () => {
                useItem(itemName, { card_id: `${suit}_${rank}` });
                hideSelectionModal();
            });
            content.appendChild(option);
        });
    });
    
    // 조커들
    ['Red', 'Black'].forEach(color => {
        const option = document.createElement('div');
        option.className = 'selection-option';
        option.innerHTML = `<span>Joker ${color}</span>`;
        option.addEventListener('click', () => {
            useItem(itemName, { card_id: `Joker_${color}` });
            hideSelectionModal();
        });
        content.appendChild(option);
    });
    
    selectionModal.style.display = 'block';
}

// 함정 카드 선택 모달
function showTrapCardSelectionModal(itemName) {
    if (!currentGameState || !currentGameState.player.hand.length) {
        alert('손패에 카드가 없습니다.');
        return;
    }
    
    document.getElementById('selectionTitle').textContent = '함정을 설치할 카드를 선택하세요';
    const content = document.getElementById('selectionContent');
    content.innerHTML = '';
    
    currentGameState.player.hand.forEach(card => {
        const option = document.createElement('div');
        option.className = 'selection-option';
        option.innerHTML = `<span style="color: ${card.suit === '♥' || card.suit === '♦' ? '#e53e3e' : '#2d3748'}">${card.suit} ${card.rank}</span>`;
        option.addEventListener('click', () => {
            useItem(itemName, { card_id: card.id });
            hideSelectionModal();
        });
        content.appendChild(option);
    });
    
    selectionModal.style.display = 'block';
}

// 아이템 선택 모달
function showItemSelectionModal(itemName) {
    const availableItems = [
        "상대방 턴 막기", "상대방의 카드 뺏기", "상대방 아이템 지급 끊기",
        "상대가 모아놓은 카드 랜덤화", "상대방 아이템 훔치기", "상대 목표 덱 조금 보기",
        "상대방의 목표 덱 변경", "내 카드 상대방 덱에 강제 배치", "내 목표 덱과 상대 목표 덱 바꾸기",
        "상대방의 아이템 효과 무효화", "원하는 카드 1장 뽑기", "카드 1장에 함정 심기"
    ];
    
    // 자기 자신은 선택할 수 없도록 필터링
    const filteredItems = availableItems.filter(item => item !== itemName);
    
    document.getElementById('selectionTitle').textContent = '원하는 아이템을 선택하세요';
    const content = document.getElementById('selectionContent');
    content.innerHTML = '';
    
    filteredItems.forEach(item => {
        const option = document.createElement('div');
        option.className = 'selection-option';
        option.textContent = item;
        option.addEventListener('click', () => {
            console.log('모달에서 아이템 선택됨:', item);
            // 실제로 useItem 함수를 호출하여 서버에 전송
            useItem(itemName, { selected_item: item });
            hideSelectionModal();
        });
        content.appendChild(option);
    });
    
    selectionModal.style.display = 'block';
}

// 선택 모달 숨기기
function hideSelectionModal() {
    selectionModal.style.display = 'none';
}

// 승리 모달 표시
function showWinModal(isWin) {
    const winMessage = document.getElementById('winMessage');
    const winDescription = document.getElementById('winDescription');
    
    if (isWin) {
        winMessage.textContent = '🎉 축하합니다! 승리!';
        winDescription.textContent = '목표 덱을 완성하여 게임에서 승리했습니다!';
    } else {
        winMessage.textContent = '😞 패배...';
        winDescription.textContent = '상대방이 먼저 목표 덱을 완성했습니다.';
    }
    
    winModal.style.display = 'block';
}

// 이벤트 리스너들
cancelSelection.addEventListener('click', hideSelectionModal);

// 모달 외부 클릭시 닫기
selectionModal.addEventListener('click', (e) => {
    if (e.target === selectionModal) {
        hideSelectionModal();
    }
});

// 키보드 단축키
document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
        clearSelections();
        hideSelectionModal();
    }
});

// 페이지 로드시 실행
document.addEventListener('DOMContentLoaded', () => {
    console.log(`게임 ${gameId}에 참가했습니다.`);
    
    // 드롭 존 설정
    setupDropZones();
});

// 연결 해제시 처리
socket.on('disconnect', () => {
    alert('서버와의 연결이 끊어졌습니다. 메인 페이지로 돌아갑니다.');
    window.location.href = '/';
});

// 원하는 카드 뽑기 모달
function showDesiredCardSelectionModal(itemName) {
    const suits = ['♠', '♥', '♦', '♣'];
    const ranks = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K'];
    
    document.getElementById('selectionTitle').textContent = '원하는 카드를 선택하세요';
    const content = document.getElementById('selectionContent');
    content.innerHTML = '';
    
    // 일반 카드들
    suits.forEach(suit => {
        ranks.forEach(rank => {
            const option = document.createElement('div');
            option.className = 'selection-option';
            option.innerHTML = `<span style="color: ${suit === '♥' || suit === '♦' ? '#e53e3e' : '#2d3748'}">${suit} ${rank}</span>`;
            option.addEventListener('click', () => {
                useItem(itemName, { card_id: `${suit}_${rank}` });
                hideSelectionModal();
            });
            content.appendChild(option);
        });
    });
    
    // 조커들
    ['Red', 'Black'].forEach(color => {
        const option = document.createElement('div');
        option.className = 'selection-option';
        option.innerHTML = `<span>Joker ${color}</span>`;
        option.addEventListener('click', () => {
            useItem(itemName, { card_id: `Joker_${color}` });
            hideSelectionModal();
        });
        content.appendChild(option);
    });
    
    selectionModal.style.display = 'block';
}
