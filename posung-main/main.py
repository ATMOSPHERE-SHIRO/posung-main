from flask import Flask, render_template, request, jsonify, session
from flask_socketio import SocketIO, emit, join_room, leave_room
import random
import uuid
import jwt
import json
from datetime import datetime, timedelta
from enum import Enum
from typing import Dict, List, Optional, Any
import logging

app = Flask(__name__)
app.config['SECRET_KEY'] = 'posung-card-game-secret-key-2025'
socketio = SocketIO(app, cors_allowed_origins="*")

# 게임 상태 관리를 위한 전역 변수
games: Dict[str, 'Game'] = {}
waiting_players: List[str] = []
game_sessions: Dict[str, str] = {}  # game_id -> [player1_id, player2_id] 매핑

class Phase(Enum):
    START_PHASE = "start_phase"
    MAIN_PHASE = "main_phase"
    ACTION_DECLARED = "action_declared"
    RESPONSE_WINDOW = "response_window"
    RESOLUTION = "resolution"
    END_PHASE = "end_phase"

class CardLocation(Enum):
    DECK = "deck"
    HAND = "hand"
    TABLE = "table"
    CONSUMED = "consumed"

class Card:
    def __init__(self, suit: str, rank: str):
        self.suit = suit
        self.rank = rank
        self.id = f"{suit}_{rank}"
        self.location = CardLocation.DECK
        self.has_trap = False
    
    def __str__(self):
        return f"{self.suit} {self.rank}"
    
    def __repr__(self):
        return self.__str__()
    
    def to_dict(self):
        return {
            'id': self.id,
            'suit': self.suit,
            'rank': self.rank,
            'location': self.location.value,
            'has_trap': self.has_trap
        }

class Item:
    ITEMS = {
        "상대방 턴 막기": {"probability": 30, "type": "attack"},
        "상대방의 카드 뺏기": {"probability": 25, "type": "attack"},
        "상대방 아이템 지급 끊기": {"probability": 6, "type": "attack"},
        "상대가 모아놓은 카드 랜덤화": {"probability": 5, "type": "attack"},
        "상대방 아이템 훔치기": {"probability": 5, "type": "attack"},
        "상대 목표 덱 조금 보기": {"probability": 2, "type": "attack"},
        "상대방의 목표 덱 변경": {"probability": 1, "type": "attack"},
        "내 카드 상대방 덱에 강제 배치": {"probability": 1, "type": "attack"},
        "내 목표 덱과 상대 목표 덱 바꾸기": {"probability": 0.1, "type": "attack"},
        "상대방의 아이템 효과 무효화": {"probability": 12, "type": "defense"},
        "원하는 아이템 1개 뽑기": {"probability": 9, "type": "utility"},
        "원하는 카드 1장 뽑기": {"probability": 3, "type": "utility"},
        "카드 1장에 함정 심기": {"probability": 1, "type": "utility"}
    }
    
    @staticmethod
    def get_random_items(count: int) -> List[str]:
        """확률에 따라 랜덤 아이템을 생성"""
        items = []
        for _ in range(count):
            rand_val = random.uniform(0, 100)
            cumulative = 0
            for item_name, data in Item.ITEMS.items():
                cumulative += data["probability"]
                if rand_val <= cumulative:
                    items.append(item_name)
                    break
        return items

class Player:
    def __init__(self, player_id: str, name: str):
        self.id = player_id
        self.name = name
        self.hand: List[Card] = []
        self.table: List[Card] = []
        self.items: List[str] = []
        self.target_deck: List[Card] = []
        self.auto_defense_count = 0  # 자동 방어 아이템 개수
        
    def to_dict(self, show_all=False):
        """플레이어 정보를 딕셔너리로 변환 (show_all이 True면 모든 정보, False면 공개 정보만)"""
        data = {
            'id': self.id,
            'name': self.name,
            'hand_count': len(self.hand),
            'table': [card.to_dict() for card in self.table],
            'items_count': len(self.items),
            'auto_defense_count': self.auto_defense_count
        }
        
        if show_all:
            data.update({
                'hand': [card.to_dict() for card in self.hand],
                'items': self.items,
                'target_deck': [card.to_dict() for card in self.target_deck]
            })
        
        return data

class GameAction:
    def __init__(self, action_type: str, player_id: str, data: Dict[str, Any]):
        self.action_type = action_type
        self.player_id = player_id
        self.data = data
        self.timestamp = datetime.now()

class Game:
    def __init__(self, game_id: str, player1_id: str, player2_id: str):
        self.id = game_id
        self.players = {
            player1_id: Player(player1_id, f"Player {player1_id[:8]}"),
            player2_id: Player(player2_id, f"Player {player2_id[:8]}")
        }
        self.deck = self._create_deck()
        self.current_player_id = random.choice([player1_id, player2_id])
        self.phase = Phase.START_PHASE
        self.action_stack: List[GameAction] = []
        self.game_log: List[str] = []
        self.turn_count = 0
        self.winner = None
        self.skip_next_turn = {}  # player_id -> bool, 다음 턴 스킵 여부
        self.block_item_distribution = {}  # player_id -> bool, 아이템 지급 차단 여부
        
        # 목표 덱 설정
        self._setup_target_decks()
        
        # 각 플레이어에게 초기 카드 1장씩만 지급
        for player in self.players.values():
            self._give_random_card(player)
            # 초기 아이템은 지급하지 않음
        
        # 게임 시작
        self._start_first_turn()
    
    def _create_deck(self) -> List[Card]:
        """54장 카드 덱 생성 (조커 2장 포함)"""
        suits = ['♠', '♥', '♦', '♣']
        ranks = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
        
        deck = []
        for suit in suits:
            for rank in ranks:
                deck.append(Card(suit, rank))
        
        # 조커 2장 추가
        deck.append(Card('Joker', 'Red'))
        deck.append(Card('Joker', 'Black'))
        
        random.shuffle(deck)
        return deck
    
    def _setup_target_decks(self):
        """각 플레이어에게 겹치지 않는 6장의 목표 덱 할당"""
        # 목표 덱용 별도 카드 생성 (게임 덱과 분리)
        suits = ['♠', '♥', '♦', '♣']
        ranks = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
        
        target_cards = []
        for suit in suits:
            for rank in ranks:
                target_cards.append(Card(suit, rank))
        
        # 조커 2장 추가
        target_cards.append(Card('Joker', 'Red'))
        target_cards.append(Card('Joker', 'Black'))
        
        random.shuffle(target_cards)
        
        player_ids = list(self.players.keys())
        
        # 플레이어 1에게 6장
        self.players[player_ids[0]].target_deck = target_cards[:6]
        
        # 플레이어 2에게 다음 6장
        self.players[player_ids[1]].target_deck = target_cards[6:12]
    
    def _start_first_turn(self):
        """첫 턴 시작"""
        self.turn_count = 1
        self._start_turn()
    
    def _start_turn(self):
        """턴 시작 처리"""
        self.phase = Phase.START_PHASE
        current_player = self.players[self.current_player_id]
        
        # 턴 스킵 확인
        if self.skip_next_turn.get(self.current_player_id, False):
            print(f"{current_player.name}의 턴이 스킵됩니다!")
            self._log(f"{current_player.name}의 턴이 스킵되었습니다.")
            self.skip_next_turn[self.current_player_id] = False
            self._end_turn()
            return
        
        # 더 이상 자동으로 자원을 지급하지 않음
        # 플레이어가 행동으로 카드/아이템을 획득해야 함
        
        self.phase = Phase.MAIN_PHASE
        self._log(f"{current_player.name}의 턴 {self.turn_count} 시작!")
        
        # 클라이언트에 업데이트 전송
        self._broadcast_game_state()
    
    def _give_random_card(self, player: Player):
        """플레이어에게 랜덤 카드 1장 지급"""
        if self.deck:
            card = self.deck.pop()
            card.location = CardLocation.HAND
            player.hand.append(card)
    
    def _log(self, message: str):
        """게임 로그 추가"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        log_entry = f"[{timestamp}] {message}"
        self.game_log.append(log_entry)
        print(log_entry)  # 서버 콘솔에도 출력
    
    def _broadcast_game_state(self):
        """모든 플레이어에게 게임 상태 전송"""
        for player_id in self.players.keys():
            socketio.emit('game_update', self._get_game_state_for_player(player_id), room=player_id)
    
    def _get_game_state_for_player(self, player_id: str) -> Dict[str, Any]:
        """특정 플레이어를 위한 게임 상태 생성"""
        current_player = self.players[player_id]
        opponent_id = [pid for pid in self.players.keys() if pid != player_id][0]
        opponent = self.players[opponent_id]
        
        return {
            'game_id': self.id,
            'current_turn': self.current_player_id,
            'phase': self.phase.value,
            'turn_count': self.turn_count,
            'your_turn': player_id == self.current_player_id,
            'player': current_player.to_dict(show_all=True),
            'opponent': opponent.to_dict(show_all=False),
            'game_log': self.game_log[-10:],  # 최근 10개 로그만
            'winner': self.winner
        }
    
    def place_card(self, player_id: str, card_id: str, position: int = None) -> bool:
        """카드를 테이블의 지정된 위치에 배치"""
        print(f"place_card 호출: player_id={player_id}, card_id={card_id}, position={position}")
        print(f"현재 턴: {self.current_player_id}, 페이즈: {self.phase}")
        
        if self.current_player_id != player_id or self.phase != Phase.MAIN_PHASE:
            print(f"배치 조건 불만족: 현재 턴 {self.current_player_id != player_id}, 페이즈 {self.phase != Phase.MAIN_PHASE}")
            return False
        
        player = self.players[player_id]
        print(f"플레이어 손패: {[card.id for card in player.hand]}")
        
        # 손에서 해당 카드 찾기
        card_to_place = None
        for card in player.hand:
            if card.id == card_id:
                card_to_place = card
                break
        
        if not card_to_place:
            print(f"카드를 찾을 수 없음: {card_id}")
            return False
        
        print(f"카드 배치 성공: {card_to_place}")
        
        # 카드를 테이블로 이동
        player.hand.remove(card_to_place)
        card_to_place.location = CardLocation.TABLE
        
        # 위치가 지정되었으면 해당 위치에 삽입, 아니면 맨 뒤에 추가
        if position is not None and 0 <= position <= len(player.table):
            player.table.insert(position, card_to_place)
        else:
            player.table.append(card_to_place)
        
        self._log(f"{player.name}이(가) {card_to_place}를 테이블에 배치했습니다.")
        
        # 승리 조건 확인
        if self._check_win_condition(player_id):
            self.winner = player_id
            self._log(f"{player.name}이(가) 승리했습니다!")
        else:
            self._end_turn()
        
        return True
    
    def _check_win_condition(self, player_id: str) -> bool:
        """승리 조건 확인 (목표 덱 6장이 순서대로 배치되었는지)"""
        player = self.players[player_id]
        
        if len(player.table) != 6:
            return False
        
        # 테이블의 카드들이 목표 덱과 순서대로 일치하는지 확인
        for i, target_card in enumerate(player.target_deck):
            if i >= len(player.table) or player.table[i].id != target_card.id:
                return False
        
        return True
    
    def _end_turn(self):
        """턴 종료 처리"""
        self.phase = Phase.END_PHASE
        
        # 다음 플레이어로 전환
        player_ids = list(self.players.keys())
        current_index = player_ids.index(self.current_player_id)
        self.current_player_id = player_ids[1 - current_index]
        
        self.turn_count += 1
        self._start_turn()
    
    def use_item(self, player_id: str, item_name: str, target_data: Dict[str, Any] = None) -> bool:
        """아이템 사용"""
        if self.current_player_id != player_id or self.phase != Phase.MAIN_PHASE:
            print(f"아이템 사용 실패: 턴이 아니거나 잘못된 페이즈 (현재 턴: {self.current_player_id}, 요청자: {player_id}, 페이즈: {self.phase})")
            return False
        
        player = self.players[player_id]
        
        if item_name not in player.items:
            print(f"아이템 사용 실패: {item_name}을(를) 보유하지 않음. 보유 아이템: {player.items}")
            return False
        
        # target_data가 None이면 빈 딕셔너리로 초기화
        if target_data is None:
            target_data = {}
        
        print(f"아이템 '{item_name}' 사용 시작")
        
        # 공격 아이템인 경우 상대방의 자동 방어 아이템 확인
        opponent_id = [pid for pid in self.players.keys() if pid != player_id][0]
        opponent = self.players[opponent_id]
        
        attack_items = ["상대방 턴 막기", "상대방의 카드 뺏기", "상대방 아이템 지급 끊기", 
                       "상대가 모아놓은 카드 랜덤화", "상대방 아이템 훔치기", "상대 목표 덱 조금 보기",
                       "상대방의 목표 덱 변경", "내 카드 상대방 덱에 강제 배치", "내 목표 덱과 상대 목표 덱 바꾸기"]
        
        if item_name in attack_items and opponent.auto_defense_count > 0:
            opponent.auto_defense_count -= 1
            player.items.remove(item_name)
            self._log(f"{opponent.name}의 자동 방어 아이템이 발동하여 '{item_name}' 효과가 무효화되었습니다!")
            print(f"자동 방어 아이템 발동! {item_name} 무효화")
            self._broadcast_game_state()
            return True
        
        # 아이템 사용 로직
        result = self._execute_item(player_id, item_name, target_data)
        
        if result:
            # 아이템 제거
            player.items.remove(item_name)
            self._log(f"{player.name}이(가) '{item_name}'을(를) 사용했습니다.")
            print(f"아이템 '{item_name}' 사용 완료. 남은 아이템: {player.items}")
            
            # 게임 상태 즉시 브로드캐스트
            self._broadcast_game_state()
            
            if not self.winner:
                self._end_turn()
        else:
            print(f"아이템 '{item_name}' 실행 실패")
        
        return result
    
    def _execute_item(self, player_id: str, item_name: str, target_data: Dict[str, Any]) -> bool:
        """아이템 효과 실행"""
        player = self.players[player_id]
        opponent_id = [pid for pid in self.players.keys() if pid != player_id][0]
        opponent = self.players[opponent_id]
        
        # target_data가 None이면 빈 딕셔너리로 초기화
        if target_data is None:
            target_data = {}
        
        print(f"아이템 '{item_name}' 효과 실행 시작")
        
        # 아이템별 효과 구현
        if item_name == "상대방 턴 막기":
            # 턴 스킵 플래그 설정
            self.skip_next_turn[opponent_id] = True
            self._log(f"{opponent.name}의 다음 턴이 스킵됩니다.")
            print("상대방 턴 막기 효과 적용")
            return True
            
        elif item_name == "상대방의 카드 뺏기":
            if opponent.hand:
                # 함정 체크
                stolen_card = random.choice(opponent.hand)
                print(f"상대방 카드 뺏기 시도: {stolen_card}")
                
                if stolen_card.has_trap:
                    # 함정 발동: 상대의 카드를 뺏고 턴까지 막기
                    if player.hand:
                        counter_stolen = random.choice(player.hand)
                        player.hand.remove(counter_stolen)
                        counter_stolen.location = CardLocation.HAND
                        opponent.hand.append(counter_stolen)
                        stolen_card.has_trap = False
                        self.skip_next_turn[player_id] = True  # 아이템 사용자의 다음 턴 막기
                        self._log(f"함정 발동! {player.name}의 카드 {counter_stolen}가 뺏기고 다음 턴이 막힙니다.")
                        print("함정 발동!")
                        return True
                
                opponent.hand.remove(stolen_card)
                stolen_card.location = CardLocation.HAND
                player.hand.append(stolen_card)
                self._log(f"{opponent.name}의 카드 {stolen_card}를 뺏었습니다.")
                print(f"카드 뺏기 성공: {stolen_card}")
            else:
                self._log(f"{opponent.name}이(가) 손패가 없어 카드를 뺏을 수 없습니다.")
                print("상대방 손패가 없음")
            return True
            
        elif item_name == "상대가 모아놓은 카드 랜덤화":
            if opponent.table and len(opponent.table) > 0:
                print(f"상대방 테이블 카드 랜덤화 전: {[str(c) for c in opponent.table]}")
                random.shuffle(opponent.table)
                self._log(f"{opponent.name}의 테이블 카드 순서가 뒤섞였습니다! (카드 수: {len(opponent.table)}장)")
                print(f"상대방 테이블 카드 랜덤화 후: {[str(c) for c in opponent.table]}")
            else:
                self._log(f"{opponent.name}이(가) 테이블에 카드가 없어 랜덤화할 수 없습니다.")
                print("상대방 테이블에 카드가 없음")
            return True
            
        elif item_name == "상대방 아이템 훔치기":
            if opponent.items:
                stolen_item = random.choice(opponent.items)
                opponent.items.remove(stolen_item)
                player.items.append(stolen_item)
                self._log(f"{opponent.name}의 아이템 '{stolen_item}'를 훔쳤습니다.")
                print(f"아이템 훔치기 성공: {stolen_item}")
            else:
                self._log(f"{opponent.name}이(가) 아이템이 없어 훔칠 수 없습니다.")
                print("상대방 아이템이 없음")
            return True
            
        elif item_name == "상대 목표 덱 조금 보기":
            # 상대방의 목표 덱 3장을 무작위로 보여주기
            if opponent.target_deck:
                revealed_cards = random.sample(opponent.target_deck, min(3, len(opponent.target_deck)))
                revealed_info = [f"{card.suit} {card.rank}" for card in revealed_cards]
                self._log(f"{player.name}이(가) {opponent.name}의 목표 덱 일부를 확인했습니다: {', '.join(revealed_info)}")
                print(f"상대 목표 덱 확인: {revealed_info}")
            return True
            
        elif item_name == "원하는 아이템 1개 뽑기":
            # 클라이언트에서 아이템 선택 정보를 받아야 함
            print(f"원하는 아이템 1개 뽑기 처리 시작. target_data: {target_data}")
            if 'selected_item' in target_data:
                selected_item = target_data['selected_item']
                print(f"선택된 아이템: {selected_item}")
                # 이 아이템 자체는 선택할 수 없음
                if selected_item != "원하는 아이템 1개 뽑기":
                    print(f"아이템 추가 전 player.items: {player.items}")
                    player.items.append(selected_item)
                    print(f"아이템 추가 후 player.items: {player.items}")
                    self._log(f"{player.name}이(가) '{selected_item}' 아이템을 획득했습니다.")
                    print(f"원하는 아이템 획득 완료: {selected_item}")
                else:
                    self._log(f"이 아이템 자체는 다시 선택할 수 없습니다.")
                    print("자기 자신은 선택할 수 없음")
            else:
                print("선택한 아이템이 지정되지 않음")
                print(f"target_data 내용: {target_data}")
            return True
            
        elif item_name == "원하는 카드 1장 뽑기":
            # 클라이언트에서 카드 선택 정보를 받아야 함
            if 'card_id' in target_data:
                card_id = target_data['card_id']
                print(f"원하는 카드 뽑기 시도: {card_id}")
                
                # 상대가 가지고 있으면 뺏어오기
                for card in opponent.hand:
                    if card.id == card_id:
                        opponent.hand.remove(card)
                        card.location = CardLocation.HAND
                        player.hand.append(card)
                        self._log(f"{player.name}이(가) {opponent.name}에게서 {card}를 뺏어왔습니다.")
                        print(f"상대방에게서 카드 획득: {card}")
                        return True
                
                # 덱에서 찾기
                for card in self.deck:
                    if card.id == card_id:
                        self.deck.remove(card)
                        card.location = CardLocation.HAND
                        player.hand.append(card)
                        self._log(f"{player.name}이(가) 덱에서 {card}를 가져왔습니다.")
                        print(f"덱에서 카드 획득: {card}")
                        return True
                
                # 상대방 테이블에서 찾기
                for card in opponent.table:
                    if card.id == card_id:
                        opponent.table.remove(card)
                        card.location = CardLocation.HAND
                        player.hand.append(card)
                        self._log(f"{player.name}이(가) {opponent.name}의 테이블에서 {card}를 가져왔습니다.")
                        print(f"상대방 테이블에서 카드 획득: {card}")
                        return True
                
                # 아무곳에서도 찾을 수 없는 경우, 새로 생성
                suits = ['spade', 'heart', 'diamond', 'club']
                ranks = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'j', 'q', 'k']
                
                if card_id in ['joker_red', 'joker_black']:
                    new_card = Card(card_id.split('_')[1], 'joker')
                else:
                    suit, rank = card_id.split('_')
                    if suit in suits and rank in ranks:
                        new_card = Card(suit, rank)
                        new_card.location = CardLocation.HAND
                        player.hand.append(new_card)
                        self._log(f"{player.name}이(가) 새로운 {new_card}를 획득했습니다.")
                        print(f"새 카드 생성 및 획득: {new_card}")
                        return True
                
                self._log(f"요청한 카드 {card_id}를 찾을 수 없습니다.")
                print(f"요청한 카드를 찾을 수 없음: {card_id}")
            else:
                print("카드 ID가 지정되지 않음")
            return True
            
        elif item_name == "카드 1장에 함정 심기":
            if 'card_id' in target_data:
                card_id = target_data['card_id']
                print(f"함정 심기 시도: {card_id}")
                for card in player.hand:
                    if card.id == card_id:
                        card.has_trap = True
                        self._log(f"{card}에 함정을 설치했습니다.")
                        print(f"함정 설치 완료: {card}")
                        return True
                print(f"함정을 심을 카드를 찾을 수 없음: {card_id}")
            else:
                print("카드 ID가 지정되지 않음")
            return True
            
        elif item_name == "상대방 아이템 지급 끊기":
            # 다음 턴에 아이템을 받지 못하도록 설정
            self.block_item_distribution[opponent_id] = True
            self._log(f"{opponent.name}이(가) 다음 턴에 아이템을 받지 못합니다.")
            print("상대방 아이템 지급 끊기 효과 적용")
            return True
            
        elif item_name == "상대방의 목표 덱 변경":
            if opponent.target_deck:
                # 목표 덱의 카드 1개를 무작위로 변경
                old_card = random.choice(opponent.target_deck)
                new_card = random.choice(self.deck) if self.deck else old_card
                
                opponent.target_deck.remove(old_card)
                opponent.target_deck.append(new_card)
                
                self._log(f"{opponent.name}의 목표 덱이 변경되었습니다.")
                print(f"상대방 목표 덱 변경: {old_card} -> {new_card}")
            return True
            
        elif item_name == "내 카드 상대방 덱에 강제 배치":
            if 'card_id' in target_data:
                card_id = target_data['card_id']
                print(f"상대방 테이블에 강제 배치 시도: {card_id}")
                for card in player.hand:
                    if card.id == card_id:
                        player.hand.remove(card)
                        card.location = CardLocation.TABLE
                        opponent.table.append(card)
                        self._log(f"{player.name}이(가) {card}를 {opponent.name}의 테이블에 강제로 배치했습니다.")
                        print(f"상대방 테이블에 카드 강제 배치: {card}")
                        return True
                print(f"강제 배치할 카드를 찾을 수 없음: {card_id}")
                self._log(f"강제 배치할 카드를 찾을 수 없습니다: {card_id}")
            else:
                print("카드 ID가 지정되지 않음")
                self._log("강제 배치할 카드가 지정되지 않았습니다.")
            return True
            
        elif item_name == "내 목표 덱과 상대 목표 덱 바꾸기":
            # 목표 덱 교환
            player.target_deck, opponent.target_deck = opponent.target_deck, player.target_deck
            self._log(f"{player.name}과(와) {opponent.name}의 목표 덱이 서로 바뀌었습니다!")
            print("목표 덱 교환 완료")
            return True
        
        # 기타 아이템들
        print(f"알 수 없는 아이템: {item_name}")
        return True
    
    def draw_card(self, player_id: str) -> bool:
        """카드 1장 획득하기 (턴 행동)"""
        if self.current_player_id != player_id or self.phase != Phase.MAIN_PHASE:
            print(f"카드 획득 실패: 턴이 아니거나 잘못된 페이즈")
            return False
        
        player = self.players[player_id]
        
        # 덱에서 카드 1장 지급
        self._give_random_card(player)
        self._log(f"{player.name}이(가) 카드 1장을 획득했습니다.")
        print(f"카드 획득 완료. 현재 손패 수: {len(player.hand)}")
        
        # 턴 종료
        self._end_turn()
        return True
    
    def draw_item(self, player_id: str) -> bool:
        """아이템 1개 획득하기 (턴 행동)"""
        if self.current_player_id != player_id or self.phase != Phase.MAIN_PHASE:
            print(f"아이템 획득 실패: 턴이 아니거나 잘못된 페이즈")
            return False
        
        player = self.players[player_id]
        
        # 아이템 1개 지급
        items = Item.get_random_items(1)
        player.items.extend(items)
        
        # 자동 방어 아이템 처리
        for item in items:
            if item == "상대방의 아이템 효과 무효화":
                player.auto_defense_count += 1
                player.items.remove(item)
        
        self._log(f"{player.name}이(가) 아이템 1개를 획득했습니다: {items[0] if items else '자동 방어 아이템'}")
        print(f"아이템 획득 완료. 현재 아이템 수: {len(player.items)}")
        
        # 턴 종료
        self._end_turn()
        return True
    
    def exchange_card(self, player_id: str, card_id: str) -> bool:
        """카드 교환"""
        if self.current_player_id != player_id or self.phase != Phase.MAIN_PHASE:
            return False
        
        player = self.players[player_id]
        
        # 손에서 해당 카드 찾기
        card_to_exchange = None
        for card in player.hand:
            if card.id == card_id:
                card_to_exchange = card
                break
        
        if not card_to_exchange:
            return False
        
        # 카드 소모
        player.hand.remove(card_to_exchange)
        card_to_exchange.location = CardLocation.CONSUMED
        
        # 새 카드 지급
        self._give_random_card(player)
        
        self._log(f"{player.name}이(가) {card_to_exchange}를 교환했습니다.")
        self._end_turn()
        return True
    
    def recall_card(self, player_id: str, card_id: str) -> bool:
        """테이블의 카드를 손으로 회수"""
        if self.current_player_id != player_id or self.phase != Phase.MAIN_PHASE:
            return False
        
        player = self.players[player_id]
        
        # 테이블에서 해당 카드 찾기
        card_to_recall = None
        for card in player.table:
            if card.id == card_id:
                card_to_recall = card
                break
        
        if not card_to_recall:
            return False
        
        # 카드를 손으로 이동
        player.table.remove(card_to_recall)
        card_to_recall.location = CardLocation.HAND
        player.hand.append(card_to_recall)
        
        self._log(f"{player.name}이(가) {card_to_recall}를 테이블에서 회수했습니다.")
        self._end_turn()
        return True

# 웹 라우트
@app.route('/')
def index():
    return render_template('index.html')

@app.route('/game/<game_id>')
def game(game_id):
    return render_template('game.html', game_id=game_id)

# Socket.IO 이벤트 핸들러
@socketio.on('connect')
def on_connect():
    print(f"클라이언트 {request.sid} 연결됨")

@socketio.on('disconnect')
def on_disconnect():
    print(f"클라이언트 {request.sid} 연결 해제됨")
    
    # 대기 중인 플레이어에서 제거
    if request.sid in waiting_players:
        waiting_players.remove(request.sid)

@socketio.on('find_match')
def on_find_match():
    """매칭 찾기"""
    player_id = request.sid
    
    print(f"플레이어 {player_id}가 매칭을 요청했습니다")
    
    if player_id in waiting_players:
        print(f"플레이어 {player_id}는 이미 대기 중입니다")
        return
    
    if len(waiting_players) == 0:
        # 첫 번째 플레이어, 대기열에 추가
        waiting_players.append(player_id)
        print(f"플레이어 {player_id}를 대기열에 추가했습니다")
        emit('waiting_for_opponent')
    else:
        # 두 번째 플레이어, 게임 시작
        opponent_id = waiting_players.pop(0)
        
        print(f"매칭 성공: {player_id} vs {opponent_id}")
        
        # 게임 생성
        game_id = str(uuid.uuid4())
        game = Game(game_id, player_id, opponent_id)
        games[game_id] = game
        
        print(f"게임 {game_id} 생성 완료")
        
        # 플레이어들을 게임 룸에 추가
        join_room(game_id, sid=player_id)
        join_room(game_id, sid=opponent_id)
        
        # 게임 시작 알림
        emit('game_found', {'game_id': game_id}, room=player_id)
        emit('game_found', {'game_id': game_id}, room=opponent_id)
        
        print(f"게임 시작 알림을 플레이어들에게 전송했습니다")
        
        # 잠시 후 초기 게임 상태 전송
        import time
        time.sleep(0.1)  # 클라이언트가 페이지를 로드할 시간을 줍니다
        game._broadcast_game_state()

@socketio.on('join_game')
def on_join_game(data):
    """게임 참가 - 소켓 재연결에 대응"""
    game_id = data['game_id']
    player_id = request.sid
    
    print(f"플레이어 {player_id}가 게임 {game_id}에 참가 시도")
    
    if game_id not in games:
        print(f"게임 {game_id}를 찾을 수 없습니다")
        emit('action_error', {'message': '게임을 찾을 수 없습니다.'})
        return
    
    game = games[game_id]
    join_room(game_id)
    
    # 플레이어가 이미 게임에 참가했는지 확인
    if player_id not in game.players:
        # 기존 플레이어 데이터를 새 소켓 ID로 이전 (소켓 재연결 처리)
        old_player_ids = list(game.players.keys())
        
        # 첫 번째 슬롯에 할당
        if len(old_player_ids) >= 1:
            old_id = old_player_ids[0]
            if old_id != player_id:
                player_data = game.players.pop(old_id)
                player_data.id = player_id
                game.players[player_id] = player_data
                
                if game.current_player_id == old_id:
                    game.current_player_id = player_id
                
                print(f"플레이어 {old_id}를 {player_id}로 이전했습니다")
        
        # 두 번째 슬롯에 할당 (이미 하나의 플레이어가 재연결된 경우)
        if len(old_player_ids) >= 2 and len([p for p in game.players.keys() if p == player_id]) == 0:
            old_id = old_player_ids[1]
            if old_id != player_id and old_id in game.players:
                player_data = game.players.pop(old_id)
                player_data.id = player_id
                game.players[player_id] = player_data
                
                if game.current_player_id == old_id:
                    game.current_player_id = player_id
                
                print(f"플레이어 {old_id}를 {player_id}로 이전했습니다")
    
    print(f"플레이어 {player_id}가 게임에 성공적으로 참가")
    print(f"현재 게임 플레이어들: {list(game.players.keys())}")
    print(f"현재 턴: {game.current_player_id}")
    print(f"게임 페이즈: {game.phase}")
    
    # 게임 상태 전송
    game_state = game._get_game_state_for_player(player_id)
    print(f"플레이어 {player_id}에게 전송하는 게임 상태:")
    print(f"  - 내 턴: {game_state['your_turn']}")
    print(f"  - 페이즈: {game_state['phase']}")
    print(f"  - 손패 수: {len(game_state['player']['hand'])}")
    print(f"  - 아이템 수: {len(game_state['player']['items'])}")
    
    emit('game_update', game_state)

@socketio.on('place_card')
def on_place_card(data):
    """카드 배치"""
    print(f"카드 배치 요청 수신: {data}")
    game_id = data['game_id']
    card_id = data['card_id']
    position = data.get('position')  # 배치 위치 (선택사항)
    player_id = request.sid
    
    print(f"게임 ID: {game_id}, 카드 ID: {card_id}, 위치: {position}, 플레이어 ID: {player_id}")
    
    if game_id in games:
        game = games[game_id]
        print(f"현재 턴: {game.current_player_id}, 요청 플레이어: {player_id}")
        success = game.place_card(player_id, card_id, position)
        
        print(f"카드 배치 결과: {success}")
        
        if success:
            game._broadcast_game_state()
        else:
            emit('action_error', {'message': '카드를 배치할 수 없습니다.'})
    else:
        print(f"게임을 찾을 수 없습니다: {game_id}")
        emit('action_error', {'message': '게임을 찾을 수 없습니다.'})

@socketio.on('draw_card')
def on_draw_card(data):
    """카드 1장 획득"""
    game_id = data['game_id']
    player_id = request.sid
    
    if game_id in games:
        game = games[game_id]
        success = game.draw_card(player_id)
        
        if not success:
            emit('action_error', {'message': '카드를 획득할 수 없습니다.'})

@socketio.on('draw_item')
def on_draw_item(data):
    """아이템 1개 획득"""
    game_id = data['game_id']
    player_id = request.sid
    
    if game_id in games:
        game = games[game_id]
        success = game.draw_item(player_id)
        
        if not success:
            emit('action_error', {'message': '아이템을 획득할 수 없습니다.'})

@socketio.on('use_item')
def on_use_item(data):
    """아이템 사용"""
    game_id = data['game_id']
    item_name = data['item_name']
    target_data = data.get('target_data', {})
    player_id = request.sid
    
    if game_id in games:
        game = games[game_id]
        success = game.use_item(player_id, item_name, target_data)
        
        if success:
            game._broadcast_game_state()
        else:
            emit('action_error', {'message': '아이템을 사용할 수 없습니다.'})

@socketio.on('exchange_card')
def on_exchange_card(data):
    """카드 교환"""
    game_id = data['game_id']
    card_id = data['card_id']
    player_id = request.sid
    
    if game_id in games:
        game = games[game_id]
        success = game.exchange_card(player_id, card_id)
        
        if success:
            game._broadcast_game_state()
        else:
            emit('action_error', {'message': '카드를 교환할 수 없습니다.'})

@socketio.on('recall_card')
def on_recall_card(data):
    """카드 회수"""
    game_id = data['game_id']
    card_id = data['card_id']
    player_id = request.sid
    
    if game_id in games:
        game = games[game_id]
        success = game.recall_card(player_id, card_id)
        
        if success:
            game._broadcast_game_state()
        else:
            emit('action_error', {'message': '카드를 회수할 수 없습니다.'})

if __name__ == '__main__':
    socketio.run(app, debug=True, host='0.0.0.0', port=5000)