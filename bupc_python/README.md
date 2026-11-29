# BUPC Kiosk — 웹 배포 버전

## 시작하기

이 폴더는 GitHub → Streamlit Community Cloud → Supabase 순서로 배포하는 프로젝트입니다.
Python 3.12를 선택하세요. 기존 키오스크 기능과 사이드바/리바이 수정이 포함되어 있습니다.

- **온라인 실행 파일: cloud_app.py** — Supabase 공유 기록, 접속 비밀번호, 관리자 비밀번호가 필요합니다.
- **로컬 실행 파일: run.py** — 기존처럼 PC의 SQLite 파일을 사용합니다.
- 온라인 앱은 모든 접속자가 같은 현재 토너먼트를 공유합니다.
- 실제 배포는 아직 하지 않았습니다. 아래에서 본인의 계정과 Secrets를 설정해야 합니다.

## 1. Supabase 데이터베이스 만들기

1. https://supabase.com 에서 로그인하고 New project를 만드세요.
2. 프로젝트의 데이터베이스 비밀번호를 보관하세요. 이 비밀번호는 앱 관리자 비밀번호와 다릅니다.
3. SQL Editor → New query에서 이 폴더의 `database_setup.sql` 전체 내용을 붙여넣고 Run을 누르세요.
4. 프로젝트 상단 Connect에서 **Session pooler** 연결 문자열(포트 5432)을 복사하세요.
   IPv4 환경에서도 연결 가능한 Session pooler를 권장합니다.
5. `[YOUR-PASSWORD]` 부분을 프로젝트 데이터베이스 비밀번호로 바꾸세요.
   비밀번호에 @, :, /, #, % 같은 문자가 있으면 URL 인코딩이 필요합니다.
   예: @ → %40, # → %23. 전체 URL이 아니라 비밀번호 부분만 인코딩하세요.
6. 연결 문자열 끝에 `?sslmode=require`를 넣으세요. 이미 ?가 있다면 `&sslmode=require`를 사용합니다.

예시(실제 연결 정보로 바꿔야 합니다):

```text
postgresql://postgres.PROJECT_REF:YOUR_ENCODED_PASSWORD@YOUR_POOLER_HOST:5432/postgres?sslmode=require
```

이 앱은 Supabase의 API URL/anon key 대신 PostgreSQL 연결 문자열을 사용합니다.
`bupc_private`는 Data API에 노출하지 마세요. SQL은 이 전용 스키마에만 표를 만듭니다.

## 2. GitHub에 코드 올리기

GitHub에서 새 저장소를 만드세요. Private으로 시작해도 됩니다.
**이 bupc_python 폴더 안의 내용 전체가 저장소 최상위에 오도록** 올리세요.

최상위에 cloud_app.py, app.py, requirements.txt, .streamlit 폴더, assets 폴더가 있어야 합니다.
VS Code에서 이 bupc_python 폴더를 Open Folder로 여세요.
Source Control → Initialize Repository → 파일 Commit → Publish to GitHub를 사용할 수 있습니다.

`.streamlit/config.toml`과 `assets/blinds_up.wav`도 반드시 올리세요.
`.gitignore`는 `.venv`, `data`, 실제 `secrets.toml`을 업로드에서 제외합니다.
직접 웹으로 파일을 업로드할 때도 실제 비밀번호나 참가자 DB 파일을 올리지 마세요.

## 3. Streamlit에 배포하기

1. https://share.streamlit.io 에서 로그인하고 GitHub를 연결하세요.
2. Create app에서 방금 만든 저장소와 main 브랜치를 선택하세요.
3. Main file path에 **cloud_app.py**를 입력하세요. app.py나 run.py가 아닙니다.
4. Advanced settings에서 Python **3.12**를 선택하세요.
5. Secrets에 다음을 붙여넣고 세 값을 본인의 값으로 바꾸세요.

```toml
BUPC_DATABASE_URL = "postgresql://postgres.PROJECT_REF:YOUR_ENCODED_PASSWORD@YOUR_POOLER_HOST:5432/postgres?sslmode=require"
BUPC_ADMIN_PASSWORD = "여기에_새로운_관리자_비밀번호"
BUPC_ACCESS_PASSWORD = "여기에_EBoard용_접속_비밀번호"
```

6. Deploy를 누르세요. 완료되면 `https://선택한이름.streamlit.app` 주소가 생깁니다.
7. 접속 비밀번호로 입장한 뒤 관리자 비밀번호로 Unlock admin controls를 누르세요.
8. Setup에서 테스트 토너먼트를 만들고 두 브라우저에서 같은 기록이 보이는지 확인하세요.

`secrets.example.toml`은 형식 예시입니다. 그대로 쓰면 실행되지 않습니다.
관리자 비밀번호에는 기본값이 없습니다. 설정하지 않으면 관리자 기능이 잠깁니다.
이메일별 접근 제한이 필요하면 Streamlit의 앱 공유 설정에서도 제한할 수 있습니다.

## 4. 처음 사용할 때 확인

- 테스트 참가자를 등록하고 다른 브라우저에서 Players를 열어 같은 기록을 확인하세요.
- Rebuys를 늘리면 Entries와 Paid가 늘어납니다. **Save**를 눌러 저장하세요.
- 다른 관리자가 먼저 수정한 경우 이전 화면으로 덮어쓰지 않고 오류를 보여줍니다.
  브라우저를 새로고침한 뒤 최신 내용을 보고 다시 수정하세요.
- Cloud 관리 화면에서 앱을 재시작한 다음 기록이 유지되는지 확인하세요.
- Clock의 Test sound를 눌러 비프음과 영어 “Blinds up”을 확인하세요.
- 처음에는 브라우저가 자동 재생을 막을 수 있습니다. 오디오 Play를 한 번 누르세요.
- 스피커에 연결한 창 하나에서만 level-up sound를 켜 두면 중복 알림을 피할 수 있습니다.
- Clock 화면을 열어 두어야 해당 화면에서 레벨 변경 소리가 납니다.
  다른 메뉴에 있는 동안 지난 레벨 알림은 복귀할 때 재생하지 않습니다.
- Clock/Seating 화면은 주기적으로 갱신됩니다. 다른 화면은 조작하거나 새로고침하면 최신 값을 읽습니다.

## 5. 기존 PC 기록 옮기기 (선택)

온라인 DB가 비어 있을 때만 가져올 수 있습니다. 먼저 온라인 Setup에서 새 이벤트를 만들지 마세요.
이미 데이터가 있다면 가져오기는 거부하고 기존 기록을 덮어쓰지 않습니다.

1. 기존 로컬 키오스크를 종료하세요.
2. 이 새 폴더 안 `.streamlit/secrets.toml`을 만들고 위의 실제 Secrets를 넣으세요.
3. 이 새 폴더의 PowerShell에서 아래 명령을 **한 줄씩** 실행하세요.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe import_local_data.py "C:\기존폴더\bupc_python\data\kiosk.sqlite3"
```

실제 기존 파일 경로로 바꾸세요. 현재 토너먼트, 기본 설정, 보관된 토너먼트를 함께 복사합니다.
원본 PC 파일은 변경하지 않으며, 가져온 타이머는 일시정지됩니다.
이후 로컬 SQLite와 온라인 DB는 서로 별개입니다. 토너먼트 운영은 온라인 앱에서 진행하세요.

## 6. 로컬에서 확인하기

기존 방식은 `Start_Kiosk.bat` 또는 `.\.venv\Scripts\python.exe run.py`입니다.
로컬 관리자 비밀번호에는 기본값이 없습니다. 처음 실행하기 전에 `.streamlit/secrets.toml` 파일을 만들고
`BUPC_ADMIN_PASSWORD = "원하는_비밀번호"` 한 줄을 넣으세요. 이 파일은 GitHub에 올라가지 않습니다.
온라인 DB 연결을 PC에서 확인하려면 `.streamlit/secrets.toml`을 만든 후 다음을 실행하세요.

```powershell
.\.venv\Scripts\python.exe -m streamlit run cloud_app.py
```

## 파일 구성

- app.py: 화면, 등록, 편집, 관리자 조작
- engine.py: 좌석 추첨, 참가자 통계, 블라인드 계산
- storage.py: 로컬 SQLite 저장
- storage_postgres.py: 온라인 PostgreSQL 저장과 동시 수정 처리
- cloud_app.py: 온라인 설정 확인 및 시작
- display.py: 시계와 좌석 화면
- sounds.py / assets/blinds_up.wav: 비프음과 미리 생성한 영어 음성
- database_setup.sql: Supabase 초기 테이블 설정
- import_local_data.py: 기존 기록을 빈 온라인 DB로 복사

음성은 eSpeak NG로 미리 생성한 합성 음성입니다. 기존 Windows 음성과 목소리가 다를 수 있습니다.
배포 서버에서 Windows 음성 기능이나 별도의 음성 API가 필요하지 않습니다.

## 검증 및 운영 참고

로컬 기능 검사는 `python -m unittest discover -s tests -v`로 실행합니다.
실제 Supabase 접속과 배포는 사용자의 계정/연결 정보 설정 후 확인해야 합니다.
서버를 꺼도 DB에 기록은 남지만 앱/DB 호스팅 서비스의 중지·휴면·장애 시에는 접속이 안 될 수 있습니다.
유료 플랜을 자동으로 신청하지 않습니다. 서비스의 현재 요금과 제한을 계정에서 확인하세요.
토너먼트 전날 한 번 접속해서 작동과 소리를 확인하고, Players의 JSON 백업도 보관하세요.

공식 안내:
- https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy
- https://docs.streamlit.io/develop/concepts/connections/secrets-management
- https://supabase.com/docs/guides/database/connecting-to-postgres
