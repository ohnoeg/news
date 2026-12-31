# 세팅 가이드 (처음 하시는 분을 위한 안내)

이 문서를 따라 하시면 뉴스 대시보드가 **매일 아침 7시(한국 시간)에 자동으로 실행**되고,
결과 페이지가 웹에 공개되며, 메일로도 요약이 발송됩니다. 한 번만 설정하면 그 뒤로는
손댈 일이 없습니다. 천천히, 순서대로 따라 하시면 됩니다.

필요한 것: GitHub 계정, Gmail 계정(`goddnsska777@gmail.com`), Anthropic 계정.

---

## 1단계. GitHub 저장소 만들기

1. https://github.com 에 로그인합니다.
2. 오른쪽 위 `+` 버튼 → **New repository** 를 클릭합니다.
3. 저장소 이름을 정합니다. 예: `news-dashboard`
4. **Public**(공개)과 **Private**(비공개) 중 원하는 것을 선택합니다. 비공개로 해도
   아래 Pages 설정만 해주면 대시보드 페이지는 공개 URL로 볼 수 있습니다.
5. **Create repository** 를 누릅니다.
6. 이 프로젝트 폴더(`C:/project/news`)의 코드를 그 저장소에 올립니다(push). 예:
   ```
   git remote add origin https://github.com/<내-계정>/news-dashboard.git
   git push -u origin feature/news-dashboard
   ```
   그 뒤 GitHub 저장소 화면에서 이 브랜치를 기본 브랜치(main)로 병합(merge)해 주세요.

---

## 2단계. GitHub Pages 활성화하기

대시보드 결과 페이지(`public/index.html`)를 웹에서 볼 수 있게 해주는 기능입니다.

1. 저장소 화면 상단 메뉴에서 **Settings** 탭을 클릭합니다.
2. 왼쪽 메뉴에서 **Pages** 를 클릭합니다.
3. **Build and deployment** 항목의 **Source** 를 **GitHub Actions** 로 선택합니다.
   (브랜치를 직접 선택하는 옵션이 아니라, 반드시 "GitHub Actions"를 선택해야 합니다.)
4. 별도로 저장 버튼은 없고, 선택하면 바로 적용됩니다.

이렇게 해두면 나중에 워크플로우가 실행될 때마다 자동으로 페이지가 배포됩니다.
처음 워크플로우를 한 번 실행하고 나면(5단계), 이 Pages 화면에 대시보드 주소(URL)가
나타납니다.

---

## 3단계. Anthropic API 키 발급받기

이 대시보드는 기사를 요약할 때 Anthropic(Claude)의 API를 사용합니다.

1. https://console.anthropic.com 에 접속해서 로그인 또는 회원가입합니다.
2. 왼쪽 메뉴에서 **API Keys**(또는 **Settings → API Keys**)를 클릭합니다.
3. **Create Key** 버튼을 눌러 새 키를 만듭니다. 이름은 자유롭게 적어도 됩니다(예: `news-dashboard`).
4. 생성된 키 문자열(`sk-ant-...`로 시작)을 복사해 둡니다. **이 화면을 벗어나면 다시 볼 수 없으니
   메모장 등에 잠시 붙여넣어 두세요.**
5. 결제 수단 등록이 필요할 수 있습니다(콘솔에서 **Billing** 메뉴 안내를 따라 진행하세요).
   요청량이 많지 않으므로 비용은 적게 듭니다.

---

## 4단계. Gmail 2단계 인증 켜기 + 앱 비밀번호 발급받기

메일 발송은 `goddnsska777@gmail.com` 계정으로 이루어집니다. Gmail은 일반 비밀번호로
외부 프로그램이 로그인하는 것을 막기 때문에, 전용 "앱 비밀번호"를 따로 만들어야 합니다.

1. `goddnsska777@gmail.com` 으로 로그인한 상태에서 https://myaccount.google.com/security 로 이동합니다.
2. **2단계 인증(2-Step Verification)** 항목을 찾아 클릭하고, 아직 켜져 있지 않다면
   안내에 따라 켭니다(휴대폰 번호로 인증 코드를 받는 방식이 가장 간단합니다).
3. 2단계 인증이 켜진 뒤, 같은 보안 페이지에서 **앱 비밀번호(App passwords)** 를 검색하거나
   https://myaccount.google.com/apppasswords 로 바로 이동합니다.
   (이 메뉴는 2단계 인증을 켜야만 나타납니다.)
4. 앱 이름을 입력하는 칸에 `news-dashboard` 같은 이름을 적고 **만들기(Create)** 를 누릅니다.
5. 화면에 16자리 비밀번호(공백 포함, 예: `abcd efgh ijkl mnop`)가 나타납니다. 이것을
   복사해 둡니다. **이 화면을 닫으면 다시 볼 수 없으니** 메모장에 잠시 붙여넣어 두세요.
   (공백은 있어도 없어도 상관없습니다.)

---

## 5단계. 저장소에 시크릿(비밀값) 3개 등록하기

API 키나 비밀번호를 코드에 직접 적으면 안 되므로, GitHub 저장소의 "Secrets"에
안전하게 저장합니다. 워크플로우가 실행될 때만 이 값들을 꺼내 씁니다.

1. 저장소 화면에서 **Settings** 탭을 클릭합니다.
2. 왼쪽 메뉴에서 **Secrets and variables** → **Actions** 를 클릭합니다.
3. **New repository secret** 버튼을 클릭합니다.
4. 아래 3개를 하나씩, 이름(Name)과 값(Secret)을 정확히 맞춰서 등록합니다.

   | Name (정확히 이대로 입력) | Secret (값) |
   |---|---|
   | `ANTHROPIC_API_KEY` | 3단계에서 복사한 `sk-ant-...` 키 |
   | `GMAIL_ADDRESS` | `goddnsska777@gmail.com` |
   | `GMAIL_APP_PASSWORD` | 4단계에서 복사한 16자리 앱 비밀번호 |

   각각 이름을 입력 → 값을 붙여넣기 → **Add secret** 버튼을 누르는 과정을 3번 반복합니다.
5. 등록이 끝나면 **Settings → Secrets and variables → Actions** 화면에 3개의 이름만
   보이고 값은 보이지 않습니다(정상입니다. GitHub가 값을 가려서 보여줍니다).

---

## 6단계. 수동으로 한 번 실행해서 확인하기

매일 자동 실행되기 전에, 제대로 동작하는지 먼저 손으로 한 번 실행해 봅니다.

1. 저장소 화면 상단 메뉴에서 **Actions** 탭을 클릭합니다.
2. 왼쪽 목록에서 **Daily news dashboard** 워크플로우를 클릭합니다.
3. 오른쪽에 있는 **Run workflow** 버튼을 클릭하고, 다시 한번 녹색 **Run workflow** 버튼을
   눌러 실행을 시작합니다.
4. 몇 초 뒤 새로고침하면 실행 중인 작업이 목록에 나타납니다. 클릭해서 진행 상황을
   지켜볼 수 있습니다(보통 1~2분 정도 걸립니다).
5. 모든 단계 앞에 초록색 체크 표시가 뜨면 성공입니다.
   - 만약 빨간색 X 표시가 뜨면, 실패한 단계를 클릭해서 로그를 확인하세요. 대부분
     5단계의 시크릿 이름 오타나 값 붙여넣기 실수가 원인입니다.
6. 성공했다면 확인할 것이 두 가지입니다.
   - **대시보드 페이지**: **Settings → Pages** 화면에 나온 주소
     (`https://<내-계정>.github.io/<저장소이름>/` 형태)로 접속해서 오늘 날짜의
     뉴스 요약이 보이는지 확인합니다.
   - **메일**: `goddnsska777@gmail.com` 받은편지함에 오늘자 뉴스 요약 메일이
     도착했는지 확인합니다.

---

## 이후에는?

`.github/workflows/daily.yml` 설정에 따라 **매일 한국 시간 오전 7시**에 자동으로
실행됩니다(아무것도 하지 않아도 됩니다). 급하게 바로 다시 보고 싶을 때는 6단계의
**Run workflow** 버튼을 언제든 눌러 수동으로 다시 실행할 수 있습니다.

### 문제가 생겼을 때 체크리스트

- Actions 탭의 실행 로그에서 어떤 단계가 실패했는지 먼저 확인합니다.
- `ANTHROPIC_API_KEY` 오류 → 3단계에서 키를 다시 확인하거나 콘솔에서 사용량/결제 상태를 확인합니다.
- 메일 발송 오류(`GMAIL_ADDRESS`/`GMAIL_APP_PASSWORD`) → 4단계에서 앱 비밀번호를 다시
  발급받아 5단계 시크릿 값을 새 값으로 교체합니다(기존 시크릿을 **Update**).
- Pages 페이지가 404(없음) 에러가 날 때 → 2단계에서 Source가 "GitHub Actions"로
  되어 있는지, 그리고 워크플로우가 한 번이라도 성공적으로 끝났는지 확인합니다.
