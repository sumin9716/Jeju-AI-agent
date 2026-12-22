# 조사 노트 (docs/research)

구현에 앞서 수행한 조사 결과입니다. 설계 문서(`docs/ARCHITECTURE.md`, `docs/design/`)와 코드가 이 노트를 근거로 삼습니다.

## 반드시 알아야 할 점

- **키움 공식 명세를 직접 읽지 못했습니다.** 조사 환경에서 `openapi.kiwoom.com`, `api.kiwoom.com`, `mockapi.kiwoom.com` 접속이 막혀 있었고, 키움 서버로 요청을 보낸 적도 없습니다.
- 따라서 `KIWOOM_SPEC.md`와 `k1`~`k7` 노트의 TR ID·필드명·에러 코드·유량 제한은 **웹 검색 요약과 기억에 기반한 잠정 값**입니다. 항목마다 신뢰도 태그(`[V:출처]` 검색 요약, `[R]` 기억, `[C:n]` 출처 간 충돌, `UNKNOWN`)가 붙어 있습니다.
- 실전은 물론 모의투자 주문 전에도 `KIWOOM_SPEC.md` 9장 "Verify against official docs before live trading" 점검표와 8.6절의 탐침(probe) 계획을 먼저 수행하세요. 코드에서는 `kiwoom-agent doctor` 명령이 같은 점검을 자동화합니다.
- 수수료·세금(`m2`), 시장 규칙(`m1`)도 같은 수준의 근거입니다. 2027년 증권거래세율과 모의투자 수수료율은 확인되지 않았습니다.

## 파일 안내

| 파일 | 내용 | 근거 수준 |
|---|---|---|
| `KIWOOM_SPEC.md` | 키움 REST·WebSocket 통합 명세(구현 기준 문서). 0장 먼저 읽기 | 검색 요약 + 기억 |
| `INDEX.md` | 전체 노트 색인, 버전 고정표, 라이브러리별 DO / DO NOT, 노트 간 모순 목록 | 노트 재검증 포함 |
| `k1_auth_protocol.md` ~ `k7_tooling_competition.md` | 인증, 시세·차트, 주문, 계좌, 실시간, 유량·에러, 도구·대회 정보 | 검색 요약 + 기억 |
| `m1_krx_market_rules.md`, `m2_fees_taxes_mock.md` | KRX 시장 규칙, 수수료·세금·모의투자 | 검색 요약 + 기억 |
| `s1_llm_trading_agent_design.md` | LLM 매매 에이전트 설계 원칙 | 문헌 요약 |
| `l1_langgraph.md` ~ `l9_telegram.md` | LangGraph, Anthropic SDK, APScheduler, httpx·websockets, FastAPI, SQLite, 프런트엔드, Docker, Telegram | 설치된 버전에서 **실행으로 검증** |

노트 본문이 가리키는 `<scratch>/...` 경로와 `docs/research/<노트명>/` 아래의 탐침 스크립트는 조사 당시의 임시 작업 폴더에 있던 것으로, 저장소에는 포함하지 않았습니다.
