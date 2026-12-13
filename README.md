# KB 자동매매 스튜디오 (연습/실전 겸용)

KB증권 Open API 연동 및 **API 키 없이도 바로 테스트할 수 있는 연습 모드(가상계좌)**를 지원하는 파이썬(PySide6) 기반 주식 자동매매 프로그램입니다.

## 주요 기능
1. **API 키 유무와 상관없이 실행 가능**
   - **연습 모드 (가상계좌):** API 키가 없어도 **네이버 금융 무료 시세** 또는 **24시간 시뮬레이션 시세**를 이용해 가상 잔고(기본 1,000만 원)로 자동매매 조건을 안전하게 테스트할 수 있습니다.
   - **실전 모드 (KB증권 Open API):** KB증권 Open API 포털([openapi.kbsec.com](https://openapi.kbsec.com/intro))에서 발급받은 `App Key`, `App Secret`, 계좌번호를 입력하면 실계좌 주문으로 전환할 수 있습니다.
2. **조건식 생성 & 미리 만들어둔 조건식 불러오기 (JSON)**
   - 기본 내장 조건식 4종 제공 (RSI 과매도 반등, 이평선 골든크로스, 볼린저밴드 하단 스윙, 눌림목 단기 테스트)
   - 매수 조건(AND/OR 조합)과 매도/리스크 조건(익절 %, 손절 %, 트레일링 스탑, RSI, 데드크로스, 볼린저 상단, 목표가)을 자유롭게 편집
   - 조건식을 `.json` 파일로 **내보내기 / 불러오기**하여 다른 사람과 조건식만 따로 공유 가능
3. **공유 가능한 단일 `.exe` 파일 & 로컬 키 암호화**
   - API 키와 텔레그램 토큰은 Windows DPAPI로 현재 PC 사용자 계정에 암호화되어 `data/settings.json`에 저장됩니다.
   - `dist\KB_AutoTrader.exe` 파일만 공유하면 타인에게 내 API 키나 거래 내역이 절대 노출되지 않습니다.
4. **안전장치 & 편의 기능**
   - 일일 최대 손실 한도(서킷 브레이커), 장 운영 시간 체크(장외 테스트 허용 옵션), 재주문 쿨다운, 분할 매수 횟수 제한
   - 거래 내역 CSV 내보내기, 가상계좌 초기화, 선택적 텔레그램 알림

## 실행 및 `.exe` 빌드 방법
- **개발 모드 실행:**
  ```powershell
  .\.venv\Scripts\python.exe main.py
  ```
- **공유용 `.exe` 빌드:**
  `build_exe.bat`을 더블클릭하거나 아래 명령어를 실행합니다.
  ```powershell
  .\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm kb_autotrader.spec
  ```
  빌드가 완료되면 `dist\KB_AutoTrader.exe` 파일이 생성됩니다.

## 화면 미리보기 (스크린샷 가이드)

> 전체 스크린샷 사용 설명서는 `docs/사용법_가이드.html` (또는 배포 폴더의 `dist/사용법_가이드.html`) 파일을 브라우저로 열어 확인하실 수 있습니다.

### 1. 대시보드 & 감시종목
![대시보드](docs/images/01_dashboard.png)

### 2. 조건식 관리 (생성 / JSON 불러오기 & 내보내기)
![조건식 관리](docs/images/02_presets.png)

### 3. 거래 내역 (CSV 내보내기 / 가상계좌 초기화)
![거래 내역](docs/images/03_orders.png)

### 4. KB증권 Open API & 안전장치 설정
![API 및 환경 설정](docs/images/04_settings.png)

