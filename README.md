# 과천시장애인복지관 2027년 프로그램실 사용 계획 취합 시스템

인터넷 링크로 접속할 수 있는 웹 애플리케이션입니다.

## 기능
- 로그인 필수 (한글 입력 지원)
- 관리자 계정만 계정 생성 가능
- 최초 관리자: **admin / 1234**
- 각 계정은 본인이 작성한 내용만 수정 가능
- 관리자는 모든 내용 수정 가능
- 관리자가 프로그램실을 등록하면 메인 화면에 버튼으로 표시
- 프로그램실 클릭 시 시간표 형태의 사용 계획 입력

## 인터넷에 배포하는 방법 (추천: Render 무료)

### 1. GitHub에 코드 올리기
1. https://github.com 에서 계정 만들기 (없으면)
2. 새 저장소(Repository) 만들기 → 이름 예: `gwacheon-welfare`
3. 이 폴더의 파일들을 업로드 (또는 Git으로 push)

### 2. Render에서 배포하기
1. https://render.com 가입 (GitHub 계정으로 로그인 가능)
2. Dashboard → **New** → **Web Service**
3. 방금 만든 GitHub 저장소 연결
4. 설정:
   - **Name**: gwacheon-welfare (원하는 이름)
   - **Region**: Singapore 또는 가까운 곳
   - **Branch**: main
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `gunicorn app:app --bind 0.0.0.0:$PORT`
   - **Instance Type**: Free
5. **Create Web Service** 클릭
6. 1~2분 기다리면 `https://gwacheon-welfare.onrender.com` 같은 링크가 생김

### 주의사항 (무료 플랜)
- 15분 동안 아무도 접속하지 않으면 서버가 잠듦 → 다음 사람이 접속하면 약 1분 후 깨어남
- SQLite 데이터는 서버가 재시작되면 초기화될 수 있음 (소규모 사용에는 문제 없음)
- 관리자 비밀번호는 배포 후 바로 변경하는 것을 권장

## 로컬에서 테스트
```bash
pip install -r requirements.txt
python app.py
```
브라우저에서 http://localhost:5000 접속

## 양식
2026년 "프로그램 실별 사용현황(판넬용)" 양식을 참고한 시간표 형태입니다.
- 정/부 부서, 연락처
- 요일 × 시간대별 프로그램명 입력
