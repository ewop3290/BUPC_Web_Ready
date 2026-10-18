BUPC — 성능 변경 전 원본 복원

복원 기준
비밀번호를 한 번만 입력하도록 바꾼 직후의 웹 버전입니다.
등록 화면 최적화 및 이후 성능 업데이트를 모두 제외했습니다.
app.py / cloud_app.py: BUPC_Single_Login_Update 원본과 동일
display.py / engine.py: BUPC_Web_Ready 원본과 동일

이 ZIP은 기존 프로젝트에 적용하는 교체 파일입니다.
독립 실행용 전체 프로젝트나 새 가상환경이 아닙니다.

Streamlit 웹사이트에 적용
1. ZIP을 풀고 app.py, cloud_app.py, display.py, engine.py 4개를 확인하세요.
2. GitHub에서 Streamlit에 연결한 저장소와 배포 브랜치를 여세요.
   기존 cloud_app.py가 들어 있는 폴더를 여세요.
   예: Main file path가 bupc_python/cloud_app.py라면 bupc_python 폴더입니다.
   Main file path가 cloud_app.py라면 저장소의 맨 위 폴더입니다.
3. 그 폴더에서 Add file → Upload files로 4개 파일을 한꺼번에 올리고
   Commit changes를 눌러 기존 파일을 교체하세요.
   ZIP 자체를 올리거나 별도의 새 폴더 안에 넣지 마세요.
4. 같은 폴더에 clock_browser.js와 busy_browser.js가 있다면 삭제해도 됩니다.
   복원된 Python 파일은 이 두 파일을 읽거나 실행하지 않습니다.
5. https://share.streamlit.io 에서 앱 옆 ⋮ → Reboot → Reboot를 누르세요.
   이 작업은 브라우저 새로고침이 아니라 앱 서버 재시작입니다.
   실행 중인 다른 사용자의 연결도 잠시 끊깁니다.
6. 열어 둔 앱 탭과 별도 clock display 탭을 모두 닫고 앱 주소를 다시 여세요.
7. 로그인 → Clock → 필요하면 Start / Resume를 누르세요.
   숫자가 내려가는지, Pause에서 멈추는지 확인하세요.
   시간 초기화를 원하지 않는다면 Restart level은 누르지 마세요.

로컬 VS Code에서 실행하는 경우
실행 중인 터미널에서 Ctrl+C를 한 번 눌러 종료합니다.
run.py가 있는 bupc_python 폴더에서 다음 한 줄로 다시 실행합니다.
  .\.venv\Scripts\python.exe run.py
브라우저의 기존 앱 탭도 닫고 다시 여세요.

보존되는 것
이 교체 파일에는 데이터베이스, Secrets, 음성 WAV가 들어 있지 않습니다.
기존 Supabase 데이터와 assets/blinds_up.wav는 그대로 사용합니다.
데이터베이스 초기화나 database_setup.sql 재실행은 필요하지 않습니다.
타이머가 실행 중이었다면 재시작 중에도 저장된 시작 시각을 기준으로 시간이 흐릅니다.

검증 범위
4개 파일을 위 원본 ZIP과 바이트 단위로 비교했습니다.
Python에서 초 단위 시간 감소, 레벨 전환, 일시정지/재개를 확인했습니다.
실제 배포 사이트의 브라우저 깜빡임은 직접 확인하지 못했습니다.
교체와 Reboot 후에도 문제가 계속되면 실제 앱 주소와 배포 Main file path를
확인해야 합니다. 코드 롤백과 화면 문제 해결을 같은 것으로 단정할 수는 없습니다.
