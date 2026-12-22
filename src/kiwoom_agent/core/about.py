"""계약 버전과 프로세스 공통 상수.

모든 패키지가 같은 값을 보도록 한 곳에 둔다. 계약(`core`)이 바뀌면 `CONTRACT_VERSION`을 올리고,
원장 스키마가 바뀌면 `SCHEMA_VERSION`을 올린다(마이그레이션이 이 값과 원장을 대조한다).
"""

from typing import Final

# docs/ARCHITECTURE.md 머리말의 계약 버전과 1:1.
CONTRACT_VERSION: Final = "1.0.0"

# 원장(ledger.sqlite3) 스키마 버전. 다르면 SchemaMismatchError로 시작을 거부한다.
SCHEMA_VERSION: Final = 1

# 피처 정의 버전(11.2절). 스냅샷에 함께 저장해 사후 분석이 같은 정의를 쓰게 한다.
FEATURE_VERSION: Final = "f1"

# 프롬프트 본문 틀과 LLM 출력 스키마(CycleDecision)의 버전. 본문 해시는 llm/prompts.py가 계산한다.
PROMPT_VERSION: Final = "p1"
DECISION_SCHEMA_VERSION: Final = "d1"

# 실거래 관문(I-1)에서 요구하는 확인 문구.
LIVE_TRADING_ACK_PHRASE: Final = "I-UNDERSTAND-REAL-MONEY"

# 종료 코드(5.4절). sysexits 관례를 따른다.
EXIT_OK: Final = 0
EXIT_WATCHDOG: Final = 70  # 이벤트 루프 정지를 워치독이 감지
EXIT_LOCKED: Final = 75  # 같은 프로필의 trader가 이미 실행 중
EXIT_CONFIG: Final = 78  # 잘못된·모순된 설정, 실거래 관문 미통과
EXIT_HARD_STOP: Final = 124  # 종료 예산 초과로 강제 종료

# 페이지네이션 한도의 계약값(5.8절). 설정으로 줄일 수는 있어도 이 값을 넘길 수 없다.
PAGE_LIMIT_DEFAULT: Final = 50
PAGE_LIMIT_MAX: Final = 200

# 이벤트 payload 직렬화 상한(6.7절).
EVENT_PAYLOAD_MAX_BYTES: Final = 4096

# LLM 출력 스키마의 고정 슬롯 수. 스키마가 닫힌 Literal이라 설정이 이 값을 넘을 수 없다.
MAX_CANDIDATE_SLOTS: Final = 12
MAX_HOLDING_SLOTS: Final = 10
