<p align="center">
  <a href="README.md">English</a> | <a href="README.zh-Hans.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.de.md">Deutsch</a> | <b>한국어</b> | <a href="README.fr.md">Français</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a>
</p>

# Bean Network Tester 🫘 - 나쁜 네트워크 환경 시뮬레이터
<p align="center">
  <b>팔로우하기:</b>
  &nbsp
  <a href="https://discord.gg/bDTu8HX"><img src="https://cdn.simpleicons.org/discord/5865F2" alt="Discord" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://facebook.com/donislawdev"><img src="https://cdn.simpleicons.org/facebook/0866FF" alt="Facebook" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://x.com/donislawdev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/x/FFFFFF"><img src="https://cdn.simpleicons.org/x/000000" alt="X (Twitter)" height="26" align="absmiddle"></picture></a>
  &nbsp
  <a href="https://bsky.app/profile/donislawdev.bsky.social"><img src="https://cdn.simpleicons.org/bluesky/0285FF" alt="Bluesky" height="26" align="absmiddle"></a>
  &nbsp
 <a href="https://store.steampowered.com/developer/DonislawDev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/steam/FFFFFF"><img src="https://cdn.simpleicons.org/steam/000000" alt="Steam" height="26" align="absmiddle"></picture></a>
</p>

[![CI](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml/badge.svg)](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/donislawdev/BeanNetworkTester?sort=semver)](https://github.com/donislawdev/BeanNetworkTester/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/donislawdev/BeanNetworkTester/total)](https://github.com/donislawdev/BeanNetworkTester/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/donislawdev/BeanNetworkTester/badge)](https://scorecard.dev/viewer/?uri=github.com/donislawdev/BeanNetworkTester)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/14154/badge)](https://www.bestpractices.dev/projects/14154)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624)

**Bean Network Tester**는 테스터와 개발자를 위한 도구로, 나쁜 연결 환경에서 애플리케이션이 어떻게
동작하는지 확인할 수 있습니다. Clumsy나 NetLimiter처럼 네트워크를 일부러 열화시킬 수 있습니다.
핑을 늘리고, 패킷을 버리고, 속도를 제한하고, 연결을 끊는 것 등이 가능합니다. 동작 방식은
**[WinDivert](https://www.reqrypt.org/windivert.html)** 드라이버(**[PyDivert](https://github.com/ffalcinelli/pydivert)**를 통해)로
트래픽을 가로채는 것이며, 툴팁이 있는 알기 쉬운 창 인터페이스와 CI용 명령줄 모드를 모두 제공합니다.

⭐ **시간을 아껴 주었다면 별을 눌러 주세요.** 다음에 이 도구가 필요한 테스터가 이 프로젝트의 존재를
알게 되는 방법이 바로 그것입니다.

**할 수 있는 일**

- **지연과 지터 추가** - 고정 또는 무작위 지연, 그리고 가끔 발생하는 스파이크.
- **패킷 버리기, 손상시키기, 복제하기** - 실제 무선 링크가 끊기는 것처럼 손실을 연속으로 발생시킬 수 있습니다.
- **다운로드/업로드 속도 제한** - 정한 KB/s로 제한하며, 패킷을 버리기 시작하기 전에 대기 지연을
  더하는 버퍼가 있습니다.
- **연결 끊기** - TCP 리셋, 끊어진 링크, 아예 맺어지지 않는 새 연결.
- **링크를 껐다 켜기** - 끊겼다 돌아오기를 반복하는 장애.
- **패킷만이 아니라 경로도 망가뜨리기** - MTU 블랙홀, NAT 방식의 유휴 타임아웃, 응답만 들여보내는 NAT.
- **포트 또는 IP 차단** - 작은 내장 방화벽, 그리고 LAN 모드(인터넷 없음)와 인터넷 전용(로컬 네트워크
  없음).
- **앱 하나만 겨냥** - 프로세스 이름, PID, IP, 포트 또는 주소 체계 하나로 지정합니다.
- **프로필과 저장한 설정** - 56k 모뎀, 카페 와이파이, 위성, 기내 와이파이 등.
- **시나리오 실행** - 네트워크를 스스로 바꾸는, 시간이 지정된 단계들.
- **속도 제한 스케줄** - 시나리오를 작성하지 않고도 속도를 반복해서 바꾸는 타임라인.
- **시드로 재현** - 똑같은 무작위 손실과 지터를 그대로 재생합니다.
- **버그 넘겨주기** - 모든 설정, 카운터, 실행을 반복하는 명령줄이 담긴 보고서.
- **실시간 관찰** - 차트, 카운터, 검색 가능한 연결 표, 이벤트 로그.
- **CSV로 내보내기** - 세션 통계와 연결 표의 스냅샷.
- **명령줄 모드** - 종료 코드와 JSON 출력을 갖춰 CI에서 스크립트로 쓸 수 있습니다.
- **테스트 안에서** - pytest 픽스처와 Playwright Test 픽스처가 테스트 하나 동안 실제 네트워크를
  느리게 합니다. 대상은 서버 하나입니다.
- **AI 어시스턴트와 함께** - Claude, Codex, VS Code의 Copilot 등 어시스턴트 앱이 Settings에서
  켜면 사용자와 함께 테스트를 계획하고 실행할 수 있습니다.
- **같은 창 안의 네트워크 도구** - 그래프, 지터, 패킷 손실을 보여 주는 연속 ping, TCP와 UDP
  포트 스캐너, 통화를 위한 NAT와 TURN 점검, 이 컴퓨터의 모든 소켓과 그것을 쥔 프로그램, 어떤 로컬
  포트가 비어 있는지 확인, TCP 연결마다의 상태, 네트워크 어댑터.
- **텔레메트리 없음, 스스로는 아무것도 보내지 않음**

<p align="center">
  <img src="docs/demo.gif" alt="실시간 핑에 지연과 패킷 손실을 더하는 Bean Network Tester" width="820">
</p>

<p align="center">
  <a href="https://github.com/donislawdev/BeanNetworkTester"><img src="docs/star.gif" alt="마음에 드셨나요? GitHub에서 Bean Network Tester에 별을 눌러 주세요" width="820"></a>
</p>

**목차**

- [빠른 시작 (3단계)](#빠른-시작-3단계)
- [언어](#언어)
- [요구 사항](#요구-사항)
- [창 화면](#창-화면)
- [모든 옵션 설명](#모든-옵션-설명)
- [필터 구문 (프로세스 / IP / 포트)](#필터-구문-프로세스--ip--포트)
- [통계 (카운터의 의미)](#통계-카운터의-의미)
- [설정 파일](#설정-파일)
- [명령줄 모드 (CLI)](#명령줄-모드-cli)
- [AI 어시스턴트 (MCP)](#ai-어시스턴트-mcp)
- [Connections 열](#connections-열)
- [CSV 내보내기](#csv-내보내기)
- [시나리오 파일 형식](#시나리오-파일-형식)
- [CI/CD 활용 예시](#cicd-활용-예시)
- [.exe 빌드하기](#exe-빌드하기)
- [주의 사항 (버그를 등록하기 전에 읽으세요)](#주의-사항-버그를-등록하기-전에-읽으세요)
- [테스트](#테스트)
- [프로젝트 구조](#프로젝트-구조)
- [동작 원리 (간단히)](#동작-원리-간단히)
- [참고 사항과 제한 사항](#참고-사항과-제한-사항)
- [Bean Network Tester를 다룬 글](#bean-network-tester를-다룬-글)
- [기여하기](#기여하기)
- [프로젝트 후원](#프로젝트-후원)
- [작성자](#작성자)
- [라이선스](#라이선스)
- [서드파티 구성 요소](#서드파티-구성-요소)
- [개인정보 보호: 텔레메트리 없음](#개인정보-보호-텔레메트리-없음)
- [SmartScreen과 백신 프로그램에 대한 안내](#smartscreen과-백신-프로그램에-대한-안내)

## 빠른 시작 (3단계)

1. `BeanNetworkTester`를 내려받습니다. **zip**은 아무것도 설치하지 않고 실행할 수 있고, **`.msi`**는
   컴퓨터의 모든 사용자를 위해 `PATH`와 시작 메뉴에 설치합니다(관리자 권한이 필요합니다).
   직접 빌드할 수도 있습니다: `pyinstaller --noconfirm BeanNetworkTester.spec`.
2. `BeanNetworkTester.exe`를 실행합니다. 프로그램이 **스스로 관리자 권한을 요청합니다**
   (WinDivert에 필요합니다). 저장소에서 실행하려면: `python bean_network_tester.py`.
3. "Profiles" 목록에서 프리셋을 고르고(예: "3G network") **START**를 누릅니다.

**같은 파일**이 텍스트 모드로도 동작합니다: `BeanNetworkTester.exe --simulate --loss 10 --duration 5`.

창 상단의 "Active: ..." 표시줄은 지금 하고 있는 일을 요약해 줍니다
(예: *Active: +150 ms ping, 1% loss, download <= 384 KB/s*). 어떤 필드든 마우스를 올리면 그 필드가
하는 일을 설명하는 툴팁이 나타납니다.

> 참고: 프리셋을 선택하면 필드만 채워질 뿐이며, 열화는 **START**를 눌러야 시작됩니다.
> 관리자 권한이 없으면 WinDivert 드라이버가 로드되지 않습니다.

아래의 전체 설명서가 아니라 특정한 작업 하나를 찾고 계신가요?
[웹사이트의 가이드](https://beannetworktester.donislawdev.com/ko/)가 패킷 손실, 지연, 속도 제한, 앱 하나만
겨냥하기, 인터넷 없이 테스트하기를 차례로 다루며, 각각 시도해 볼 만한 숫자와 그것을 실행하는 명령이
들어 있습니다. 두 가지 가이드가 더 있는데, 어떤 프로그램이 포트를 잡고 있는지 찾는 방법과
`tc netem`이나 Network Link Conditioner 대신 쓸 것을 다룹니다. 가이드는 영어와 폴란드어부터 아랍어와
베트남어까지 22개 언어로 제공됩니다.

## 언어

번역은 **`lang/<code>.json`** 파일에 들어 있습니다(기본 제공: `lang/en.json`, `lang/pl.json`,
그리고 중국어 간체인 `lang/zh.json`). 시작할 때 앱은 **`lang/` 디렉터리를 검색**하여 사용할 수 있는
언어를 자동으로 찾아냅니다. 시작 언어는 일치하는 번역이 있으면 시스템 로캘을 따르고, 없으면 영어로
돌아갑니다. 중국어 번체로 설정된 시스템도 영어를 받습니다. 기본 제공 파일은 간체이고, 두 가지는
같은 말의 두 표기가 아니라 서로 다른 문자 체계이기 때문입니다. 설정 창(오른쪽 위 모서리의 톱니바퀴)의
**Language** 목록에서 언제든 바꿀 수 있으며, 현재 설정을 유지한 채 선택한 언어로 UI가 다시 구성됩니다.

인터페이스의 **모든 것**이 번역됩니다: 탭, 레이블, 버튼, 툴팁, 열 머리글, 통계, 세션 패널, 이벤트 로그,
로그 메시지, 대화 상자, 오류 메시지(사용자에게 표시되는 예외). 코드는 **키**(예: `app.tabs.statistics`)만
사용하고 텍스트는 언어 파일에서 가져옵니다. 선택한 언어에 키가 없으면 영어를 쓰고, 그것도 없으면
최후의 수단으로 키 자체를 표시합니다. (명령줄, 즉 CLI는 시스템 언어와 UI 언어에 관계없이 **항상
영어**입니다.)

**새 언어 추가**에는 코드 변경이 필요 없습니다. `lang/en.json`을 예를 들어 `lang/de.json`으로 복사하고,
값을 번역하고, 헤더 `"_meta": {"code": "de", "name": "Deutsch"}`를 채우면 됩니다. 다시 시작하면 그
언어가 목록에 나타납니다. 손상된 언어 파일은 건너뜁니다(앱이 비정상 종료되지 않습니다).

## 요구 사항

- Windows 10/11(64비트), Python 3.10 이상(tcl/tk 옵션 포함)
- 관리자 권한
- `pydivert`(트래픽 캡처), `psutil`(대체 수단, 아래 참고)

소스에서 설치하는 것은 Python 3.10 이상에서 동작합니다. CI는 **3.15에서만** 테스트하고 빌드합니다.
배포되는 `.exe`가 그 버전으로 고정(freeze)되기 때문이며, 더 낮은 버전도 지원하지만 커밋마다 다시
검증하지는 않습니다.

Windows에서 Python 3.10~3.12는 시간을 15.6 ms 단위로 측정합니다. 모든 패킷이 그 시계로 시간을 재므로,
한 단위보다 세밀한 지연, 지터, 속도 제한은 단위의 정수배로 나타나며 `--doctor`가 이에 대해 경고합니다.
Python 3.13 이상과 `.exe`는 마이크로초 단위로 측정합니다.

`psutil`은 도구와 함께 설치되지만, Windows에서 프로세스 대상 지정이 동작하게 하는 것은 아닙니다.
Windows에서는 소켓 표와 프로세스 이름을 OS에서 직접 가져오며, `psutil`을 완전히 제거해도 대상 지정은
계속 동작합니다(측정 결과: 포트 310개가 매핑되었고, 이름 37개 중 37개가 확인되었습니다). `psutil`은
그 밖의 모든 환경을 위한 대체 수단이며, 엔진 테스트가 드라이버 없이 Linux에서 실행되는 것도 그 덕분입니다.

### Docker 이미지

1.1.0부터 모든 안정 버전은 컨테이너 이미지 `ghcr.io/donislawdev/beannetworktester`로도 나오며,
버전과 `latest` 태그가 붙습니다. 릴리스 후보에는 없습니다. Linux 패키지를 그대로 Ubuntu 24.04에
올린 x86_64용입니다. 명령줄만 들어 있고 창은 없으며, 인수 없이
실행하면 `--help`를 출력합니다.

캡처에는 Docker 기본값 외에 세 가지 capability가 필요하고 `--privileged`는 필요 없습니다. 이름이
`api`인 컨테이너에서 주소 하나로 가는 트래픽을 느리게 하려면:

```bash
docker run --rm --network container:api --cap-add BPF --cap-add PERFMON --cap-add NET_ADMIN \
  ghcr.io/donislawdev/beannetworktester:1.2.0 --dst-ip 203.0.113.10 --latency 100 --duration 60
```

Docker Compose에서는 느리게 할 서비스 옆에 이렇게 씁니다. 여기처럼 `--dst-ip`도 `--dst-port`도
없으면 그 서비스의 모든 트래픽이 느려집니다:

```yaml
services:
  api:
    image: your-api-image
  slow-network:
    image: ghcr.io/donislawdev/beannetworktester:1.2.0
    network_mode: "service:api"
    cap_add: [BPF, PERFMON, NET_ADMIN]
    command: ["--latency", "200", "--loss", "2", "--duration", "300"]
```

- **어떤 트래픽에 닿는가.** `--network container:<이름>`(Compose에서는 `network_mode:
  "service:<이름>"`)은 프로그램을 그 컨테이너의 네트워크에 넣습니다. 그 네트워크 안의 모든
  프로그램에 닿으며, 같은 방법으로 그 안에서 시작한 다른 컨테이너도 포함되지만, 호스트나 자기
  네트워크를 가진 컨테이너에는 닿지 않습니다. `--dst-ip`, `--dst-port`, `--target`으로 좁힐 수
  있습니다.
- **그 컨테이너 안의 프로그램 하나.** `--target <이름>`에는 `--pid container:<이름>`도 필요합니다.
  없으면 다른 컨테이너의 프로세스를 보지 못하고, 아무것도 느리게 하지 않는다고 알립니다.
- **Linux 호스트 자체의 프로그램.** `--network host --pid host`에 `--cap-add SYS_PTRACE
  --security-opt apparmor=unconfined`를 더합니다. 둘 중 하나라도 없으면 컨테이너 밖 프로그램의
  연결을 읽는 것이 거부됩니다(Ubuntu 26.04에서 측정). `--network host`에서는 세션이 호스트 자체의
  트래픽을 바꾸므로 `--target`, `--dst-ip`, `--dst-port`로 좁히고 `--duration`으로 짧게 하세요.
- **Windows와 macOS의 Docker Desktop.** 컨테이너는 Docker 자체 가상 머신에서 실행됩니다.
  이미지는 컨테이너의 트래픽만 바꾸고 Windows나 macOS 프로그램의 트래픽은 바꾸지 않습니다.
  Windows 프로그램에는 Windows 버전을 쓰세요.
- **Apple silicon과 다른 arm64 머신.** 이미지는 x86_64이므로 그곳에서는 Docker가 에뮬레이션으로
  실행하며, 캡처가 동작하지 않을 수 있습니다. Colima의 QEMU 에뮬레이션을 쓰는 M2 Mac에서 측정한
  결과, 이미지는 시작되고 `--simulate`도 동작하지만 캡처는 곧바로
  `Function not implemented`로 멈췄습니다.
- **파일.** `--log-conns`, `--repro-out`, CSV 파일, `--scenario` 파일을 위해 폴더를 `/work`에
  마운트하세요(`-v "$PWD:/work"`). 파일은 root 소유가 됩니다.
- **중지.** `docker stop`은 세션을 깨끗하게 끝내고(종료 코드 143) 트래픽은 바로 정상으로
  돌아옵니다. `docker kill` 뒤에는 약 3초 안에 다시 흐릅니다.

모든 측정값이 담긴 안내:
[Docker에서 네트워크 지연 시뮬레이션](https://beannetworktester.donislawdev.com/ko/docker-neteuwokeu-jiyeon/).
받은 이미지를 확인하려면:

```bash
gh attestation verify oci://ghcr.io/donislawdev/beannetworktester:1.2.0 --owner donislawdev --predicate-type https://slsa.dev/provenance/v1
```

### 테스트에서: pytest와 Playwright

1.1.0부터 모든 안정 릴리스는 Python 패키지와 npm 패키지로도 나옵니다. 둘 다 이름은
`beannetworktester`이며, 느리거나 손실이 있거나 끊기는 네트워크가 필요한 테스트를 위한 것입니다.
각각 그 릴리스의 Windows x64용과 Linux x64용 프로그램을 담고 있고, 테스트 하나 동안 실행합니다.
대상은 서버나 테스트 자신의 프로세스이며 컴퓨터 전체가 아니고, 테스트가 끝나면 멈춥니다.

```python
# pip install beannetworktester
def test_checkout_survives_a_slow_api(bad_network):
    bad_network(server="http://localhost:8000", latency=300, loss=2)
    ...
```

```js
// npm install --save-dev beannetworktester
import { test, expect } from 'beannetworktester/playwright';

test('the spinner shows on a slow network', async ({ page, badNetwork }) => {
  await badNetwork({ server: 'http://localhost:3000', latency: 800 });
  await page.goto('http://localhost:3000');
});
```

- 설정은 이 프로그램의 플래그 이름 그대로입니다. 예를 들어 `latency`, `jitter`, `loss`,
  `preset`입니다.
- 네트워크를 바꾸려면 Windows에서는 관리자 권한이, Linux에서는 root나 비밀번호 없는 `sudo`가
  필요합니다. GitHub의 Windows와 Ubuntu 러너에는 둘 다 있습니다.
- Playwright만으로는 페이지를 오프라인으로 만들거나 Chromium을 느리게 할 수 있을 뿐입니다. 이것은
  네트워크 자체에 작용하므로 Chromium, Firefox, WebKit이 똑같이 느려지고 WebSocket도 포함됩니다.
- 한 컴퓨터에서는 한 번에 세션 하나만 실행되므로, 병렬 테스트 워커는 서로를 기다립니다.

나머지는 각 패키지의 페이지에 있습니다: [PyPI](https://pypi.org/project/beannetworktester/)와
[npm](https://www.npmjs.com/package/beannetworktester).

## 창 화면

창은 **화면과 시스템 배율(DPI)에 맞춰 조정됩니다**. 초기 크기는 해상도에서 계산하며(1366x768에 맞고
Full HD / 2K / 4K에서는 커집니다), 열 너비, 표 행 높이, 차트 여백, 텍스트 줄바꿈 등 모든 치수가 글꼴에
따라 확대·축소됩니다. 프로그램은 스스로 **Per-Monitor-V2 DPI 인식**을 선언하므로, 배율이 다른 두 번째
모니터로 창을 옮겨도 인터페이스가 흐려지지 않습니다.

창의 크기와 위치, 선택한 탭, 언어, 접은 섹션, 로그/탭 분할 위치, Connections 표와 이벤트 로그의
정렬 순서, 각 표의 배치는
`bean_network_tester_ui.json`(프로필 옆)에 기억됩니다. 저장된 위치는 사용하기 전에 검증합니다. 두 번째
모니터에 두었던 창은 그곳에서 다시 열리고, 그 모니터가 없어졌다면 현재 화면의 가운데로 돌아옵니다.

**모든 표를 원하는 대로 배치할 수 있습니다.** 열 머리글을 끌면 열이 옮겨지고, 마우스 오른쪽 버튼으로
누르면 열을 숨기거나 한 칸 옮길 수 있습니다. 표의 오른쪽 위 모서리에 있는 버튼은 모든 열의 목록을 열며,
여기서 어떤 열을 어떤 순서로 보여 줄지 고릅니다. 두 머리글 사이의 선을 끌면 너비가 정해지고, 두 번
클릭하면 화면에 있는 글자에 필요한 만큼 열이 넓어집니다. 표마다 순서, 숨긴 열, 너비를 다음 실행까지
기억합니다.

`Ctrl+A`는 모든 행을 선택하고 `Ctrl+C`는 선택한 행을 복사합니다. 마우스 오른쪽 버튼 메뉴로는 클릭한 값
하나만 복사하거나, 위에 열 이름을 붙여 행을 복사할 수도 있습니다. 보이는 그대로, 곧 보이는 열이 그
순서대로 복사됩니다.

- **Control** - 모든 열화 설정이며 **접을 수 있는 섹션**으로 묶여 있습니다(접은 상태는 기억됩니다). 넓은
  창에서는 섹션이 (좁은 열 하나와 빈 오른쪽 절반 대신) **두 열로** 배치되므로 스크롤이 훨씬 줄어듭니다.
  탭 전체가 스크롤되며 **마우스 휠**로도 됩니다.
- **Statistics** - 하위 탭 세 개로 나뉘어 있어 작은 화면에서도 잘리는 것이 없습니다:
  - **Live** - 카운터(패킷, 손실, 손상, 끊김...)와 처리량 차트. 카운터 격자는 창 너비에 맞게 열 수를
    정합니다. "Export CSV" 버튼이 있습니다.
  - **Session** - 시드, 지속 시간, 사용한 데이터, 최고치, 그리고 "Mark bug", "Save repro report",
    "Copy CLI command" 버튼.
  - **Events** - 이벤트 로그(START/STOP/CHANGE/SCENARIO/BUG/RESET/PATH).
- **Connections** - 테스트 중인 시스템이 어떤 IP:포트와 통신하는지 보여 주는 화면입니다. 모든 열은 아래의
  [Connections 열](#connections-열)에 설명되어 있고, 각 열 머리글에도 툴팁이 있습니다. 포트가 아예
  없는 트래픽인 ping(ICMP)도 주소마다 한 행씩 나열되며 포트 칸은 비어 있습니다.
  - **"down"/"up"/"total"은 애플리케이션이 실제로 받은 양**이며, 세션 패널에서 "Downloaded (MB)"라고
    부르는 것과 같은 양입니다. **"down seen"/"up seen"은 도구가 캡처한 양**으로, 아무것도 열화하기
    전의 값입니다. 아무것도 설정하지 않으면 둘은 같습니다. 손실이나 속도 제한을 더하는 순간 둘이
    벌어지며, **둘 사이의 차이가 그 연결이 입은 피해**입니다. 전체 문장을 보려면 각 항목에 마우스를
    올리세요. (이렇게 나누기 전에는 쌍이 하나뿐이었고, 전달된 양을 뜻하는 제목 아래에 캡처한 바이트를
    담고 있었습니다. 그래서 어떤 행에는 5 MB를 받았다고 표시되는데 애플리케이션은 0.4 MB만 받은 경우가
    있었습니다.) 그 밖에 검색 상자(디바운스되어 있어 키를 칠 때마다 표를 다시 그리지 않습니다),
  클릭하면 정렬되는 머리글, **"Freeze"**(커서 아래에서 행이 달아나지 않게 합니다), **마우스 오른쪽 버튼
  메뉴**가 있습니다. 메뉴에는 복사, 클릭한 값에 대한 **"Show only"**와 **"Hide"**(그 값을 검색 상자에 대신
  써 줍니다), **"Target this process"**, **"Limit to this IP:port"**가 있고,
  클릭 한 번으로 필터 필드를 채워 줍니다. **"Reset this connection"**은 세션이 실행 중이든 아니든 그
  연결 하나를 즉시 끊습니다. 그 연결을 쓰던 프로그램은 오류를 받고, 상대편은 TCP 리셋을 받습니다. 세션
  중에는 그 리셋도 다른 패킷과 마찬가지로 열화를 거치므로, 손실이 심하면 도중에 버려질 수 있습니다.
  이 기능은 IPv4 위의 TCP에서만 동작하며(Windows에는 IPv6 연결을 리셋할 방법이 없습니다) 다른 행에서는
  항목이 회색으로 표시되고, 관리자 권한이 필요합니다.
  표는 **가상화**되어 있어 실제로 화면에 보이는 행만 그리므로, 400행이든 수십만 행이든 스크롤이
  즉각적입니다. 예전의 400행 고정 제한은 없어졌습니다. 몇 행을 보여 줄지는 **"Row limit"** 필드
  (*Tables* 섹션, 0 = 제한 없음, 기본값 50 000)로 정합니다.
- **Tools** - 테스트 전이나 도중에 생기는 궁금증을 풀어 주는 작은 도우미들이며, 하위 탭의 세 그룹으로
  나뉩니다: **Network**(Ping, NAT and STUN, Port scan), **This computer**(Sockets, TCP health,
  Port check, Adapters), **This program**(Filter tester, Diagnostics). 이 탭에서 네트워크로 무언가를
  보내는 것은 **Ping**, **NAT and STUN**, **Port scan**뿐입니다. Ping은 입력한 주소로 Ping부터
  Stop까지 에코 요청을 보내고, NAT and STUN은 Check를 누르면 입력한 두 서버에 몇 가지 요청을, 이
  네트워크 자신의 공인 주소로 작은 테스트 패킷을 보내며, Port scan은 입력한 주소에서 선택한 포트에
  Scan부터 끝 또는 Stop까지 연결합니다. 테스트해도 되는 컴퓨터만 스캔하세요. 현재 제공되는 것은
  다음과 같습니다:
  - **Sockets** - 이 컴퓨터의 모든 TCP와 UDP 소켓을 `netstat -ano`처럼 보여 주며, 세션이 필요
    없습니다. 무엇이 듣고 있는지, 무엇이 연결되어 있는지, 그 상태(LISTEN, ESTABLISHED,
    TIME_WAIT...)와 그것을 소유한 프로그램을 알 수 있습니다. 열화하기 전에 애플리케이션이 어떤 포트에서
    듣고 있는지, 또는 어떤 프로그램이 특정 포트를 잡고 있는지 확인할 때 쓰세요. 표는 탭을 열 때와
    **Refresh**를 누를 때 읽어 옵니다. 연결 표를 검색하는 것과 같은 방식으로 검색할 수 있고
    (`lport:8080`, `state:listen`, `proc:chrome`), 행을 마우스 오른쪽 버튼으로 눌러 그 프로그램을 대상으로
    지정하거나, 그대로 두거나, 원격 주소로 제한하거나 차단할 수 있습니다. 프로그램 이름은 관리자 권한
    없이도 표시됩니다.
  - **Port check** - 내 프로그램이 이 포트를 쓸 수 있을까요? 포트 하나, 목록 또는 범위를 Control
    페이지에서 포트를 입력하는 방식 그대로(`8080`, `80, 443`, `9000-9100`) 입력하고
    **Check**를 누르거나 Enter를 누르세요. **All ports**를 누르면 1부터 65535까지 모든 포트를
    검사하며, **Stop**으로 중간에 끝낼 수 있습니다. 각 포트를 체크한 프로토콜과 IP 버전(TCP와 UDP, IPv4와 IPv6)으로 검사하여 **Free**,
    **In use**(그 포트를 잡은 프로그램과 PID 포함), **Reserved by Windows** 중 하나로 표시합니다.
    마지막 것은 Windows가 따로 떼어 둔 범위로, 아무도 쓰지 않는 것 같은 포트에서 서버가 시작되지 않는
    흔한 이유입니다. 범위는 프로토콜별이므로 포트가 UDP에서는 비어 있어도 TCP에서는 아닐 수 있습니다.
    각 포트마다 도구는 이 컴퓨터 자신의 루프백 주소에서 시스템에 요청하고 포트를 곧바로 돌려줍니다.
    누가 포트를 잡고 있는지는 **Sockets**와 같은 표에서 가져옵니다. 행을 마우스 오른쪽 버튼으로 눌러 그
    포트를 잡은 프로그램을 대상으로 지정하거나 그대로 둘 수 있습니다.
  - **Adapters** - 이 컴퓨터의 모든 네트워크 어댑터와 테스트가 의존하는 설정으로, `ipconfig /all`이
    출력하는 종류의 정보입니다(Windows 전용). 인터넷 트래픽이 나가는 어댑터가 맨 위에 오고, 그다음에
    켜져 있는 어댑터들이 옵니다. 하나를 고르면 접두사가 붙은 주소, 게이트웨이, DNS 서버, DHCP, MAC
    주소, MTU, 링크 속도를 볼 수 있습니다. 다른 장치가 같은 주소를 쓰면 안내 문구로 경고합니다. 목록은
    탭을 열 때와 **Refresh**를 누를 때 읽어 옵니다. 게이트웨이나 DNS 서버를 마우스 오른쪽 버튼으로
    누르면 그 주소가 Control 페이지의 목적지 IP 필드에 들어갑니다(그곳의 포트는 그대로 유지됩니다). 첫
    행인 **Proxy**는 프로그램이 프록시를 거치는지 보여 줍니다. 이 계정의 설정(자동 검색, 설정 스크립트,
    프록시 서버, 프록시를 거치지 않는 대상), Windows 서비스가 쓰는 프록시(WinHTTP), 그리고
    `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `NO_PROXY` 변수입니다. 프록시를 쓰는 프로그램은 대상이
    아니라 프록시에 연결하므로, 프록시 서버를 마우스 오른쪽 버튼으로 눌러 열화를 그 주소로 제한하세요.
    이름으로 지정된 프록시는 조회하지 않으며, 주소에 들어 있는 비밀번호는 가려집니다. **"Copy
    report"**는 모든 어댑터와 프록시 설정을 영어로 복사합니다. 텍스트에는 이 컴퓨터의 주소와 MAC 주소가
    들어 있습니다.
  - **Filter tester** - Control 페이지의 필드(대상 프로세스, 목적지 IP 또는 포트, 차단할 IP 또는 포트)를
    고르고, 표현식과 값을 입력하면 둘이 일치하는지 바로 볼 수 있습니다. 표현식의 어느 부분이 그 값을
    선택했는지, 어느 `!` 부분이 제외했는지, 그리고 프로그램이 입력한 내용을 어떻게 해석하는지도
    보여 줍니다. 주소, 포트, PID가 아닌 값은 "일치하지 않음"이 아니라 그렇게 보고됩니다. **"Use in the
    Control field"**는 표현식을 그 필드에 넣으며, 이미 있던 내용은 대체됩니다. 입력한 내용은 언어를
    바꾸더라도 프로그램을 닫을 때까지 유지됩니다.
  - **Diagnostics** - 콘솔 없이 START가 동작하지 않는 이유를 알려 줍니다. `--doctor`와 같은 검사(관리자
    권한, WinDivert 드라이버, 임시 폴더에 남은 잔여물...)를 실행하고 각각을 OK, Warning, Problem으로
    표시합니다. **"Clean up the driver"**는 로드된 채 남은 WinDivert 드라이버를 언로드합니다(관리자
    전용이며 세션 중에는 절대 실행되지 않습니다). **"Copy environment report"**는 `--version` 줄과
    `--doctor` 출력을 복사하며, 버그 보고서에 바로 붙여 넣을 수 있습니다. 보고서에는 폴더 경로가
    들어가고, 경로에는 Windows 사용자 이름이 포함될 수 있습니다. **"Add network adapters"** 또는 **"Add
    proxy settings"**를 체크하면 어댑터나 프록시도 보고서에 넣습니다. 주소는 이 컴퓨터가 어떤 네트워크에
    있는지 알려 주므로 둘 다 체크하기 전에는 꺼져 있습니다.
- 맨 아래: **START/STOP**, **Apply changes**, **Load/Save file**, 그 아래에 로그가 있습니다. 이 막대는
  아래쪽 가장자리에 고정되어 있어 어떤 탭도 가리지 못합니다.

### 변경 사항이 적용되는 시점

**저절로 적용되는 것은 없습니다.** 프리셋, 프로필, LAN 모드, 불러온 설정 파일은 **양식만 채웁니다**.
실행 중인 세션에는 **"Apply changes"**를 통해서만 반영되며, 양식이 엔진이 실제로 하는 일과 다르면
이 버튼이 **강조 표시됩니다**. 제목 아래의 표시줄이 지금 무엇을 보고 있는지 알려 줍니다:

| 접두사 | 의미 |
|---|---|
| `Preview:` | 앱이 멈춰 있습니다. START 후에 일어날 일을 설명합니다. 오류가 있는 칸은 빼고, 막대가 그렇다고 알려 줍니다 |
| `Active:` | 지금 트래픽에 정확히 적용되고 있는 내용입니다 |
| `After "Apply changes":` | 세션 중에 양식을 바꿨습니다. 지금 돌아가는 것을 설명하는 "Active: ..." 뒤에, "Apply changes"를 누르면 돌아갈 것을 알려 줍니다 |

이 막대에는 세 줄까지 표시됩니다. 더 긴 텍스트는 "..."로 끝나고, 막대에 마우스를 올리면 전체가
보입니다.

세션이 실행되는 동안 **두 요소가 잠깁니다**(STOP을 누르면 풀립니다): **트래픽 필터**(START할 때만
적용됩니다)와 **언어 선택기**(언어를 바꾸면 UI 전체가 다시 구성됩니다). STOP 버튼은 빨간색이어서 START와
헷갈릴 수 없습니다.

다른 설정이 대신 차지한 필드는 **레이블과 함께 회색으로 표시되며**, 어떤 설정이 가져갔는지 알리는
문구가 붙습니다. Schedule을 설정하면 "Download"/"Upload"가 그렇게 되는데, 이때는 처리량이 스케줄 단계에서
나오기 때문입니다. 실제로 무엇이 적용되고 있는지 한눈에 알 수 있습니다.

### 키보드 단축키

| 단축키 | 동작 |
|---|---|
| `Ctrl+E` | START / STOP |
| `Ctrl+Enter` | Apply changes |
| `Ctrl+S` / `Ctrl+O` | 설정 파일 저장 / 불러오기 |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | 다음 / 이전 탭 |
| `Ctrl+,` | Settings 열기 |
| `Ctrl+T` | 세션 창 켜기 / 끄기 (세션이 실행되는 동안 표시됩니다) |
| `Ctrl+F` | 검색: Control에서는 필드 검색, Connections에서는 표 검색, Tools > Sockets에서는 소켓 검색 |
| `Up` / `Down`, `Page Up` / `Page Down`, `Home` / `End` | 표에서: 선택 항목을 이동합니다. `Shift`를 함께 누르면 범위를 선택하며, 한 화면을 넘길 수 있습니다. `Ctrl+C`는 선택한 행을 복사하고 `Shift+F10`은 마우스 오른쪽 버튼 메뉴를 엽니다 |
| `Enter` / `Tab` / `Escape` | 질문 또는 메시지 창에서: `Enter`는 강조된 버튼(창이 열릴 때의 기본 버튼)을 누르고, `Tab`은 다음 버튼으로 이동하며, `Escape`는 창을 닫습니다(묻는 창에서는 "No" 또는 "Cancel"로 답한 것이 됩니다) |

**바꾸기.** Settings > Keyboard shortcuts에서 상자를 클릭하고 키를 누르세요. `Backspace`는 단축키를 지웁니다. 로그 지우기에는 직접 지정하기 전까지 단축키가 없습니다. **게임이나 다른 프로그램에서:** Settings > Shortcuts from any program에서 다른 프로그램이 앞에 있어도 동작하는 단축키(START / STOP, 세션 창, 프로필 세 개)를 켤 수 있습니다. 각각 `Ctrl`, `Alt`, `Shift` 중 두 개를 씁니다(Windows에서는 `Alt+Shift+S`, Linux에서는 `Ctrl+Alt+S`로 시작 / 중지). Bean Network Tester가 실행되는 동안 각 조합은 다른 모든 프로그램에서 빼앗기므로, 직접 켜기 전까지는 꺼져 있습니다. Wayland를 쓰는 Linux에서는 데스크톱이 결정합니다. 켜면 추가를 위한 자체 창이 열릴 수 있고, 고른 것과 다른 조합이 할당될 수도 있습니다. Settings에는 할당된 조합이 표시됩니다. 데스크톱은 애플리케이션 메뉴에 있는 프로그램에만 할당하므로, 켜면 Bean Network Tester가 메뉴에도 추가되고, 끄면 메뉴에서 지울지 묻습니다. Ubuntu 24.04의 Wayland에서는 할당할 수 없습니다.

**설정 찾기.** Control 페이지 맨 위의 상자는 설정을 이름으로 검색합니다. 필드나 섹션 이름의 일부, 또는
`--loss` 같은 명령줄 플래그를 입력하세요. 일치하는 항목이 모두 강조 표시되고 현재 위치한 항목은 채워져
표시되므로, `1 / 4` 카운터는 항상 눈에 보이는 무언가를 가리킵니다. `Enter`는 다음 일치 항목으로,
`Shift+Enter`는 이전 항목으로 이동하고, `Escape`는 상자를 비웁니다. 접힌 섹션은 검색하는 동안 열렸다가
끝나면 다시 접힙니다. 악센트는 구분하지 않습니다. 찾는 것이 설정 창에 있는 설정이라면 검색이 그렇게
알려 줍니다.

### 필드 검증

숫자 필드는 **범위와 함께 실시간으로** 검사됩니다(예: 손실 0-100%, 지연 0-600000 ms). 잘못된 필드는
빨간색으로 바뀌고 섹션 아래에 이유가 표시됩니다. 필터 표현식에도 같은 방식이 적용됩니다. CLI에도 같은
범위가 적용됩니다. `--loss 250`은 이제 조용히 100%로 잘라내는 대신 오류가 됩니다.

## 모든 옵션 설명

**Traffic to modify** - 애초에 어떤 트래픽을 캡처할지 정합니다. 선택지는 양방향(TCP+UDP+ICMP), 송신만,
수신만, TCP만, UDP만, ICMP만(ping), 루프백만(127.0.0.1/::1 - 로컬 프로세스 사이의 통신을 테스트할 때)
입니다. 모든 필터는 **IPv4와 IPv6**를 모두 포함합니다. (ping이 "반응하지 않는다"면 거의 항상 선택한
필터에 ICMP가 포함되어 있지 않기 때문입니다.)

**루프백 트래픽은 업로드로 계산됩니다.** Windows는 이 컴퓨터의 두 프로그램 사이의 대화를, 어떤 필터를
골랐든 양방향 모두 송신으로 넘겨줍니다. 그런 트래픽에서는 **Download**, 스케줄의 다운로드 열,
**NAT timeout**이 아무 효과가 없고, 업로드에 별도의 값이 있을 때는 공통 값도 마찬가지입니다.
**Upload** 제한은 두 방향에 함께 적용되며, 대상 프로세스는 자신이 보내는 것에서만 영향을 받습니다.
루프백 필터를 쓸 때는 그런 설정을 적용하면 프로그램이 그렇다고 알려 줍니다.

> **참고:** 포트 프리셋("DNS/HTTP/HTTPS only")은 없습니다. 포트로 범위를 좁히려면 "Target destination"의
> **Port** 필드를 쓰세요. 이 필드는 목록, 범위, 제외(`80,443,8000-8100`, `!53`)를 이해합니다. 포트에 대해
> 서로 다른 의미로 결정하는 곳이 두 군데가 되면 혼란만 커집니다.

**Traffic filter**는 시작할 때 적용되므로 실행 중에는 **잠겨** 있습니다. 바꾸려면 멈추고(STOP) 다른 것을
고른 뒤 다시 시작하세요(START).

**LAN mode** - "LAN mode (local network only, no internet)" 체크박스입니다. 공용(인터넷) 주소로 오가는
트래픽을 거부하고 로컬 네트워크(10.0.0.0/8, 172.16-31.x, 192.168.x, 루프백, 링크 로컬, CGNAT)는
통과시킵니다. "LAN은 되고 인터넷은 끊긴" 상황을 시뮬레이션하며, 인터넷에 접근할 수 없을 때 앱이 어떻게
동작하는지 테스트합니다(예: 게이트웨이/WAN 없음, 캡티브 포털).

**Internet only** - 그 반대이며, 같은 섹션의 "Internet only (no local network)" 체크박스입니다. 같은 로컬
주소로 오가는 트래픽을 버리고 인터넷은 그대로 동작하게 하므로, WAN은 멀쩡한 상태에서 인트라넷 서버, NAS,
프린터와 통신하는 앱을 테스트할 수 있습니다. 하지 않는 일이 두 가지 있으며 둘 다 중요합니다:

- **루프백은 계속 동작합니다.** 127.x와 `::1`은 어느 쪽이든 통과하므로, 로컬 개발 서버, 내 컴퓨터의
  데이터베이스, 루프백으로 자기 자신과 통신하는 모든 것은 영향을 받지 않습니다. 의도된 동작입니다. 내
  컴퓨터가 자기 자신과 통신하는 것은 "로컬 네트워크"가 아니기 때문입니다.
- **라우터는 로컬 네트워크에 있습니다.** PC가 라우터에 DNS를 묻는다면 이름 조회도 함께 멈추고, 인터넷
  트래픽 자체는 통과시키고 있는데도 인터넷이 고장 난 것처럼 보입니다. 방해가 된다면 이 테스트를 하는
  동안 공용 리졸버를 쓰세요.

두 체크박스를 동시에 켤 수 있습니다. 허용되는 일이며 루프백을 제외한 모든 것을 차단합니다. 적용할 때
프로그램이 로그에 그렇게 알리고, 두 카운터는 각자 자기 몫을 보고합니다.

**Target process** - 선택한 앱으로 영향을 좁힙니다. 프로세스 이름(예: `chrome.exe`), PID, 쉼표로 구분한
목록, PID 범위, 와일드카드 또는 정규식을 쓸 수 있습니다. [필터 구문](#필터-구문-프로세스--ip--포트)을
참고하세요. 컴퓨터의 나머지 트래픽은 그대로 유지됩니다. 필드가 비어 있으면 모든 트래픽입니다.

**Speed limit** - 다운로드(수신)와 업로드(송신)의 최대 처리량을 따로 정하며 단위는 KB/s입니다. 0은 제한
없음입니다. ping은 작은 패킷이라 속도 제한이 거의 영향을 주지 못하므로, 제한을 테스트하려면 파일
다운로드를 쓰세요. 양수 값은 언제나 무언가를 제한합니다. 극단적으로 작은 제한(1 B/s 미만)은 1 B/s로
올려 잡으며, 조용히 "제한 없음"이 되지 않습니다.

**Speed unit (Settings window)** - Statistics 페이지, 차트, 그리고 이 두 필드 옆의 표시값에서 처리량을
`KB/s`, `Mbit/s`, `MB/s` 중 무엇으로 보여 줄지 정합니다. 바뀌는 것은 읽는 값이지 입력하는 값이 아닙니다.
제한 자체는 항상 KB/s로 유지됩니다. 저장된 설정 파일, 처리량 스케줄, 기본 제공 시나리오, `--down`/`--up`,
NDJSON 출력이 모두 그 숫자를 쓰기 때문입니다. 단위를 고르면 필드 옆에 회색 `(= 8.39 Mbit/s)`가 나타나므로,
도구가 원하는 숫자를 입력하면서 내 회선이 판매되는 단위의 숫자를 읽을 수 있습니다.

> **여기서 `K`는 1024이고 메가비트는 10진 백만입니다.** 두 관례는 서로 상쇄되지 않으므로 1024 KB/s는 8이
> 아니라 **8.39 Mbit/s**입니다. 반올림 오차가 아니라 정직한 환산입니다. 1바이트는 8비트이고
> `1024 x 1024 x 8 = 8 388 608` 비트/초이며, 메가비트는 회선이 판매되는 모든 곳에서 10^6 비트를
> 뜻합니다. 제한을 광고 속도에 맞추고 싶다면 8이 아니라 8.39로 나누세요.

**Buffer** - 속도 제한에 쓰이는 링크 버퍼의 용량이며 단위는 밀리초입니다(0 = 무제한 버퍼). 속도가 제한된
링크에서 초과분을 버리기 시작하기 전에 대기 지연이 얼마나 쌓일 수 있는지 정합니다(버퍼블로트). 이
버퍼가 없으면 토큰 버킷이 수십 초 앞의 미래로 "폭주"할 수 있었습니다. 패킷이 극단적인 지연을 겪었고,
세션 도중에 제한을 올려도(예: "링크 복구" 스케줄 단계) 쌓인 백로그가 더 빠른 단계를 모두 삼켜 버려서
효과가 없었습니다. `N` ms 버퍼가 있으면 지연은 ~`N` ms로 제한되고, 초과분은 "Rate-limit drop"(별도
카운터이며 "Loss"도 "Queue overflow"도 아닙니다)으로 처리되며, 제한을 올린 뒤에는 처리량이 ~`N` ms 안에
회복됩니다. 기본값은 1000 ms입니다. 다운로드/업로드 제한이나 스케줄이 설정되어 있을 때만 활성화됩니다.
버퍼에서 보낸 시간은 실제 링크에서처럼 *Latency*에 더해집니다. 지연이 200 ms이고 버퍼가 150 ms로 가득
차 있으면 패킷은 약 350 ms 뒤에 도착합니다.

**Delay (ping)** - *Latency*: 모든 패킷에 더할 ms입니다. *Jitter*: 지연의 무작위 변동(+/- ms)으로, ping이
튀고 패킷 순서가 뒤바뀝니다. 알아 둘 점이 세 가지 있습니다:

(0) **ping은 설정한 지연의 약 두 배만큼 올라갑니다.** 지연은 모든 패킷에 더해지고, 기본 양방향 트래픽
필터에서는 요청과 응답이 모두 해당하므로 `--latency 100`은 대략 +200 ms의 ping으로 나타납니다(측정:
`--latency 200`이 루프백 ping을 1 ms 미만에서 ~408 ms로 올렸습니다). 원하는 ping의 절반을 고르세요.
지터는 같은 방식으로 두 배가 되지 **않습니다**. 패킷마다 자기 값을 따로 뽑으므로 흔들림은 약 1.4배로
커지고, 2배에 이르는 것은 극단적인 경우뿐입니다. 기본 제공 프리셋은 이 방식으로 맞춰져 있습니다.
`Satellite (geostationary)`는 340 ms를 갖고 있으며, 실제 정지궤도 링크가 가지는 ~680 ms의 ping을
만들어 냅니다.

(1) 지터는 패킷마다 독립적인 무작위 지연을 더하므로 패킷이 큐에서 서로를 앞지를 수 있습니다. 지터는
본질적으로 **패킷 순서를 뒤바꿉니다**(실제 네트워크도 같습니다).
(2) 음수 방향의 흔들림은 0으로 잘리므로, 지터가 **지연보다 클** 때 평균적으로 더해지는 지연은 지연 값
자체보다 높아집니다(예: 지연 0, 지터 50 ms이면 패킷의 절반가량은 지연이 없고 평균은 0이 아니라 ~12 ms
입니다). 지연이 지터보다 크면 그 영향은 무시할 만합니다.

*Latency spike*는 같은 섹션에 있습니다. 스파이크도 지연이기 때문이며, 가끔 발생하는 큰 지연입니다. 정한
확률로 **패킷 하나**에 추가 지연(ms)을 덧붙이는데, 순간적인 "랙"이 실제로 도착하는 방식이 바로
그렇습니다. 확률은 패킷마다 적용되고 **각 방향에서** 적용되므로, 왕복에서는 숫자가 시사하는 것보다
약 두 배 자주 걸립니다.

**순서가 뒤바뀐 전달 테스트** - 스파이크 쌍이 있는 이유이며, 섹션 이름이 "Latency (ping) and packet
order"인 까닭이기도 합니다. 스파이크가 걸린 패킷은 그보다 나중에 보낸 패킷들보다 늦게 도착합니다. 그래서
*Spike chance*와 *Spike size*는 지터처럼 다른 모든 패킷의 지연을 흩뜨리지 **않고도** 트래픽의 순서를
뒤바꿉니다. 테스트 대상이 순서 뒤바뀜을 스스로 견뎌야 하는 UDP 프로토콜(게임, QUIC, 텔레메트리, 음성)일
때 중요합니다. 스파이크 크기는 패킷 사이의 간격보다 크게 잡으세요. 그렇지 않으면 아무것도 앞지르지
못합니다.

실제로 그런 일이 일어났는지는 설정했는지와는 별개의 문제이므로 도구가 그것을 셉니다. Statistics
페이지의 **Reordered**(그리고 통계 CSV의 `packets_reordered`)입니다. 스파이크를 설정했는데 0이면 설정이
무시된 것이 아니라 트래픽이 너무 드물어 어떤 패킷도 다른 패킷을 앞지르지 못했다는 뜻입니다. 집계는
방향별이므로, 바쁜 연결 두 개가 서로를 앞지르더라도 어느 쪽 끝에서도 순서가 어긋난 것을 보지 못할 수
있습니다.

**Impairments** - *Loss*: 흔적도 없이 사라지는 패킷의 비율입니다(5%만 되어도 분명히 고장 난
네트워크입니다). *Corruption*: 데이터 비트 하나가 뒤집힌 패킷의 비율이며 **페이로드가 있는 패킷에만**
영향을 줍니다. 데이터가 없는 패킷(예: 순수 ACK, SYN)은 뒤집을 것이 없으므로 그대로 통과하며 **손상으로
집계되지 않습니다**. *Duplication*: 두 번 전송되는 패킷의 비율입니다.

**Losses in a row (burst)** - 실제 링크는 패킷을 하나씩 잃는 일이 드뭅니다. 전자레인지, 엘리베이터,
송신기 사이의 전환은 연결을 잠깐 앗아가고, 그 순간에 보낸 모든 것이 사라집니다. 이 필드는 **평균적으로**
몇 개의 패킷이 연달아 손실되는지 정하며, 전체 손실량은 여전히 *Loss*가 정합니다. 보기보다 중요합니다.
분산된 5%는 대부분의 연결이 흡수하지만, 스무 개씩 연달아 발생하는 같은 5%는 전송을 멈추게 하고, 살아
있는 연결을 끊고, 애플리케이션을 재연결 경로로 보냅니다. 손실을 고르게 퍼뜨리려면 0으로 설정하세요.
이 설정이 생기기 전에 도구가 하던 방식입니다.

알아 둘 한계가 두 가지 있으며, 설정을 적용할 때 로그가 둘 다 알려 줍니다. 아주 높은 손실은 아주 짧은
연속으로 도착할 수 없습니다. 그렇게 짧은 연속은 사이에 둘 공간이 너무 적기 때문이며, 그래서 실행이
실제로 내놓을 값을 로그가 알려 줍니다. 그리고 긴 연속 길이는 연속 구간들을 멀리 떨어뜨리므로, 짧은
세션에서는 하나도 보지 못할 수 있습니다. 방향마다 자기 연속 구간이 있으므로, 스무 개의 연속은 그
방향에서 스무 개가 연달아라는 뜻이며, Asymmetry가 켜져 있으면 로그가 업로드에 대해서도 두 한계를
알려 줍니다. 손실이 100%이면 모든 패킷이 손실되므로 연속 길이는 아무것도 바꾸지 못합니다.

**Link flapping** - 주기적으로 트래픽이 완전히 사라집니다. 매 *Period*초마다 링크가 정해진 시간 비율만큼
죽어 있습니다. 깜박이는 연결을 시뮬레이션합니다. 이것은 연속 손실과 **다르며**, 플래핑은 예측할 수 있는
고정 주기이고, 위의 연속 손실은 그 밖에는 정상인 트래픽 한가운데에서 일어나는 무작위의 짧은 구간입니다.

**Advanced (NAT / connections):**
- *Target destination (IP/port)* - 선택한 서버로 오가는 트래픽만 열화합니다. 두 필드 모두 목록, 범위,
  CIDR, 와일드카드, 비교, 제외, 정규식을 받습니다. [필터 구문](#필터-구문-프로세스--ip--포트)을
  참고하세요. 예: IP `10.0.0.1-10.0.0.50,!10.0.0.7`, 포트 `80,443,8000-8100`. 비어 있으면 모두입니다.
- *TCP SYN drop (%)* - 버려지는 연결 개시 패킷의 비율입니다. 맺어지지 않는 연결을 시뮬레이션하며(재시도
  테스트), NAT 뒤에서 하는 테스트에 유용합니다.
- *Max size (MTU)* - N바이트보다 큰 패킷을 버립니다. 터널/VPN/NAT 뒤의 "MTU 블랙홀"(작은 패킷은
  통과하고 큰 패킷은 사라짐)을 재현합니다. 0 = 사용 안 함.
- *NAT timeout* - 연결이 N초보다 오래 조용하면 그다음에 들어오는 패킷을 버립니다(매핑이 "사라집니다").
  keep-alive 테스트입니다. 0 = 사용 안 함.
- *Let in only answers to what this computer sent (NAT filtering)* - 가정용 라우터처럼 청하지 않은
  채 들어오는 것을 버립니다. UDP는 이 컴퓨터가 같은 포트에서 먼저 보낸 주소와 포트에서 온 것만
  들어오고, TCP 연결은 이 컴퓨터가 직접 연결하려고 한 경우에만 들어옵니다. 응답과 이미 열린 연결은
  통과하고, 루프백과 DHCP도 통과합니다. 상대편이 대화를 시작할 수 없을 때 P2P 통화나 멀티플레이어
  게임이 여전히 연결되는지 시험하는 용도입니다. *Let in any port of an address this computer sent
  to*는 일부 라우터처럼 그 주소의 모든 포트가 응답하게 합니다. 테스트에 쓰는 컴퓨터를 겨냥하세요
  (*Target destination*). 대상이 없으면 이 컴퓨터에 먼저 연결하려는 다른 모든 컴퓨터도 막습니다.
  "NAT filtered"로 집계됩니다.
- *TCP tear-down (RST)* - RST 패킷으로 갑자기 끊어지는 연결의 비율입니다. 재연결을 강제합니다. **TCP
  전용**입니다(RST는 TCP의 개념이고 UDP는 "끊을" 수 없으므로 손실이나 링크 플래핑을 쓰세요).
  **Tear down TCP now** 버튼은 활성 TCP 연결을 모두 ~3초 동안 리셋합니다.
- *Schedule* - 시간에 따라 변하는 처리량이며, KB/s 단위의 `time:download:upload`를 쉼표로 구분합니다.
  예: `2:100:0, 2:500:0` = 100 KB/s로 2초, 이어서 500으로 2초를 반복합니다. 스케줄이 비어 있지 않으면
  고정 "Download/Upload" 필드를 **덮어쓰며**, GUI는 그 필드를 회색으로 표시하고 그렇다고 분명히
  알려 줍니다. 단계의 시간은 0보다 크고 86400초 이하여야 하며, 각 속도는 고정 필드와 마찬가지로 0(제한
  없음)부터 10000000 KB/s까지입니다. 이를 벗어난 단계는 거부되고 이름이 지목됩니다.

**Session:**
- *Duration (s)* - 이 초가 지나면 프로그램이 **스스로 멈춥니다**(STOP을 누른 것과 똑같이). 열화가
  사라지고 드라이버가 해제됩니다. `0` = STOP까지 계속 실행됩니다(이전 방식이자 기본 동작). CLI에서는
  `--duration`입니다. 트래픽 필터처럼 **START할 때만** 반영됩니다("Apply changes"는 건드리지 않습니다).
  값은 설정 파일과 재현 명령에 저장됩니다.

**Repeatability and scenario:**
- *Seed* - 아무 숫자나 지정하면 모든 실행이 같은 방식으로 무작위화됩니다(버그를 재현할 수 있게 됩니다).
  비어 있으면 매번 다릅니다. **START할 때만** 반영되므로 세션이 실행되는 동안 잠깁니다.
- *Scenario* - 설정을 실시간으로 바꾸는 JSON 파일입니다(예: 10초 뒤 ping 추가, 20초 뒤 연결 끊기).
  "Loop"는 끝없이 다시 재생합니다. 예시는 `scenarios/`에 있습니다(카페 와이파이, 모바일 LTE->3G, 혼잡한
  VPN, 실패하는 DNS, 과부하 게임 서버, 도중에 끊긴 업로드, 차단된 백엔드/API). "Load scenario...",
  "Clear", "Loop"는 START할 때 동작하므로 세션이 실행되는 동안 잠깁니다. 시나리오 도중의 "Apply
  changes"는 동작합니다. [시나리오 파일 형식](#시나리오-파일-형식)을 참고하세요.
- *Path ladder...* - 통화를 테스트하는 시나리오를 씁니다. 통화가 네트워크를 지나는 경로를 하나씩
  차단한 뒤 다시 엽니다. [통화를 위한 경로 사다리](#통화를-위한-경로-사다리)를 참고하세요.

**Profiles** - 준비된 프리셋을 **가장 좋은 것(위)부터 가장 나쁜 것(아래)까지 정렬**했습니다. Perfect
network, Good Wi-Fi, 5G network, Home DSL (VDSL), LTE/4G, Satellite (low orbit), Distant server (another
continent), Weak Wi-Fi, Cafe (crowded Wi-Fi), Congested home link (bufferbloat), Train/metro (tunnels),
3G network, Foreign roaming, Satellite (geostationary), In-flight Wi-Fi, 56k modem, Terrible network이며,
여기에 사용자가 직접 저장한(이름을 붙인) 프로필이 더해집니다. 프로그램은 **항상 "Perfect network"로
시작합니다**(무언가를 설정하기 전까지는 아무것도 열화되지 않습니다). 기본 제공 프리셋은 삭제할 수
없으며, 해당 항목에서는 "Delete" 버튼이 비활성화됩니다.

무선 프리셋은 패킷을 하나씩이 아니라 **연속으로** 잃기도 합니다. 무선 링크가 실제로 그렇기 때문입니다.
페이딩, 간섭, 핸드오버가 한동안 채널을 앗아갑니다. 유선 프리셋(DSL, 56k 모뎀)은 손실을 고르게
유지하는데, 그쪽의 손실은 무선이 사라지는 것이 아니라 가득 찬 큐이기 때문입니다.

프리셋의 수치는 측정값이 있는 곳에서는 공개된 측정에서 가져왔습니다(위성과 모바일은 Ookla®
Speedtest®의 중앙값을 썼고, Starlink의 15초 재구성, 기내 와이파이, Wi-Fi 패킷의 연속 손실 개수는
동료 심사를 거친 연구를 썼습니다). 모든 수치는 `beantester/presets.py` 맨 위의 주석 블록에 저자, 게재
학술지나 학회, DOI와 함께 출처가 밝혀져 있으므로 믿기보다 직접 확인할 수 있습니다. 그런 수치가 없는
곳("약한 Wi-Fi"는 측정할 수 있는 양이 아닙니다)에서는, 값 옆의 주석이 출처를 지어내는 대신 그렇다고
적어 둡니다. 몇 가지는 한 문장씩 설명할 만합니다:

- **Satellite (low orbit)** - Starlink를 본떴습니다. 안정 상태는 좋습니다(ping 약 40 ms, 100 Mbit/s).
  이 프리셋을 특징짓는 것은 15초마다 일어나는 재구성으로, 전송이 잠깐 멈추며 손실이 아니라 가끔 나타나는
  지연 스파이크로 보입니다.
- **Distant server (another continent)** - 고장 난 곳 없이 빠르지만 그저 멀리 있는 링크입니다(ping
  ~120 ms). 말 많은 프로토콜과 서버가 바로 옆에 있다고 가정하는 코드를 드러내는 프리셋입니다.
- **Congested home link (bufferbloat)** - 한가할 때는 괜찮아 보입니다(ping 20 ms). 열화는 큐에 있습니다.
  ⚠️ **애플리케이션이 실제로 링크를 포화시킬 때에만 영향이 나타납니다.** 버퍼가 속도 제한기의 일부이기
  때문에, 테스트 트래픽을 조금씩만 보내면 다운 8 Mbit/s, 업 1 Mbit/s의 평범한 링크만 보일 뿐 다른
  것은 보이지 않습니다. 1 Mbit/s 업로드를 포화시키고 ping이 2초를 향해 올라가는 것을 지켜보세요.
  "누군가 백업을 시작하자 화상 통화가 죽는" 경우입니다.
- **Train/metro (tunnels)** - 링크를 몇 초씩 완전히 끊는 유일한 프리셋입니다(30초마다 3초). 그래서
  애플리케이션은 단지 느려지는 것이 아니라 **재연결**해야 합니다.
- **In-flight Wi-Fi** - 고전적인 위성 방식입니다. ping ~750 ms에 손실 7%이며, 이는 최악의 경우가 아니라
  측정된 중앙값입니다. 더 새로운 저궤도 장비를 갖춘 항공기는 대신 "Satellite (low orbit)"처럼
  동작합니다.

프로필은 **링크가 어떤 상태인지**를 저장합니다. 손실, 그것이 얼마나 연달아 도착하는지, 손상, 중복, 지연,
지터, 지연 스파이크, 링크 장애(플래핑), 속도 제한, 버퍼입니다. 그 밖의 모든 것, 즉 대상, 목적지, 차단,
RST, MTU, NAT 만료, 스케줄, 시드는 포함되지 않습니다. 프로필을 저장할 때는 현재 켜 둔 항목에 대해
경고해 줍니다. 전체 설정을 저장하려면 **"Save file..."**을 쓰세요. 프로필이나 프리셋을 고르면 그
필드들이 **모두** 한꺼번에 설정되며, 특정 프리셋이 언급하지 않는 필드도 기본값으로 돌아갑니다. 그래서
"Perfect network"는 정말로 완벽합니다. 이전 버전에서 저장한 프로필은 그대로 불러옵니다.

CLI(`--preset`)에서는 프리셋을 **정식 id** 또는 **어느 UI 언어의 이름**으로든 지정할 수 있습니다(대소문자와
폴란드어 발음 부호를 구분하지 않습니다. `"Perfect network"`도 동작합니다). id는 다음과 같습니다:
`presets.perfect`, `presets.good_wifi`, `presets.5g`, `presets.dsl`, `presets.lte`, `presets.leo`,
`presets.distant`, `presets.weak_wifi`, `presets.cafe`, `presets.bufferbloat`, `presets.metro`,
`presets.3g`, `presets.roaming`, `presets.satellite`, `presets.inflight`, `presets.modem56k`,
`presets.terrible`.

## 필터 구문 (프로세스 / IP / 포트)

세 필드 - **Target process**, **IP**, **port**("Target destination" 안)는 같은 미니 언어를 씁니다.
도구에 앞으로 추가될 모든 필터링 필드에도 같은 구문이 쓰입니다. GUI와 CLI(`--target`, `--dst-ip`,
`--dst-port`)에서 똑같이 동작합니다.

### 기본 구성 요소

| 표기 | 의미 | 예시 |
|---|---|---|
| `a,b,c` | **목록** - 값 중 하나라도 일치하면 됩니다 | `80,443` |
| `a-b` | **범위**, 양쪽 끝을 **포함**합니다 | `8000-8100`, `10.0.0.1-10.0.0.50` |
| `>` `<` `>=` `<=` | **비교** (숫자 기준이며, IP는 주소 값 기준) | `>1024`, `<=80`, `>10.0.0.5` |
| `!` | **제외** - "다르다" | `!53` |
| `*` `?` | **와일드카드** (`*` = 임의의 연속, `?` = 문자 하나) | `chrome*`, `192.168.1.*` |
| `re:` | **정규식** (Python `re`, 대소문자 구분 안 함) | `re:^chrome\.exe$` |
| `x.x.x.x/n` | **CIDR** (IP 필드 전용) | `192.168.1.0/24`, `2001:db8::/32` |

필드가 비어 있으면 **모든 것**입니다(필터링 없음). 쉼표와 항 주위의 공백은 무시됩니다.

### 항을 결합하는 방법

```
matches = (no positive terms OR any positive term matches) AND no "!" term matches
```

다시 말해 **긍정 항은 더해지고(OR), 제외는 빼집니다(AND NOT)**. 항의 순서는 중요하지 않습니다. `80,!53`은
`!53,80`과 정확히 같은 뜻입니다.

| 입력 | 의미 |
|---|---|
| *(비어 있음)* | 모든 것 |
| `443` | 포트 443만 |
| `80,443` | 80 **또는** 443만 |
| `!53` | 53**을 제외한 모든 것** (긍정 항이 없습니다) |
| `!53,!443` | 53과 443을 제외한 모든 것 |
| `1000-2000,!1500` | 1500을 뺀 1000-2000 |
| `>1024,!3389` | 1024보다 큰 모든 것 중 3389는 제외 |
| `80,443,8000-8100,>9000,!8080` | 80, 443, 8000-8100, 그리고 9000보다 큰 모든 것 - 단 8080은 제외 |

### "Target process" 필드

항은 **이름**이나 **PID**일 수 있으며, 한 필드에 섞어 쓸 수 있습니다.

* **이름**(`*`와 `re:`가 없는 것)은 **대소문자를 구분하지 않는 부분 문자열**로 동작합니다. `chrome`은
  `chrome.exe`**와** `chromedriver.exe`를 잡습니다. (예전부터 이렇게 동작했으며, 오래된 설정과 프로필이
  계속 동작하도록 일부러 유지했습니다.)
* **PID**는 숫자 그대로(`12345`), 범위(`1000-2000`) 또는 비교(`>1000`)입니다.
* **와일드카드**와 **`re:`**는 프로세스 **이름**에 일치시킵니다.
* 비교 `>` `<` `>=` `<=`는 **PID**(숫자)에서만 의미가 있습니다. `>chrome`은 **오류**입니다. 도구는 조용히
  아무것도 일치시키지 않는 대신 그렇다고 분명하게 알려 줍니다.

```
chrome.exe                     all processes with "chrome.exe" in the name
chrome, !chromedriver          chrome but NOT chromedriver
chrome.exe, firefox.exe        two apps at once
12345                          a specific PID
12345, 6789                    two PIDs
1000-2000                      all processes with a PID in that range
>1000                          all processes with a PID > 1000
firefox*                       a name starting with "firefox"
re:^(chrome|firefox)\.exe$      exactly chrome.exe or firefox.exe
firefox, 12345                 a name and a PID in one field
```

일치하는 모든 프로세스가 자신의 로컬 포트를 제공하며, 대상 지정은 그 포트들의 **합집합**을 다룹니다.
포트 집합은 세션 동안 시스템의 소켓 이벤트로 최신 상태가 유지되므로, 프로세스의 새 연결은 열리는 즉시
잡힙니다(Linux와 시뮬레이션에서는 대신 소켓 표를 초당 몇 번 다시 검사합니다).

**"자신의 로컬 포트"가 실제로 의미하는 것.** 패킷에는 주소와 포트가 들어 있을 뿐 프로그램 이름은 없으므로,
도구는 "Chrome"으로 직접 일치시킬 수 없습니다. 프로세스가 소유한 **로컬** 포트를 찾아서, 그 로컬 포트의
모든 패킷을 일치시킵니다.

그래서 `443`은 여기에 나타나지 않습니다. Chrome이 페이지를 불러올 때 `443`은 **서버**의 포트이며,
그 연결에서 Chrome 쪽 끝은 `15597` 같은 임시 포트입니다. 그 번호는 한 번에 하나의 프로세스에만
속하므로, 그 프로세스의 트래픽이 정확히 잡힙니다.

몇몇 포트는 다르게 동작합니다. mDNS(5353), SSDP(1900), DHCP(67/68)는 여러 프로그램이 동시에 잡고
있습니다. 프로그램이 네트워크의 장치를 찾는 방식이 그렇기 때문입니다. 그곳에서는 포트 번호가 더 이상
누구의 트래픽인지 알려 주지 못하므로 전부 아니면 전무입니다. 그 포트의 모든 것이 열화되거나 아무것도
열화되지 않습니다. 그런 일이 생기면 로그가 알려 주고, 둘 중 어느 쪽이 적용되는지 밝힙니다. 일반
트래픽은 영향을 받지 않습니다.

### "IP" 필드

**IPv4와 IPv6**를 모두 지원합니다. 규칙은 다른 주소 체계의 주소와 절대 일치하지 않습니다. IPv4 규칙은
IPv6 주소를 잡지 않으며 그 반대도 마찬가지입니다(한 필드에 안전하게 섞어 쓸 수 있습니다).

```
1.2.3.4                        one address
1.2.3.4, 8.8.8.8               two addresses
10.0.0.1-10.0.0.50             a range (both ends inclusive)
10.0.0.1-10.0.0.50, !10.0.0.7  a range with a hole
192.168.1.0/24                 a whole subnet (CIDR)
192.168.1.*                    the same via wildcard
!8.8.8.8                       everything except 8.8.8.8
>10.0.0.5                      addresses "greater" than 10.0.0.5
2001:db8::/32                  an IPv6 subnet
2001:db8::1-2001:db8::ff       an IPv6 range
10.0.0.0/8, 2001:db8::/32      IPv4 and IPv6 in one field
re:^10\.                        anything starting with 10.
```

주소 표기법은 중요하지 않습니다. `2001:0db8:0000:0000:0000:0000:0000:0001`과 `2001:db8::1`은 도구에게
같은 주소입니다.

### "port" 필드

```
443                            one port
80,443                         a list
8000-8100                      a range (both ends inclusive)
>1024                          high ports
<=1024                         privileged ports
!53                            everything except DNS
80,443,8000-8100,!8080         a mix
```

허용되는 범위는 **0-65535**입니다. `99999`는 조용히 건너뛰지 않고 오류가 됩니다.

### 정규식 (`re:`)

`re:` 접두사는 **필수**입니다. 없으면 항은 일반 값입니다. 그래서 `chrome.exe`는 정규식 패턴이 아니라
파일 이름입니다(점은 점입니다).

| 패턴 | 잡는 대상 |
|---|---|
| `re:^chrome` | `chrome`으로 시작하는 이름 |
| `re:^chrome\.exe$` | `chrome.exe`**만 정확히** (`chromedriver.exe`는 아님) |
| `re:^(chrome\|firefox)\.exe$` | 정확히 `chrome.exe` 또는 `firefox.exe` |
| `re:(node\|python)` | `node` 또는 `python`을 포함하는 이름 |
| `re:^\d+$` | (포트/PID 필드에서) 숫자만으로 된 값 |
| `re:^10\.` | (IP 필드에서) `10.`으로 시작하는 주소 |
| `!re:^chrome` | `chrome`으로 시작하는 이름**을 제외한 모든 것** |

패턴은 **대소문자를 구분하지 않으며** 어디서든 일치를 찾습니다(`re.search`). 처음부터 끝까지 일치시키려면
`^`와 `$`를 쓰세요.

**정규식 안의 쉼표는 백슬래시로 이스케이프해야 합니다**(`\,`). 쉼표가 항을 구분하기 때문입니다:

```
re:^ch.{1\,8}e\.exe$          correct - {1,8} with a backslash before the comma
re:^ch.{1,8}e\.exe$           WRONG - it is split into "re:^ch.{1" and "8}e\.exe$"
```

두 조각 모두 올바른 패턴이라 아무 경고도 나오지 않고, 필드는 조용히 다른 것과 일치합니다.

### 헷갈리기 쉬운 경우

* **`chrome`은 `chromedriver`도 잡지만 `chrome.exe`는 그렇지 않습니다.** 이름만 쓰면 *부분 문자열*입니다.
  "chrome"이라는 텍스트는 `chromedriver.exe`에 나타나지만 "chrome.exe"라는 텍스트는 나타나지 않습니다
  (거기에는 `chrome` + `driver.exe`가 있습니다). 그래서 `chrome.exe` -> `chrome.exe`만입니다. `chrome` ->
  `chrome.exe` **그리고** `chromedriver.exe`입니다.
* **`chrome*`은 보기보다 넓습니다.** 별표는 "임의의 연속"이므로 `chrome*`은 `chrome`과 똑같이
  `chromedriver.exe`를 잡습니다. 앱 하나만 원하나요? `re:^chrome\.exe$`를 쓰거나 제외를 추가하세요:
  `chrome, !chromedriver`.
* **포트 필드의 `8*`은 숫자의 텍스트에 대한 와일드카드**이므로 `8`, `80`, `8080`, `8443`을 잡지만
  `443`은 **잡지 않습니다**. 거의 항상 범위를 뜻했을 것입니다: `8000-8999`. 포트 와일드카드는 의도해서
  쓰세요.
* **`80,443,!8080`은 그냥 `80,443`입니다.** 아무것도 잘라내지 못하는 제외는 오류가 아니라 단지 쓸모가
  없을 뿐입니다.
* **`!53`은 포트가 없는 트래픽(예: ICMP/ping)도 포함합니다.** "53을 제외한 모든 것"은 문자 그대로
  "포트 53이 아닌 모든 것"이며, ICMP 패킷은 포트 53이 아닙니다. TCP/UDP만 원한다면 **Traffic filter**로
  범위를 좁히세요.
* **`80,!`는 오류입니다.** `!` 뒤에는 무언가가 있어야 합니다. 두 쉼표 사이의 빈자리는 건너뛰므로
  `80,,443`은 `80,443`으로 읽힙니다. **필드 전체**가 비어 있는 것은 "모든 것"을 뜻합니다.
* **IP와 포트는 AND로 결합됩니다.** `IP=10.0.0.0/8` + `port=443`은 "10.x 네트워크로 가는 트래픽 **이면서
  동시에** 포트 443"을 뜻합니다. "둘 중 하나"를 원하나요? 다른 필드를 비워 두고 두 번 실행하세요.
* **`>chrome`은 오류입니다.** 비교는 이름이 아니라 숫자(PID)에 대해 동작합니다.
* **`2000-1000`은 오류입니다**(뒤집힌 범위). 빈 집합이 아닙니다.
* **와일드카드는 정규식이 아닙니다.** `chrome*`에서 별표는 "임의의 연속"을 뜻합니다. `re:chrome*`에서는
  "글자 `e`가 0번 이상 반복"을 뜻합니다. `re:`를 쓰면 정규식을 쓰는 것입니다.
* **반복 안의 반복은 너무 느리다며 거부됩니다.** 예를 들어 `re:^(\w+)+$`나 `re:^([0-9:]+)+$`입니다.
  이런 패턴은 거의 일치하는 이름이나 주소 하나에서 몇 초가 걸릴 수 있고, 주소는 모든 패킷마다
  검사됩니다. 반복은 한 번만 쓰세요: `re:^\w+$`.

모든 구문 오류는 **즉시** 보고됩니다. GUI에서는 필드가 빨간색으로 바뀌고 그 아래에 이유가 (UI 언어로)
표시되며, CLI는 읽을 수 있는 `error: ...`로 끝납니다. 조용히 "아무것도 안 된다"가 되는 일은 없습니다.

## 통계 (카운터의 의미)

처리량 차트에는 값이 표시된 Y축, 격자, "보기 좋게" 반올림된 눈금, 모서리의 현재 다운/업 표시값이 있습니다.
Download/Upload(실시간 KB/s), Packets(통과한 수), Queued(대기 중 - 지연/제한이 있으면 늘어납니다), Lost,
Loss runs(그 손실이 몇 번의 연속으로 도착했는지 - "Losses in a row" 참고), Corrupted, Duplicated,
Queue overflow(도구가 과부하일 때 버려짐), Dropped at stop(STOP을 눌렀을 때 아직 큐에 있었음), Send failed
(도구가 캡처했지만 다시 회선에 내보내지 못함 - 연결이 끊겼거나 드라이버가 거부함), Rate-limit drop(가득 찬
속도 제한 버퍼가 버림 - 손실과 "Queue overflow"와 따로 집계됨), SYN dropped, MTU dropped, NAT expired, NAT filtered,
RST torn, LAN: internet cut off, Local network cut, RST sent가 있습니다.

**수치 복사하기.** "Live"나 "Session"의 값을 마우스 오른쪽 버튼으로 누르면 그 값이나 탭 전체를 복사할 수
있습니다. 각 패널에는 버튼도 있습니다. 격자 아래의 "Copy counters"와 재현 버튼 옆의 "Copy session
details"는 화면에 보이는 그대로 모든 행을 복사하며, 캡션과 단위도 포함합니다. 버그 보고서에 편리합니다.
세션 패널에는 컴퓨터 이름, 주소, 시드, 캡처가 다룬 범위가 들어 있습니다.

그중 마지막 세 가지, "Queue overflow", "Dropped at stop", "Send failed"는 시뮬레이션하라고 요청한 링크가
아니라 도구가 패킷을 잃은 것입니다. 이들은 집계되며, 본 것/전달된 것/버려진 것의 산술을 정직하게
유지해 주고, 의도적으로 "Effective loss"에 **포함되지 않습니다**. 이 중 하나라도 0이 아니라면 측정 중인
손실의 일부는 이 도구의 탓입니다.

### 버그 재현하기 ("Session and reproduction" 패널)

버그가 생긴 뒤에 정확히 같은 조건을 다시 만들 수 있도록 설계되었습니다:

- **Seed (effective)** - Seed 필드를 비워 두더라도 프로그램이 구체적인 시드를 뽑아 기억합니다. 나중에
  그것을 Seed 필드에 입력하고 다시 실행하면 같은 추첨을 얻습니다.
- **반복 가능한 플래핑** - 링크 장애 패턴은 세션 시작 시점부터 측정하므로, 같은 설정이면 실행 사이에
  똑같이 반복됩니다(시스템 시계에 의존하지 않습니다).
- **시드가 재현하는 것** - 시드는 엔진의 **결정**(어떤 패킷을 버리고, 손상시키고, 복제하고, 얼마나
  지연시킬지)을 재현하며 **패킷 수**를 재현하는 것은 아닙니다. 링크를 지나는 트래픽은 그 순간 앱과
  시스템이 하는 일에 달려 있으므로, 같은 시드로 두 번 실행하면 같은 *비율*(예: 둘 다 손실 15.8%)이
  나오지만 패킷 단위까지 같은 카운터가 나오지는 않습니다. CI 비교에는 원시 패킷 수가 아니라 비율(%)을
  쓰세요.
- **Start / Duration / Effective loss / Queue peak / Down-up peak** - 실행의 개요를 보여 줍니다.
- **"Effective loss"가 세는 것** - 겨냥한 트래픽 중 **이 도구**가 망가뜨린 몫이며, **모든** 열화를
  합칩니다. 설정한 Loss에 속도 제한 버림, 차단, LAN 차단, 로컬 네트워크 차단, 링크 장애, 연결 리셋, SYN
  버림, MTU 버림, NAT 만료, NAT 필터링을 더한 것입니다. 대상을 설정하면 대상의 트래픽만 세므로 다른 애플리케이션이
  비율을 희석할 수 없습니다. **도구**가 버린 패킷은 의도적으로 제외됩니다. "Queue overflow",
  "Dropped at stop", "Send failed"는 링크가 아니라 도구 자신의 실패이며, 자체 카운터가 있습니다.
  보고서의 `effective_loss_pct`는 같은 숫자이고 `packets_in_scope` 옆에 있습니다.
- **Driver queue wait (peak)** - 이 도구가 패킷을 받았을 때 그 패킷이 WinDivert 안에서 **이미** 기다린
  가장 긴 시간입니다. 추정이 아니라 측정값입니다. 드라이버가 모든 패킷에 캡처 시각을 찍어 두고, 도구가
  초당 20번 그것을 샘플링합니다. 한가한 컴퓨터에서는 1 ms의 몇 분의 일입니다(여기서 측정한 값:
  0.05-0.16 ms). 이 값이 커지면 도구가 다른 어떤 카운터에도 나타나지 않는 지연을 더하고 있는 것입니다.
  도구 자신의 큐보다 앞선 드라이버의 큐에서 일어나는 일이기 때문입니다. 50 ms에 이르면 로그와 이벤트
  목록이 그렇게 알려 줍니다. 드라이버가 없는 `--simulate`에서는 비어 있습니다.
- **이것은 이 컴퓨터를 측정하는 것이며 인터넷을 측정하는 것이 아닙니다.** 도구는 이 컴퓨터의 네트워크
  스택을 지나는 패킷을 봅니다. 그래서 네트워크 어딘가에서 사라진 패킷, 즉 끝내 돌아오지 않은 응답은
  여기에 도착하지 않으며 여기서는 그것을 셀 수 없습니다. 응답 하나를 잃은 깨끗한 30패킷 ping은 연결
  행에 **59**개의 패킷과 **0**개의 버림을 보여 주며, 두 숫자 모두 옳습니다. 요청 30개가 나갔고 응답 29개가
  돌아왔으며, 도구는 그중 어느 것도 망가뜨리지 않았습니다. 종단 간 손실은 애플리케이션 자체의 수치(또는
  `ping`의 "Lost")가 알려 주는 것입니다.
- **Data used** - Downloaded / Uploaded / Total (MB)의 시작부터 누적한 값과 세션의 평균 처리량입니다. 앱이
  데이터를 얼마나 썼는지 바로 알 수 있습니다. (보고서에는 "attempted MB"도 있습니다. 손실/제한을 빼기
  전에 앱이 얼마나 보내려고 했는지입니다.)
- 타임스탬프가 붙은 **이벤트 로그**: 시작, 설정 변경, 시나리오 단계, 연결 끊기, 그리고 직접 남긴 버그
  표시가 들어 있으며, 열 머리글을 클릭하면 **정렬**됩니다.
- **버그가 생긴 순간 표시하기** - 버그가 보이는 바로 그 순간에 클릭하세요. 로그에 타임스탬프가 붙은
  표시가 삽입됩니다.
- **Save reproduction report** - 시드, 모든 설정, 카운터, 지표, 이벤트 로그, 연결, 그리고 조건을 다시
  만들어 주는 **바로 쓸 수 있는 CLI 명령**을 모두 담은 JSON 파일 하나입니다. 세션이 **어떤 WinDivert 큐
  뒤에서 실행되었는지**(`session.driver_queue`: 길이, 시간, 크기)도 기록합니다. 그것은 이 도구의 버퍼보다
  앞에 있는 드라이버 자체의 버퍼이며, 세 값은 고정된 지연이 아니라 상한입니다. 도구가 따라가고 있는 동안
  패킷은 그곳에서 거의 기다리지 않습니다(위의 **Driver queue wait (peak)** 참고). 도구가 뒤처질 때만
  차오릅니다. 그러면 패킷이 더 오래 기다리고, 가득 차면 드라이버가 이 도구가 보기 전에 패킷을 버립니다.
  더 작은 큐는 그 대기를 없애지 못하고 어떤 카운터도 보여 줄 수 없는 패킷 손실로 바꿀 뿐이므로, 도구는
  드라이버 자체의 설정을 건드리지 않습니다. 눈앞에 없는 컴퓨터에서 가져온 보고서는 어떤 큐가 그 수치를
  만들었는지 알려 줍니다. 같은 세 값이 START할 때 로그에도 기록됩니다.
- **Copy CLI command** - 클립보드로 바로 복사됩니다: `BeanNetworkTester.exe --seed ... --loss ...
  --duration ...` (명령은 빌드에 맞춰 달라집니다. 저장소에서는 `python bean_network_tester.py ...`가
  나옵니다).
- **보고서와 명령이 설명하는 것** - 양식이 아니라 마지막 세션입니다. START가 준 설정에 모든 "Apply
  changes"로 갱신된 내용을 더한 것, 시드, 시나리오(`--scenario`, 그리고 반복했다면 `--loop`)입니다.
  입력했지만 적용하지 않은 변경은 빠지며, STOP 뒤에 불러온 프로필도 빠집니다. 시나리오 도중에는 "Apply
  changes"가 이후 단계가 쌓이는 기준이 되므로, 명령에도 그 설정이 포함됩니다. 프로그램과 함께 제공되는
  시나리오는 프로그램 폴더를 기준으로 이름이 붙으며(소스에서는 `scenarios\...`, `.exe` 옆에서는
  `_internal\scenarios\...`), 명령은 어느 폴더에서 실행하든 그것을 찾아냅니다. 다른 파일은 선택한 경로로
  지정됩니다.
  첫 세션 전에는 **Copy CLI command**가 양식에 있는 설정을 복사합니다.

## 설정 파일

"Save/Load file" 버튼은 모든 설정을 JSON으로 씁니다. 같은 파일을 CLI에서 `--config`로 쓸 수 있습니다.
우선순위 순서: 기본값 < 파일 < 프리셋 < 플래그.

파일을 읽을 때 모든 값의 종류를 검사하며, 시나리오 단계도 같은 방식으로 검사합니다. 스위치(`lan_mode`,
`internet_only`, `narrow_filter`...)는 `true` 또는 `false`, 또는 `1` 또는 `0`입니다. 텍스트 `"false"`는
"켜짐"으로 읽히지 않고 거부됩니다. `filter`는 `--filter`의 선택지 중 하나이고, `seed`는 정수입니다(무작위는
`-1`). 종류가 잘못된 값은 CLI를 코드 `3`으로 멈추게 하고 설정 이름을 알려 줍니다. 창에서도 같은
메시지를 보여 주며 양식은 그대로 둡니다.

## 명령줄 모드 (CLI)

CLI는 GUI와 **같은 `BeanNetworkTester.exe`에서** 실행됩니다. 인수를 하나라도 주고 실행하면 텍스트
모드(창 없음, tkinter 없음)가 시작되고, 인수 없이 실행하면 GUI가 시작됩니다. 메시지와 `--help`는 항상
영어입니다.

```bat
:: GUI
BeanNetworkTester.exe

:: CLI (from the same exe)
BeanNetworkTester.exe --loss 5 --latency 100 --down 1024 --target chrome.exe
BeanNetworkTester.exe --preset "3G network" --duration 60
```

> 저장소에서 작업 중인가요(빌드 없음)? 모든 곳에서 `BeanNetworkTester.exe`를
> `python bean_network_tester.py`로 바꾸세요. 모든 플래그와 종료 코드는 동일합니다.

### 종료 코드 (CI/CD 규약)

종료되는 방식마다 자기 코드가 있으므로 파이프라인이 텍스트를 해석할 필요가 없습니다:

| 코드 | 이름 | 시점 |
|---|---|---|
| `0` | ok | 세션이 실행되었고 모든 검사를 통과했습니다 |
| `1` | runtime | 시작하지 못했습니다(`pydivert` 없음, 드라이버, 엔진 실패) |
| `2` | usage | 명령줄이 잘못되었습니다(알 수 없는 플래그, 잘못된 타입). argparse의 코드입니다 |
| `3` | config | 설정이 올바르지 않습니다: 표현식, 스케줄, 범위, 프리셋, 설정 파일 |
| `4` | scenario | 시나리오 파일이 없거나 형식이 잘못되었습니다 |
| `5` | io | 산출물을 쓸 수 없었습니다(재현 보고서, 저장한 설정) |
| `6` | assertion | 실행은 성공했지만 `--min-packets` / `--fail-on-no-traffic`을 통과하지 못했습니다 |
| `7` | permission | 관리자 권한(Windows), 또는 root나 CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN, CAP_NET_RAW(Linux)가 필요한데 없습니다 |
| `130` | interrupted | Ctrl+C (SIGINT) |
| `143` | terminated | SIGTERM(작업 취소, `docker stop`), Ctrl+Break 또는 콘솔 창 닫기 |

`BeanNetworkTester.exe --help`도 같은 코드를 출력합니다.

### 출력: 로그는 stderr, 데이터는 stdout

- **stderr** - 사람이 읽는 로그이며 `[bean]` 접두사가 붙습니다(시작, 시드, 오류, 중지 이유).
- **stdout** - 데이터입니다. 보고 줄, 그리고 `--format json`에서는 **NDJSON**(한 줄에 JSON 객체 하나)이
  나옵니다. 캡처가 시작되면 나오는 `start` 객체, 연속된 `sample` 객체들, 그리고 종료 코드, 시드,
  재현 명령이 담긴 마지막 `summary`입니다. 이 프로그램을 실행하는 프로그램은 느리게 만들 트래픽을
  보내기 전에 `start`를 기다릴 수 있습니다.

```bat
BeanNetworkTester.exe --simulate --duration 30 --format json > run.ndjson
```

### 모든 CLI 매개변수

**링크 열화**

| 플래그 | 단위 | 설명 |
|---|---|---|
| `--loss` | % | 버려지는 패킷의 비율 |
| `--loss-burst` | packets | 연달아 손실되는 패킷 수의 평균(0 = 손실을 고르게 분산). `--loss`의 형태를 정할 뿐이며 더해지지 않습니다 |
| `--corrupt` | % | 비트 하나가 뒤집힌 패킷의 비율 |
| `--dup` | % | 두 번 전송되는 패킷의 비율 |
| `--latency` | ms | 모든 패킷에 더하는 고정 지연 |
| `--jitter` | ms | 지연의 무작위 변동(+/-) |
| `--down` `--up` | KB/s | 처리량 제한(0 = 제한 없음) |
| `--buffer` | ms | 속도 제한용 링크 버퍼(0 = 제한 없음). 큐 지연의 상한을 정하며, 초과분은 "Rate-limit drop"으로 처리됩니다 |
| `--spike-prob` `--spike-ms` | % / ms | 정한 확률로 추가 지연을 덧붙입니다 |
| `--syn-drop` | % | 버려지는 TCP SYN 패킷의 비율 |
| `--max-size` | B | "MTU 블랙홀" - N바이트보다 큰 패킷을 버립니다(0 = 끔) |
| `--nat-timeout` | s | N초 동안 조용하면 NAT 매핑이 "사라집니다"(0 = 끔) |
| `--nat-filter` `--nat-filter-any-port` | - | 가정용 라우터처럼 응답만 들여보냅니다. 이 컴퓨터가 먼저 보내지 않은 곳에서 온 UDP와 이 컴퓨터가 열지 않은 TCP 연결은 버려집니다("NAT filtered"로 집계). `--nat-filter-any-port`를 함께 쓰면(단독으로는 아무것도 바뀌지 않습니다) 이 컴퓨터가 보낸 주소의 모든 포트가 응답할 수 있습니다. `--dst-ip`로 겨냥하세요 |
| `--rst-prob` `--rst-cooldown` | % / s | RST로 끊어지는 연결의 비율, 그리고 끊은 상태를 유지하는 시간 |
| `--flap-period` `--flap-down` | s / % | 주기적인 링크 장애: 얼마나 자주, 그리고 주기의 얼마만큼 동안 |
| `--rate-schedule` | - | 변하는 처리량: KB/s 단위의 `"time:download:upload,..."`이며 반복됩니다. 시간은 0보다 크고 86400 s 이하, 속도는 0(제한 없음)에서 10000000 |
| `--asym` | - | 업로드에 별도의 값을 줍니다. 이것이 없으면 한 벌의 숫자가 양방향에 적용되며, 이것이 기본입니다 |
| `--loss-up` `--corrupt-up` `--dup-up` | % | 같은 세 가지 열화이며, 이 컴퓨터가 보내는 패킷에 적용됩니다. `--asym`과 함께일 때만 사용됩니다 |
| `--latency-up` `--jitter-up` | ms | 지연과 그 변동이며, 이 컴퓨터가 보내는 패킷에 적용됩니다. `--asym`과 함께일 때만 사용됩니다 |
| `--spike-prob-up` `--spike-ms-up` | % / ms | 가끔 발생하는 더 긴 지연이며, 이 컴퓨터가 보내는 패킷에 적용됩니다. `--asym`과 함께일 때만 사용됩니다 |
| `--ipv4-only` `--ipv6-only` | - | 한 주소 체계만 열화합니다. 다른 쪽은 손대지 않고 계속 흐릅니다. 도구의 대상을 정하는 것이지 프로토콜을 차단하는 것이 아닙니다. `--dst-ip`가 비어 있어도 동작하며, 이는 모든 주소를 뜻합니다. 두 플래그를 함께 주면 서로를 배제하여 아무것도 열화되지 않으며, 로그가 그렇다고 알려 줍니다 |
| `--lan-mode` | - | LAN 모드: 인터넷(공용 주소)을 끊고 로컬 네트워크는 유지합니다 |
| `--internet-only` | - | 그 반대: 로컬 네트워크(10.x, 172.16-31.x, 192.168.x, 링크 로컬, CGNAT)를 끊고 인터넷은 유지합니다. 루프백은 계속 동작합니다. 주의: 라우터에 묻는 DNS는 로컬 트래픽이므로 인터넷이 함께 멈출 수 있습니다 |
| `--narrow-filter` | - | `--dst-ip`/`--dst-port`를 WinDivert 필터에 밀어 넣어, 열화할 수 없는 트래픽을 드라이버가 아예 넘겨주지 않게 합니다(패킷 속도가 높을 때 훨씬 빠릅니다). START할 때만 적용됩니다. 켜져 있는 동안 통계와 연결은 좁혀진 트래픽만 다룹니다. `--nat-filter-any-port`와 함께 쓰면 포트가 아니라 주소로만 좁힙니다 |

**대상 지정** (세 가지 모두 전체 [필터 구문](#필터-구문-프로세스--ip--포트)을 받습니다: 목록,
범위, `!`, `>`, `<`, `>=`, `<=`, 와일드카드, `re:`, 그리고 `--dst-ip`는 추가로 CIDR)

| 플래그 | 설명 | 예시 |
|---|---|---|
| `--target` | 프로세스: 이름, PID, PID 범위, 와일드카드, 정규식 | `--target chrome.exe`<br>`--target "chrome,!chromedriver"`<br>`--target ">1000"` |
| `--dst-ip` | 원격 IP 주소(IPv4와 IPv6) | `--dst-ip 1.2.3.4`<br>`--dst-ip "10.0.0.1-10.0.0.50,!10.0.0.7"`<br>`--dst-ip "192.168.1.0/24"`<br>`--dst-ip "2001:db8::/32"` |
| `--dst-port` | 원격 포트(0-65535) | `--dst-port 443`<br>`--dst-port "80,443,8000-8100"`<br>`--dst-port "!53"`<br>`--dst-port ">1024"` |
| `--filter` | 애초에 어떤 트래픽을 캡처할지(IPv4 + IPv6): `both,no-loopback,out,in,tcp,udp,ping,loopback` | `--filter tcp` |

**차단 (방화벽)** - 선택한 목적지로 가는 모든 트래픽을 버립니다. 차단은 **IP 또는 포트** 중 하나에 해당하면 동작합니다(비어 있는 필드는 무시되므로 `--block-port 443`만 주면 모든 주소로 가는 443이 차단됩니다). 위와 같은 [필터 구문](#필터-구문-프로세스--ip--포트)을 씁니다. 프로세스 대상 지정을 따릅니다(대상의 트래픽만 차단합니다).

| 플래그 | 설명 | 예시 |
|---|---|---|
| `--block-ip` | 원격 IP 주소 차단(IPv4와 IPv6) | `--block-ip 1.2.3.4`<br>`--block-ip "10.0.0.0/8,!10.0.0.1"` |
| `--block-port` | 원격 포트 차단(0-65535) | `--block-port 443`<br>`--block-port "80,443,8000-8100"` |
| `--block-reject` | 차단된 TCP 연결을 조용히 버리는 대신 거부합니다 | `--block-port 443 --block-reject` |

**거부와 무시** - 기본적으로 차단된 연결은 아무 응답도 받지 못하며, 테스트 중인 프로그램은 스스로
포기할 때까지 기다립니다. `--block-reject`를 쓰면 대신 거부되므로, 프로그램은 실제로 닫힌 포트에서와
똑같이 약 2초 뒤에 "connection refused"를 보고합니다. 대부분의 애플리케이션에서 이 둘은 서로 다른 코드
경로이며, 둘 중 하나만 본 테스트 스위트는 하나만 테스트한 것입니다. 거부는 **이 컴퓨터가 시작하는 TCP
연결**에 적용됩니다. UDP 트래픽과 바깥에서 들어오는 연결은 여전히 조용히 차단됩니다.

> `cmd.exe`/PowerShell에서는 표현식에 쉼표, `!`, `>`, `<`, `*`, `^`가 들어 있으면 **표현식을 따옴표로
> 감싸세요**. 그렇지 않으면 셸이 자기 방식대로 해석합니다(`cmd.exe`는 단독 `^`를 버리므로 `re:^edge`는
> `re:edge`로 전달됩니다). 세션을 다시 만드는 명령(`Copy CLI command`와 `Reproduce:` 줄)은 이것들을
> 알아서 따옴표로 감싸 줍니다.

**실행과 보고**

| 플래그 | 설명 |
|---|---|
| `--preset NAME` | 정식 id 또는 어느 UI 언어의 이름으로 지정하는 프리셋 |
| `--config FILE` / `--save-config FILE` | 설정을 불러오기 / 저장(JSON, GUI와 공유) |
| `--scenario FILE` `--loop` | 타임라인 시나리오(JSON)와 그것을 반복 실행 |
| `--seed N` | 무작위 시드 - 같은 실행을 반복할 수 있습니다 |
| `--duration N` | **초 단위 실행 시간**(0 = Ctrl+C까지, 또는 `--scenario` 타임라인이 끝날 때까지). GUI에도 같은 필드가 있습니다("Session") |
| `--row-limit N` | **GUI 전용** 설정: 표의 최대 행 수(0 = 제한 없음, 기본값 50 000). 창이 없는 헤드리스 CLI에서는 아무 일도 하지 않으며, 설정 파일에 저장만 되고 그 설정을 GUI에서 열 때 효과가 나타납니다. "Row limit" 필드에 해당합니다 |
| `--interval N` | 보고 간격(초)(0보다 크고 86 400 이하 - `--duration`과 같은 상한이므로, 절대 발생할 수 없는 간격은 받아들이지 않고 거부합니다) |
| `--log-conns` | 끝에서 관찰된 연결을 출력합니다 |
| `--repro-out FILE` | 재현 보고서(JSON)를 저장합니다 |
| `--simulate` | 실제 캡처 대신 합성 트래픽 사용(캡처 드라이버도, 관리자 권한이나 root 권한도 필요 없음) |
| `--gui` | GUI를 엽니다. **단독으로만** 유효합니다. GUI에는 자체 컨트롤이 있으므로, 설정 플래그와 함께 쓰면 조용히 헤드리스로 실행하는 대신 사용법 오류(종료 코드 2)가 됩니다 |
| `--mcp` | AI 어시스턴트 앱(Claude Desktop, Claude Code, VS Code 등)이 프로그램을 시작하고 표준 입출력으로 대화할 수 있게 합니다. **단독으로만** 유효합니다. 앱은 이렇게 프로그램을 시작하므로, 다른 옵션과 함께 쓰면 사용법 오류(종료 코드 2)가 됩니다. **Settings > AI assistants**의 스위치를 켜기 전까지는 모든 요청이 거부됩니다 |
| `--version` | 버전을 출력하고 종료합니다 |

**출력과 진단**

| 플래그 | 설명 |
|---|---|
| `-v`, `--verbose` | 프로그램이 하는 일을 로그로 남깁니다: 유효 설정, 컴파일된 필터, 확인된 프로세스 포트, 시나리오 단계, 드라이버 열기/닫기 |
| `-q`, `--quiet` | 오류만: 로그도 주기적인 보고도 없습니다 |
| `--log-level {error,warn,info,debug}` | 명시적인 로그 수준(`-v`/`-q`보다 우선합니다) |
| `--log-file FILE` | 로그(와 보고)를 파일에도 덧붙입니다 - 바로 쓸 수 있는 CI 산출물입니다 |
| `--format {text,json}` | stdout 형식: 사람이 읽는 텍스트 또는 파이프라인용 NDJSON |

**CI/CD용**

| 플래그 | 설명 |
|---|---|
| `--dry-run` | 설정을 검사하고 종료합니다(드라이버를 건드리지 않고 트래픽도 통과시키지 않습니다). 파이프라인에서 설정 파일을 검증하는 데 이상적입니다. `--scenario`도 읽고 검증하므로 드라이 런과 실제 실행의 결과가 일치합니다 |
| `--print-config` | 유효 설정(`defaults < file < preset < flags` 적용 후)을 JSON으로 출력하고 종료합니다 |
| `--min-packets N` | N개보다 적은 패킷이 잡히면 코드 `6`으로 종료합니다 |
| `--fail-on-no-traffic` | `--min-packets 1`의 줄임 표현 - **아무것도 잡지 못한 필터를 잡아냅니다** |
| `--stop-on-stdin-close` | 표준 입력이 닫히면 정상 종료로 세션을 끝냅니다. 요약이 기록되고 그 `stop_reason`은 `stdin`입니다. 이 프로그램을 실행한 프로그램은 파이프를 닫아 멈출 수 있고, 그 프로그램이 죽으면 `--duration`까지 기다리지 않고 세션이 바로 끝납니다 |
| `--doctor` | 환경(관리자 권한, `pydivert`, WinDivert 드라이버 상태, `%TEMP%`에 남은 잔여물, 관리자 권한 없이 프로그램 폴더에 쓸 수 있는지, 시계가 시간을 얼마나 세밀하게 측정하는지)을 검사하고 종료합니다 |
| `--cleanup-driver` | 걸려 있는 WinDivert 드라이버를 언로드하고(잠긴 `.sys` 파일을 **시스템 재시작 없이** 풀어 줍니다) 종료합니다. 각 줄은 서비스 하나에 어떤 일이 있었는지 알려 줍니다. 서비스를 멈추지 못한 경우에도 종료 코드는 `0`입니다 |

우선순위 순서: **defaults < `--config` < `--preset` < 플래그**. 전체 목록은
`BeanNetworkTester.exe --help`에서 볼 수 있습니다.

### 대상 지정 예시

```bat
:: only the browser, but not its test driver
BeanNetworkTester.exe --loss 10 --target "chrome,!chromedriver"

:: only HTTPS traffic to a test server and its backup address
BeanNetworkTester.exe --latency 300 --dst-ip "10.0.0.5,10.0.0.9" --dst-port 443

:: the whole test subnet except one host, on application ports
BeanNetworkTester.exe --down 128 --dst-ip "10.0.0.0/24,!10.0.0.1" --dst-port "8000-8100"

:: everything EXCEPT DNS (so name resolution works while the rest breaks)
BeanNetworkTester.exe --loss 20 --dst-port "!53"

:: high-PID processes, traffic to IPv6
BeanNetworkTester.exe --jitter 80 --target ">1000" --dst-ip "2001:db8::/32"
```

### 차단 예시 (방화벽)

```bat
:: cut the app off from an external API (the server is "down")
BeanNetworkTester.exe --block-ip 203.0.113.10

:: block all HTTPS - see how the app copes with no connection
BeanNetworkTester.exe --block-port 443

:: block several ports OR the whole backend subnet (blocking is IP OR port)
BeanNetworkTester.exe --block-port "8080,9090" --block-ip 203.0.113.0/24

:: impair only your app's traffic, and cut its link to the payment server entirely
BeanNetworkTester.exe --latency 200 --target myapp.exe --block-ip 198.51.100.7
```

### `--simulate` 모드 (Windows와 관리자 권한 없이 테스트)

합성 트래픽으로 미리 보는 기능이며 WinDivert도 권한도 필요 없습니다:

```bat
BeanNetworkTester.exe --simulate --down 500 --loss 10 --duration 4 --interval 1
```

### 재현성과 CLI에서의 시나리오

```bat
BeanNetworkTester.exe --simulate --seed 42 --loss 20 --duration 10
BeanNetworkTester.exe --simulate --scenario scenarios/cafe-wifi.json
```

`scenarios/<name>.json`(또는 `_internal\scenarios\<name>.json`)은 프로그램과 함께 제공되는 시나리오를
어느 폴더에서든 엽니다. 현재 폴더에 그 경로의 파일이 있으면 그 파일이 사용됩니다.

시드는 같은 패킷 순서에 대해 동일한 **패킷별 결정**을 보장합니다. 시나리오 단계는 누적되며(각 단계가
상태를 수정합니다), `action: reset_tcp`는 그 순간에 TCP 연결을 끊습니다. 시나리오 파일은 **열 때
검증됩니다**. 아무 JSON이나 열면 "단계가 0개인 시나리오"가 아니라 읽을 수 있는 오류로 끝나며, 단계의
설정은 양식이 쓰는 것과 같은 규칙으로 검사되므로 프로그램이 쓸 수 없는 값은 실행 도중에 멈추는 대신
단계 번호와 함께 지목됩니다.

모든 CLI 실행은 끝에서 **유효 시드**와 그것을 재현하는 명령을 출력합니다. `--scenario` 파일은 입력한
그대로이고, 실행에 있었다면 `--loop`와 `--simulate`도 포함됩니다. `--repro-out file.json`은 같은
명령이 들어 있는 전체 재현 보고서를 저장합니다.

## AI 어시스턴트 (MCP)

이 컴퓨터의 AI 어시스턴트 앱은 사용자와 함께 테스트를 계획하고, 어떤 프로그램이 네트워크를 쓰는지
확인하고, 프로그램 하나에 테스트를 실행하고, 그 테스트로 무엇이 바뀌었는지 읽을 수 있습니다. Claude
Desktop, Claude Code, Codex와 ChatGPT 데스크톱 앱, VS Code의 Copilot, Gemini CLI, Grok Build, Kimi
Code, Qwen Code 그리고 MCP를 지원하는 다른 앱에서 됩니다. **직접 켜기 전까지는 꺼져 있고**, 네트워크에서
기다리는 것은 아무것도 없습니다. 어시스턴트 앱이 직접 프로그램을 시작하고(`--mcp`) 표준 입출력으로
대화합니다.

**설정 방법.** **Settings > AI assistants**를 열고 **AI assistant app**에서 쓰는 앱을 고른 다음, 그
아래의 설정 텍스트를 복사합니다. 텍스트에 붙여 넣을 곳이 적혀 있습니다. Claude Code라면 터미널에서
실행할 명령 하나이고, 대부분의 다른 앱이라면 설정 파일에 추가할 몇 줄입니다. 그런 다음 스위치를 켭니다.

- **Allow AI assistants to read and plan** - 어시스턴트가 이 프로그램의 상태와 설정, 네트워크를 쓰는
  프로그램과 그 주소와 포트, 그 연결 상태, 네트워크 어댑터와 프록시 설정(비밀번호 제외), 포트가 비어
  있는지를 볼 수 있습니다. 사용자와 함께 테스트를 계획할 수는 있지만 시작할 수는 없습니다.
- **Also allow them to run tests and network checks** - 어시스턴트가 지정한 프로그램, 주소, 포트의
  트래픽을 느리게 하거나 막는 테스트를 시작하고 멈출 수 있고, Tools 탭의 Ping, Port scan, NAT and STUN도
  실행할 수 있습니다. 테스트에는 항상 대상이 필요합니다. 어시스턴트 앱 자신도 느리게 만들 테스트는
  사용자가 어시스턴트에게 허락하지 않으면 시작되지 않습니다. 이 스위치는 첫 번째 스위치가 켜져 있는
  동안에만 작동합니다.

**테스트가 실행되는 곳.** 창이 열려 있는 동안 어시스턴트의 테스트는 그 창 안에서 실행됩니다. 모든 테스트가 화면에
보이고, STOP으로 끝납니다. 그런 테스트를 바꾸고 Apply changes를 누르면 사용자의 테스트가 되고,
어시스턴트는 더 이상 그 테스트를 바꾸거나 멈출 수 없습니다. 시뮬레이션 테스트와, 어시스턴트가 백그라운드에서 실행하도록
요청한 테스트는 대신 별도의 프로그램으로 실행됩니다. 창에는 보이지 않고, 창의 STOP으로도 끝나지 않습니다. 창이
닫혀 있으면 Windows에서 실제 테스트를 하려면 어시스턴트 앱을 관리자로 실행해야 하고, Linux에서는 테스트마다
시스템이 비밀번호를 물을 수 있습니다. 시뮬레이션 테스트에는 둘 다 필요 없습니다.

**관리자 권한(Linux에서는 root)이 없으면** 일부 검사가 덜 봅니다. 다른 계정의 프로그램은 이름 없이
표시됩니다. Windows에서는 Port scan이 닫힌 UDP 포트를 응답 없음으로 표시하고, TCP health가 작동하지
않습니다. 일부 Linux 시스템은 일반 사용자가 ping을 보내지 못하게 합니다. 이 중 무엇이 사용자의 컴퓨터에
해당하는지 어시스턴트에게 알려 주므로, 어시스턴트는 그에 맞춰 계획하거나 무엇을 바꿔야 하는지 알려 줄 수
있습니다.

**멈추기.** 스위치를 끄거나 어시스턴트 앱을 종료하면, 그 앱이 시작한 테스트가 1초 안에 멈춥니다. 그
앱이 시작한 검사도 더 이상 아무것도 보내지 않지만, 이미 보낸 요청은 응답을 기다립니다. 많은 포트 스캔 같은
긴 검사는 처음 20초가 지나면 백그라운드에서 계속되고, 어시스턴트가 나중에 결과를 묻거나 멈춥니다.

**컴퓨터 밖으로 나가는 것.** 프로그램이 어시스턴트에게 알려 주는 내용(테스트 결과, 프로그램 이름, 주소)은
어시스턴트 앱이 쓰는 AI 서비스로 갑니다. NAT and STUN은 이 네트워크의 공인 주소를 어시스턴트에게 넘기지
않습니다. 두 스위치가 모두 켜져 있는 동안에는 사용자 계정으로 실행되는 어떤 프로그램이든 같은 방식으로
열린 창에 테스트를 요청할 수 있으니, 어시스턴트를 쓰지 않을 때는 꺼 두세요.

## Connections 열

열이 스물세 개이며, 모두 머리글을 클릭해 정렬할 수 있고, 각 머리글에는 같은 설명이 툴팁으로
붙어 있습니다. 그중 `network`, `avg speed`, `first packet`, `last packet` 네 열은 표의 오른쪽 위 모서리에
있는 버튼으로 켜기 전에는 숨겨져 있습니다.

| 열 | 내용 |
|---|---|
| `process` | 로컬 포트를 소유한 프로세스. `?`는 이름을 확인하지 못했다는 뜻이며, 관리자 권한으로 실행하세요. |
| `PID` | 로컬 포트를 소유한 프로세스 id이며, 패킷이 캡처된 시점에 확인됩니다. |
| `proto` | 전송 프로토콜: TCP / UDP / ICMP / IP. |
| `ICE` | 통화나 다른 ICE 연결(WebRTC 등)에서 이 연결이 어떤 경로인지를 그 STUN 메시지에서 읽은 것입니다. `LAN` - 이 네트워크 안의 주소로 보내는 확인. `NAT` - 이 네트워크 자신의 공인 주소로 보내는 확인이며, 라우터가 안으로 되돌려 보냅니다. `WAN` - 다른 사람의 공인 주소로 보내는 확인. `TURN` - TURN 릴레이로 가는 연결. `STUN` - 이 네트워크의 공인 주소를 STUN 서버에 묻는 것. 연결이 STUN을 나르지 않았으면 비어 있습니다. TCP나 TLS 위의 TURN 릴레이는 인식하지 못합니다. |
| `remote IP` | 이 컴퓨터가 통신하는 상대 주소. 행을 마우스 오른쪽 버튼으로 누르면 열화를 그 주소로 제한할 수 있습니다. |
| `network` | 상대 주소가 어디에 있는지. `LAN` - 사설 주소, 곧 이 네트워크나 VPN. `multicast` - 이 네트워크의 기기 그룹으로, 프린터나 TV 등이 서로를 찾을 때 씁니다. `this PC` - 이 컴퓨터의 프로그램끼리 하는 통신. `internet` - 나머지 전부이며, 주소만 보기 때문에 공인 IPv6 주소로 연결되는 집 안의 기기도 여기에 들어갑니다. `net:lan`(또는 `net:internet` 등)으로 검색하면 한 종류만 볼 수 있습니다. 처음에는 숨겨져 있습니다. |
| `r.port` | 원격 쪽 포트(443 = HTTPS, 53 = DNS, 80 = HTTP). ping처럼 포트가 없는 트래픽은 비어 있습니다. |
| `l.port` | 이 컴퓨터 쪽 포트 - 연결을 프로세스와 이어 주는 값입니다. ping/ICMP는 비어 있으며, 그런 행에 보통 프로세스 이름이 없는 이유이기도 합니다. |
| `packets` | 이 연결이 나타난 뒤 본 패킷 수. |
| `impaired?` | 이 세션에서 연결이 **열화 범위에 있었는지** 여부 - 지켜본 것이 아니라 열화된 것입니다. 기록으로서 연결이 닫힌 뒤에도 `yes`로 남습니다. 대상을 지정하지 않으면 모든 것이 범위에 있습니다. |
| `dropped` | 활성 열화(손실, 링크 장애, LAN 모드, "Internet only", 리셋 등)로 이 연결에서 버려진 패킷 수. |
| `loss[%]` | 이 연결의 패킷 가운데 버려진 비율. 0.1퍼센트보다 작으면 `<0.1`로 표시되므로, `0`은 언제나 아무것도 버려지지 않았다는 뜻입니다. |
| `down` | 애플리케이션에 실제로 **도달한** 데이터 - 애플리케이션이 다운로드한 양. 세션 패널에서 "Downloaded (MB)"라고 부르는 것과 같은 양입니다. |
| `up` | 이 컴퓨터를 실제로 **떠난** 데이터 - 애플리케이션이 업로드한 양. |
| `total` | 전달된 다운로드 + 전달된 업로드. |
| `down seen` | 어떤 열화가 적용되기 전에 도구가 **캡처한** 들어오는 데이터 - 연결이 제공한 양. |
| `up seen` | 도구가 **캡처한** 나가는 데이터 - 애플리케이션이 보내려고 시도한 양. |
| `avg[B]` | 이 연결의 평균 패킷 크기(총 바이트 / 패킷 수). |
| `avg speed` | 이 연결의 첫 패킷부터 마지막 패킷까지 초당 평균으로 통과한 데이터이며, 지금 이 순간의 속도가 아닙니다. 0.5초보다 짧은 연결에서는 비어 있습니다. 단위는 설정에서 고른 것입니다. 처음에는 숨겨져 있습니다. |
| `time[s]` | 이 세션에서 이 연결의 첫 패킷과 마지막 패킷 사이의 초. |
| `idle[s]` | 마지막 패킷 이후의 초. 세션이 멈추면 세기를 멈춥니다. |
| `first packet` | 이 세션이 연결의 첫 패킷을 본 시각이며, 이 컴퓨터의 시계 기준입니다. 서버 로그와 비교할 때 씁니다. 세션을 시작하기 전에 열려 있던 연결은 이보다 오래되었습니다. 다른 날이면 날짜도 표시됩니다. 처음에는 숨겨져 있습니다. |
| `last packet` | 지금까지 연결의 마지막 패킷이 온 시각이며, 이 컴퓨터의 시계 기준입니다. 다른 날이면 날짜도 표시됩니다. 처음에는 숨겨져 있습니다. |

**다섯 개의 트래픽 열은 각자 단위를 가집니다.** 각 셀은 B, KB, MB, GB 중 알맞은 단위로 표시되므로, 5 GB
흐름은 `5242880.0`이 아니라 `5.00 GB`로, 90바이트짜리 DNS 응답은 `0.0`이 아니라 `90 B`로 읽힙니다.
표 아래의 합계 줄도 같은 방식으로 표시합니다. `avg`는 패킷 크기이므로 바이트 단위로 유지됩니다. 정렬과
CSV 내보내기는 영향을 받지 않으며, 둘 다 셀의 텍스트가 아니라 원시 바이트 수로 동작합니다.

**전달된 양과 본 양의 쌍이 이 표의 핵심입니다.** 아무것도 열화하지 않으면 둘은 같습니다. 손실이나 속도
제한을 더하면 둘이 벌어지고, **둘 사이의 차이가 그 연결이 입은 피해**입니다. (나누기 전에는 쌍이 하나뿐이었고,
전달된 양을 뜻하는 제목 아래에 캡처한 바이트를 담고 있었습니다. 그래서 어떤 행에는 5 MB를 받았다고
표시되는데 애플리케이션은 0.4 MB만 받은 경우가 있었습니다.)

**통화가 어떤 경로를 탔는지.** ICE 에이전트는 상대에게 가는 여러 경로를 한꺼번에 시도하고 하나를
남기므로, 통화 하나에 `ICE` 레이블이 붙은 행이 네다섯 개 보일 수 있습니다. 세션이 시작될 때 이미
진행 중이던 통화는 몇 초 뒤, 연결을 유지하려고 보내는 다음 확인 때 레이블을 받으며, 그 릴레이도
마찬가지입니다. 프로그램은 1초에 한 번, 미디어를 나른 레이블 붙은 연결과 각 연결이 최근 3초 동안
전달한 양을 봅니다(1500바이트 이상을 데이터로 치며, 통화를 유지하는 확인은 그보다 훨씬 적습니다).
연결은 2초 연속으로 앞서면 이름이 붙고, 이름이 붙은 연결은 데이터를 계속 나르는 동안, 다른 연결이
그 두 배를 넘게 나르지 않는 한 자리를 지킵니다. 바뀔 때마다 이벤트 로그와 재현 보고서에 `PATH`
항목이 들어갑니다. 예: `ICE path: LAN 192.168.0.20:50000 -> TURN 203.0.113.10:3478`. 어떤 경로도
5초 동안 데이터를 나르지 않으면 항목은 `ICE path: no data (was ...)`가 됩니다. 이 세션이 차단하는
경로는 아무것도 전달하지 않으므로 이름이 붙지 않습니다. 한 종류의 경로만 보려면 `ice:turn`(또는
`ice:lan`, `ice:nat`...)으로 검색하세요.

## CSV 내보내기

버튼 두 개가 파일 두 개를 쓰며, 둘은 **일부러 다르게 동작합니다**. Statistics의 "Export CSV"는 프로필, 창
상태와 함께 사용자 자신의 폴더인 `%LOCALAPPDATA%\BeanNetworkTester`에 있는 파일 하나에 행을
추가합니다(소스에서 실행할 때는 프로젝트 루트). "Export connections CSV"는 저장할 위치를 묻고,
마지막으로 사용한 폴더(처음에는 사용자 자신의 폴더)에 날짜와 시간이 들어간 이름을 제안합니다.
프로그램은 저장할 때마다 전체 경로를 로그에 기록합니다. 사용자 자신의 폴더는 프로그램 폴더 밖에
두는데, 직접 업데이트하든 패키지 관리자로 업데이트하든 프로그램 폴더가 교체되면서 파일이 함께 사라지는
일이 없게 하기 위해서입니다. 모든 것을 다른 곳에 두려면 `BEAN_DATA_DIR`을 원하는 폴더로 설정하세요.
예를 들어 휴대용 사본이 있는 같은 USB 메모리에 둘 수 있습니다.

이 폴더는 프로그램이 실행되는 Windows 계정의 것입니다. 관리자 권한이 없는 계정에서 상승 프롬프트에
동의하면, 입력한 비밀번호의 관리자 계정으로 프로그램이 실행되고 그 계정의 폴더를 사용합니다. 그래서
권한 상승 없이 저장한 프로필은 상승한 상태에서 보이는 프로필이 아닙니다. "About"과 `--doctor`는 모두
사용 중인 폴더를 출력하므로 지금 어느 폴더를 보고 있는지 언제든 알 수 있습니다. 컴퓨터의 모든 계정이
하나의 공용 폴더를 쓰게 하려면 관리자가 `BEAN_DATA_DIR`을 시스템 전체 환경 변수로 설정할 수 있습니다.

| | **Statistics** ("Export CSV", Statistics -> Live) | **Connections** ("Export connections CSV") |
|---|---|---|
| 파일 | `bean_network_tester_stats.csv` | 직접 고릅니다 - `bean_network_tester_connections_<날짜>_<시각>.csv`를 제안합니다 |
| 모드 | 클릭할 때마다 행을 **덧붙입니다** - 여러 실행에 걸쳐 차트를 만들 수 있는 로그 | **내보낼 때마다 파일 하나** - 지금 표의 스냅샷 (있는 파일을 고르면 그 파일을 바꿉니다) |
| 쓰기 방식 | 원자적(임시 파일 + 이름 변경)이므로 쓰는 도중 비정상 종료되어도 잘리지 않습니다 | 동일 |
| 내 검색 / 정렬 | 해당 없음 | **반영됩니다** - 파일이 보고 있던 화면과 일치합니다 |
| "Show only the targeted traffic" | **일부러 무시됩니다** - 아래 참고 | **반영됩니다** |
| "Row limit" 필드 | 해당 없음 | **무시됩니다** - 그려진 행만이 아니라 필터링된 모든 행을 내보냅니다 |
| 버전 사이에 열이 바뀔 때 | 이전 파일은 타임스탬프를 붙여 이름을 바꾸고 새 파일을 시작하므로, 오래된 머리글 아래에서 행이 어긋나는 일이 없습니다 | 해당 없음 |
| 인코딩 | 바이트 순서 표식이 없는 UTF-8. 더블클릭으로 열면 Excel은 이런 파일을 Windows 코드 페이지로 읽어서 그 밖의 문자(폴란드어나 중국어로 된 프로세스 이름)를 깨뜨립니다. **Data > Get Data > From File > From Text/CSV**로 열고 **File Origin**을 **65001: Unicode (UTF-8)**로 설정하세요 | 동일 |

통계 CSV가 "show only the targeted traffic" 스위치를 따르지 않는 이유는 덧붙이는 로그이기 때문입니다. 어떤
행에서는 열이 한 가지를 뜻하고 나머지 행에서는 다른 것을 뜻하는 파일은, 그 파일이 존재하는 이유인
스프레드시트에는 쓸모없는 것보다 더 나쁩니다. 대신 **두 가지** 합계를 모두 담습니다
(`bytes_in`/`bytes_out`와 `delivered_in_scope_bytes_*`). 그래서 직접 좁히면서도 어느 것이 어느 것인지
알 수 있습니다. **"Capture only the targeted traffic"은 그런 식으로 되돌릴 수 없습니다.** 애초에
`packets_seen`이 세는 대상이 달라지기 때문이며, 그래서 모든 행이 `capture_narrowed`에 그것을 기록합니다.

### Statistics CSV 열

`time`, 세션의 캡처 범위, 그다음 모든 카운터가 이 순서로 나옵니다:

| 열 | 의미 |
|---|---|
| `time` | 클릭한 시점의 실제 시각 |
| `capture_narrowed` | 그 세션에서 "Capture only the targeted traffic"이 적용되었으면 `yes`이며, 이 경우 행의 모든 수치가 목적지의 트래픽**만** 다룹니다. `no`는 행이 트래픽 필터를 통과한 모든 것을 다룬다는 뜻입니다. 이 열이 없으면 `packets_seen`이 같은 두 행이 완전히 다른 트래픽을 설명할 수 있습니다 |
| `packets_seen` | 캡처한 패킷 |
| `packets_in_scope` | 그중 열화 대상으로 선택된 패킷 |
| `dropped_loss` | Loss 설정으로 버려진 패킷 |
| `loss_runs` | 그 손실이 몇 번의 연속(RUN)으로 도착했는지("Losses in a row" 참고). 연속 길이를 설정했는데 0이면 세션이 너무 짧아서 하나도 보지 못했거나, 손실이 100%라서 별도의 연속이 없다는 뜻입니다 |
| `dropped_overflow` | 도구 자체의 큐가 가득 차서 버려진 패킷(아래의 설명 참고) |
| `corrupted` | 페이로드가 뒤집힌 패킷 |
| `duplicated` | 큐에 들어간 추가 복사본 |
| `packets_reordered` | 들어온 순서와 다른 순서로 도구를 떠난 패킷. 지터나 스파이크를 설정했는데 0이면 패킷 간격이 너무 멀어서 어떤 패킷도 다른 패킷을 앞지르지 못했다는 뜻입니다. 방향별로 집계되므로, 바쁜 연결 두 개가 서로를 앞지르더라도 어느 쪽 끝에서도 순서가 어긋난 것을 보지 못할 수 있습니다 |
| `dropped_syn` | 버려진 TCP SYN("절대 열리지 않는 연결") |
| `dropped_mtu` | 최대 크기를 초과하여 버려진 패킷(MTU 블랙홀) |
| `dropped_nat` | NAT 매핑이 만료되어 버려진 패킷 |
| `dropped_nat_filter` | 이 컴퓨터가 먼저 보내지 않은 곳에서 들어와 NAT 필터링이 버린 패킷 |
| `dropped_rst` | 리셋 뒤 연결이 끊긴 상태로 유지되는 동안 삼켜진 트래픽 |
| `dropped_lan` | LAN 모드로 버려진 패킷(인터넷은 끊기고 로컬 네트워크는 살아 있음) |
| `dropped_local_network` | "Internet only"로 버려진 패킷(로컬 네트워크는 끊기고 인터넷과 루프백은 살아 있음) |
| `dropped_block` | 차단(방화벽) 필드로 버려진 패킷 |
| `dropped_link_outage` | 플래핑 장애 동안 버려진 패킷 |
| `dropped_rate_limit` | 가득 찬 속도 제한 버퍼로 버려진 패킷 |
| `dropped_at_stop` | 세션이 멈출 때 폐기된, 큐에 있던 패킷 |
| `dropped_send_failed` | 드라이버가 다시 주입하기를 거부한 패킷 |
| `connections_reset` | 실제로 끊어진 연결 |
| `connections_refused` | 무시되는 대신 거부된 차단 연결(`--block-reject`) |
| `rst_sent` | 스택에 도달한 RST 패킷 |
| `bytes_in` / `bytes_out` | 전달된 바이트, 캡처한 모든 트래픽 |
| `bytes_in_total` / `bytes_out_total` | 열화 전의 캡처한 바이트 |
| `delivered_in_scope_bytes_down` / `delivered_in_scope_bytes_up` | 전달된 바이트, 대상 트래픽만 |
| `queue_len` / `queue_peak` | 지연 큐에서 대기 중인 패킷, 현재와 최고치 |
| `driver_wait_peak_ms` | 도구가 패킷을 보기 전에 드라이버가 패킷을 기다리게 한 가장 긴 시간이며, 도구가 읽기 시작한 뒤부터 셉니다(START가 아직 준비 중일 때 잡힌 패킷은 제외됩니다) |

마지막 세 가지 버림 카운터, `dropped_overflow`, `dropped_at_stop`, `dropped_send_failed`는 요청한
열화가 아니라 **도구 자체의** 손실이며, 그래서 따로 집계됩니다.

### Connections CSV 열

표와 같은 행이지만 **머리글은 표의 레이블이 아닙니다**. 표가 줄여 쓴 것을 풀어 씁니다. 표를 어떻게
배치했든 파일의 열과 순서는 항상 같으며, `network`, `loss[%]`, `avg speed`, `first packet`,
`last packet`은 파일에 없습니다:

| CSV 열 | 표의 열 |
|---|---|
| `process`, `pid`, `proto`, `remote_ip`, `remote_port`, `local_port`, `packets` | 같음, 줄이지 않은 형태 |
| `impaired` | `impaired?` (`yes` / `no`) |
| `dropped` | `dropped` |
| `delivered_down_bytes`, `delivered_up_bytes`, `delivered_total_bytes` | `down`, `up`, `total` - 여기서는 **항상 원시 바이트**이며, 화면이 고른 단위가 아닙니다 |
| `captured_down_bytes`, `captured_up_bytes`, `captured_total_bytes` | `down seen`, `up seen` (그리고 그 합계) |
| `avg_bytes` | `avg[B]` |
| `duration_s`, `idle_s` | `time[s]`, `idle[s]` |
| `ice` | `ICE`(`LAN`, `NAT`, `WAN`, `TURN`, `STUN` 또는 비어 있음) - **마지막** 열이므로, 열을 위치로 읽는 프로그램이 밀리지 않습니다 |

## 시나리오 파일 형식

시나리오는 타임라인입니다. 단계의 목록이며, 각 단계에는 초 단위 시간과 그 순간에 할 일이 있습니다.
파일은 JSON이고, 객체이거나 단계만 담은 목록입니다:

```json
{
  "loop": true,
  "steps": [
    { "at": 0,  "settings": { "latency": 20, "jitter": 15, "loss": 1, "down": 1024, "up": 256 } },
    { "at": 20, "settings": { "loss": 3, "down": 512 } },
    { "at": 45, "action": "reset_tcp", "duration": 5 },
    { "at": 60, "settings": { "loss": 0, "flap_period": 0 } }
  ]
}
```

**파일 수준**

| 키 | 의미 |
|---|---|
| `steps` | 필수 - 단계의 목록. 최상위의 단순한 `[ ... ]`도 동작하며 `loop: false`를 뜻합니다. |
| `loop` | 선택, 기본값 `false`. 타임라인을 끝없이 다시 재생하며, 마지막 단계의 `at` 뒤에 다시 시작합니다. 마지막 단계의 설정과 동작은 매번 다시 시작하기 직전에 적용되므로 루프에서는 잠깐만 지속됩니다. 마지막 국면을 유지하려면 더 뒤의 단계를 추가하세요. |

**시나리오가 실행되는 동안의 "Apply changes"** - 즉시 적용되며, 이후의 모든 단계는 START가 세션에 준
설정이 아니라 이것을 기반으로 쌓입니다. 어떤 단계도 건드리지 않는 설정(대상 프로세스, 목적지 지정)은
끝까지 새 값을 유지합니다. 단계가 설정하는 설정은 다음 단계까지만 새 값을 유지하며, 다음 단계가
시나리오의 값을 되돌려 놓습니다.

**단계 수준** - 단계에는 `settings`, `action` 또는 둘 다 필요합니다. 둘 다 없는 단계는 일시 정지가
아니라 오류입니다.

| 키 | 의미 |
|---|---|
| `at` | 필수 - 세션 시작으로부터의 초(`>= 0`). 단계는 이 값으로 정렬되므로 파일 안의 순서는 중요하지 않습니다. |
| `settings` | **부분적인** 설정 객체. **누적됩니다**: 각 단계는 앞 단계들이 남긴 상태를 수정하므로, 값은 이후의 어떤 단계가 되돌리기 전까지 유지됩니다. |
| `action` | `reset_tcp` - 그 순간 범위 안에 있는 TCP 연결을 끊습니다. **유일한 동작입니다.** 1.3 이전의 표기인 `reset_now`는 제거되었으므로, 아직 그것을 쓰는 파일은 단계를 지목하는 메시지와 함께 불러오기에 실패합니다. |
| `duration` | 리셋이 연결을 끊어 두는 초(기본값 `3`), 0보다 크고 3600 이하. `action`과 함께일 때만 유효합니다. |

**`settings`에 들어갈 수 있는 이름** - 도구가 가진 모든 설정이며, **설정 파일과 같은 이름**(즉 명령줄
플래그의 대시를 밑줄로 바꾼 것)을 씁니다: `loss`, `latency`, `jitter`, `down`, `up`, `buffer`,
`spike_prob`, `flap_period`, `dst_ip`, `block_port`, `target`, `rate_schedule`, `max_size`,
`nat_timeout`, `rst_prob`, `lan_mode`, `internet_only` 등입니다.
`--print-config`를 실행하면 모든 이름과 현재 값을 출력합니다. 단계는 `filter`, `duration`,
`narrow_filter`, `row_limit`, `seed`를 바꿀 수 없습니다. 세션은 앞의 셋과 `seed`를 START할 때만 받아들이고,
`row_limit`은 창의 표만 읽으며 엔진은 읽지 않습니다. 이들 중 하나를 설정하는 단계는 아무것도 바꾸지
않으며, 파일은 그래도 불러와지고 그렇다고 알려 줍니다.

**모든 것은 파일을 불러올 때 검증되며, 실수는 스스로 이름을 밝힙니다.** 알 수 없는 설정, 알 수 없는
동작, 알 수 없는 키, 숫자가 아닌 `duration`, 아무것도 하지 않는 단계, 비어 있거나 **1000**단계보다 긴
단계 목록은 각각 단계 번호를 가리키는 메시지와 함께 실패합니다. 들리는 것보다 중요한 일입니다. 철자가
틀린 키는 예전에는 **조용히 무시되어** `"duraton"`은 리셋을 기본값인 3초로 둔 채 넘어갔고 `"lop"`은
반복을 조용히 꺼 버렸으며, 두 경우 모두 도구가 파일을 무시하는 것처럼 보였습니다.

단계는 **0.1초마다** 울리는 타이머로 적용되므로 1초 미만의 타이밍은 그 정도까지만 지켜집니다.
`--dry-run`은 드라이버를 건드리지 않고 `--scenario`를 검증하므로 파이프라인에서 값싼 검사가 됩니다.

### `scenarios/`에 포함된 시나리오

`upload-drop-midway.json`을 제외한 모든 시나리오가 반복되므로, 하나를 시작해 두고 그냥 돌려 둘 수
있습니다.

| 파일 | 재현하는 것 |
|---|---|
| `cafe-wifi.json` | 85초에 걸쳐 손님으로 차 가는 카페: 괜찮던 링크가 핑 ~240 ms, 손실 6%, 2 Mbit/s까지 나빠지고, 최악의 지점에서는 12초마다 연결이 완전히 끊긴 뒤 회복됩니다. |
| `mobile-lte-to-3g.json` | LTE 커버리지를 벗어나는 휴대폰: 다운 33 Mbit/s에서 3G의 0.8로 떨어지고, 60초에 **TCP 리셋과 함께 완전히 끊겼다가** 부분적으로 회복되어 LTE로 돌아옵니다. 요청 도중 네트워크가 죽을 때 앱이 어떻게 하는지 테스트하는 시나리오입니다. |
| `congested-vpn.json` | 다운로드는 멀쩡한데 **업로드**가 무너지는 VPN(512에서 160 KB/s로), 지연 스파이크, 1400의 MTU, 가끔 일어나는 리셋이 있습니다. |
| `failing-dns.json` | **포트 53만** 겨냥합니다(DNS. TCP로 하는 DNS를 그대로 두려면 START 전에 Filter를 "UDP only"로 설정하세요). 이름 확인이 손실 60%와 ping 1.5초로 나빠지고, **13초 동안 100% 죽었다가** 돌아옵니다. 컴퓨터의 다른 모든 것은 계속 동작하며, 그래서 장애 테스트가 아니라 DNS 테스트가 됩니다. |
| `overloaded-game-server.json` | 부하에 처지는 서버: ping, 지터, 손실, 중복이 함께 오르고, 패킷의 45%에서 지연 스파이크가 800 ms까지 이릅니다. |
| `same-loss-in-runs.json` | 실행 내내 같은 5% 손실이 네 가지 다른 방식으로 도착합니다. 고르게 분산, 그다음 5, 15, 40패킷의 연속입니다. 다른 것은 아무것도 바뀌지 않으므로, 무엇이 깨지든 그것은 손실의 양이 아니라 손실의 형태 때문입니다. 재연결 경로가 동작하는지 알아내는 시나리오입니다. |
| `upload-drop-midway.json` | **반복하지 않습니다** - 한 번만 실행됩니다. 정상적으로 시작한 업로드가 나빠지다가 전송 도중 TCP 리셋과 함께 **0으로 끊기고** 부분적으로 회복됩니다. 이어 올리기와 거짓말하는 진행률 표시줄을 테스트하는 시나리오입니다. |
| `blocked-endpoint.json` | 백엔드 하나(`203.0.113.0/24`)가 20초에 **차단되고** 나머지는 모두 계속 동작하다가 차단이 풀립니다. 단일 의존성에 대한 타임아웃, 재시도, 대체 경로를 테스트하는 시나리오입니다. |

### 통화를 위한 경로 사다리

Control 페이지의 "Load scenario..." 옆에 있는 *Path ladder...*는 이 컴퓨터와 다른 컴퓨터 사이의
통화를 테스트하는 시나리오를 씁니다. 통화에는 네트워크를 지나는 경로가 여러 개 있습니다. 로컬
네트워크를 바로 건너는 경로, 라우터를 거치는 경로(STUN), 릴레이를 거치는 경로(TURN)입니다.
시나리오는 이 경로를 하나씩 차단합니다. 먼저 상대 컴퓨터의 주소, 다음으로 이 네트워크의 공인
주소, 그다음 TURN 서버이며, 이어서 이 주소들을 다시 열고 한 단계 뒤에 끝나므로 통화가 돌아오는지
볼 시간이 있습니다. 필수는 상대 컴퓨터의 주소뿐이고,
각 단계는 다른 시간(5~3600)을 고르지 않으면 60초 동안 이어집니다. 창은 Connections 페이지와 NAT
and STUN 도구가 이미 본 것을 채워 넣고, 주소가 이 컴퓨터의 라우터이면 경고합니다. 라우터를
차단하면 이 컴퓨터가 라우터에 묻는 것, 예를 들어 이름(DNS)도 차단되기 때문입니다. 통화를 시작하고
세션을 시작한 다음, 통화가 다음 경로로 옮겨 가는지 실패하는지 지켜보세요. 단계는 Blocking의 IP
주소만 바꾸므로 거기서 차단한 포트는 계속 차단됩니다. 저장된 파일은 평범한 시나리오입니다.
`--scenario path-ladder.json`으로 명령줄에서 실행할 수 있고, AI 어시스턴트는 MCP 도구
`path_ladder`로 같은 시나리오를 만듭니다.

## CI/CD 활용 예시

### 1. E2E 테스트 배경에서의 링크 열화 (GitHub Actions, Windows)

테스트는 지연 300 ms와 손실 5%에서 실행됩니다. 셰이퍼는 120초 뒤에 스스로 멈추므로, "멈춰 버린" 단계가
에이전트에 망가진 네트워크를 남기는 일이 없습니다.

```yaml
- name: Start the network shaper (background, self-stopping)
  shell: pwsh
  run: |
    $p = Start-Process -FilePath dist\BeanNetworkTester\BeanNetworkTester.exe `
      -ArgumentList '--latency','300','--loss','5','--duration','120',
                    '--dst-port','443','--fail-on-no-traffic',
                    '--format','json','--log-file','shaper.log' `
      -RedirectStandardOutput shaper.ndjson -PassThru
    "SHAPER_PID=$($p.Id)" >> $env:GITHUB_ENV

- name: Run the E2E suite under bad network
  run: npm run test:e2e

- name: Stop the shaper and check it actually impaired something
  if: always()
  shell: pwsh
  run: |
    Stop-Process -Id $env:SHAPER_PID -ErrorAction SilentlyContinue
    Get-Content shaper.ndjson | Select-Object -Last 1
```

> **참고:** 백그라운드 프로세스는 `--duration`과 함께 실행하세요. 안전망입니다. "Stop" 단계가 실행되지
> 않더라도(작업 취소, 타임아웃) 세션이 스스로 닫히고, 드라이버가 해제되며, 에이전트는 정상 네트워크를
> 되찾습니다.

### 2. pre-commit / PR에서의 설정 검증 (드라이버 없음, 관리자 권한 없음)

```bat
BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```
코드 `0` = 파일이 유효합니다. `3` = 오류가 있습니다(stderr에 읽을 수 있는 메시지가 나옵니다). 철자가
틀린 설정은 오류로 취급되며 어떤 키인지 알려 줍니다. 예전에는 조용히 버려져서 검사는 통과하고 실행은 그
설정 없이 나갔습니다.

`--dry-run`은 컴퓨터가 아니라 **설정**을 검사합니다. 관리자 권한이나 드라이버에 대해 묻지 않으므로, 실제로
캡처를 실행할 수 없는 빌드 에이전트에서도 `0`으로 답합니다. 의도된 동작입니다. 한 곳에서 설정을 검증하고
다른 곳에서 실행하는 것은 흔한 일입니다. 두 가지 모두의 답을 얻고 싶다면 둘을 함께 실행하세요:

```bat
BeanNetworkTester.exe --doctor && BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```

### 3. 산출물이 남는 짧고 반복 가능한 실행

```bat
BeanNetworkTester.exe --preset presets.3g --seed 42 --duration 60 ^
  --repro-out repro.json --format json --fail-on-no-traffic > run.ndjson
```
산출물(`run.ndjson`, `repro.json`)만으로 조건을 1:1로 다시 만들 수 있습니다. `repro.json`에는 바로 쓸 수
있는 `cli_command`가 들어 있습니다.

### 4. 에이전트 환경 정리

```bat
BeanNetworkTester.exe --doctor
BeanNetworkTester.exe --cleanup-driver
```

## .exe 빌드하기

Windows에서:

```bat
pip install pyinstaller pydivert psutil
pyinstaller --noconfirm BeanNetworkTester.spec
```

결과: **`dist\BeanNetworkTester\BeanNetworkTester.exe`**(exe, WinDivert 드라이버, 번역, 아이콘이 들어
있는 디렉터리). 그 파일 하나가 **GUI와 CLI를 모두** 실행합니다.

의도적인 빌드 결정이 세 가지 있습니다(필요 없이 바꾸지 마세요. 각각 실제 버그를 고칩니다):

- **콘솔 서브시스템**(`--noconsole`이 아님): 그렇지 않으면 exe에 `stdout`/`stderr`가 없고, `cmd.exe`와
  PowerShell은 GUI 프로세스를 **기다리지 않으므로** CI에서 출력도 종료 코드도 보이지 않습니다. GUI를
  시작할 때 프로그램이 스스로 콘솔에서 분리되므로 더블클릭해도 검은 창이 남지 않습니다.
- **onedir**(`--onefile`이 아님): `pydivert`가 `WinDivert64.sys`를 포함하는데, onefile은 그것을
  `%TEMP%\_MEIxxxx`에 풀었습니다. 커널은 로드된 `.sys`에 대한 열린 핸들을 쥐고 있으므로 재시작할 때까지
  그 디렉터리를 **삭제할 수 없었습니다**. 디렉터리 빌드에서는 드라이버가 exe 옆의 고정된 경로에 있습니다.
- **`asInvoker`**(`--uac-admin`이 아님): `requireAdministrator`는 권한을 상승할 때 항상 **새** 프로세스를
  만들어 호출자의 파이프와 종료 코드를 잃습니다. 지금은 GUI가 스스로 권한 상승을 요청하며, CLI는
  권한이 없으면 코드 `7`과 분명한 메시지로 끝납니다(`--simulate`에는 필요하지 않습니다).

아이콘은 Pillow 스크립트(`pip install pillow`)로 다시 생성할 수 있지만, 일반적인 동작에는 Pillow가
필요하지 않습니다.

## 주의 사항 (버그를 등록하기 전에 읽으세요)

- **`--duration`은 단순한 편의가 아니라 안전망입니다.** 이것이 없으면 세션은 `Ctrl+C` / STOP까지
  계속됩니다. CI에서는 **항상** `--duration`을 주세요. 한 가지 예외는 타임라인이 있는 시나리오입니다.
  반복하지 않고 단계가 둘 이상인 파일로 `--scenario`를 쓰면 이제 시나리오가 끝날 때 실행도 끝나며,
  시작할 때 그렇다고 알려 줍니다. 반복하거나 단계가 하나뿐인 시나리오는 멈출 끝이 없으므로, 경고를
  하고 직접 멈출 때까지 계속됩니다.
- **콘솔 창을 닫으면 실행이 깔끔하게 멈추지만, 로그아웃하면 그렇지 않습니다.** 콘솔 창을 닫으면 Ctrl+Break와
  같은 방식으로 실행이 끝납니다. 캡처가 멈추고, 요약이 출력되고, 요청했다면 `--repro-out` 보고서와
  `--log-file`이 쓰이고, WinDivert 드라이버가 언로드되고, 로그에 `Terminated (console window closed).`가
  남고, 종료 코드는 `143`입니다. Windows는 이 정리를 위해 약 5초만 기다립니다. 로그아웃하거나 종료하면
  프로그램이 즉시 끝납니다. Windows가 캡처를 닫으므로 열화된 트래픽이 남지는 않지만, 로그아웃 뒤에는
  `--cleanup-driver`를 실행하거나 재시작할 때까지 드라이버가 로드된 채 남을 수 있습니다.
- **트래픽이 없어도 초록불입니다.** 필터가 패킷을 하나도 잡지 못해도 프로그램은 올바르게 동작하며 코드
  `0`으로 종료합니다. 이것을 오류로 만들고 싶다면 `--fail-on-no-traffic`을 쓰세요.
- **트래픽 필터와 지속 시간은 START부터만 적용됩니다**(GUI와 같습니다). "Apply changes"는 이들을
  건드리지 않습니다.
- **STOP 뒤에는 지연 큐에서 기다리던 패킷이 버려집니다.** `--latency 5000`에서는 한꺼번에 꽤 많은 패킷이
  될 수 있습니다. 누수가 아니라 세션의 끝입니다.
- **속도 제한에는 버퍼가 있습니다(`--buffer`, 기본값 1000 ms).** 제한을 넘는 부하가 들어오면 버퍼가
  가득 찬 뒤 초과분은 "Rate-limit drop"(별도 카운터)으로 처리됩니다. 막힌 링크의 동작이며 버그가
  아닙니다. 세션 도중에 제한을 올리면 버퍼가 비워진 뒤에야(최대 ~`--buffer` ms) 효과가 나타납니다. 예전의
  무제한 버퍼(지연이 커지는 대가로 버림 대신 패킷을 유지)를 원하나요? `--buffer 0`으로 설정하세요.
- **`--dst-port "!53"`은 포트가 없는 트래픽(예: ICMP)도 잡습니다.** 포트가 없는 패킷은 "포트 53이
  아닙니다".
- **이름만 쓴 프로세스 이름은 부분 문자열입니다.** `--target chrome`은 `chromedriver.exe`도 잡습니다.
  정확히 지정하려면: `--target "re:^chrome\.exe$"`.
- **범위는 양쪽 끝을 모두 포함합니다**(`80-80` = 포트 하나). nmap/iptables와 같습니다.
- **CLI는 GUI와 시스템 언어에 관계없이 항상 영어입니다.**
- **`-q`는 정말로 조용합니다.** 성공하면 아무것도 출력하지 않습니다. 결과는 종료 코드에서 읽으세요(또는
  `--format json`을 추가하세요).
- **관리자 권한 없이 실행하면**(그리고 `--simulate` 없이) "침묵"이 아니라 코드 `7`로 끝납니다.
- **드라이버가 `%TEMP%`의 파일을 잠갔나요?** 옛 onefile 빌드의 유물입니다.
  `BeanNetworkTester.exe --cleanup-driver`가 시스템 재시작 없이 풀어 줍니다.

## 테스트

엔진은 WinDivert와 분리되어 있으므로 테스트는 어떤 시스템에서든 실행됩니다(Windows도, 관리자 권한도,
tkinter도 필요하지 않습니다). 스위트는 **pytest**를 기반으로 합니다:

```bat
pip install --require-hashes -r requirements.txt
pip install -r requirements-dev.txt
python -m pytest tests
```

모든 메커니즘을 다룹니다: 손실, 지연, 지터, 방향별 속도 제한, 손상, 중복, 필터 표현식(목록, 범위, `!`, `>`,
`<`, 와일드카드, `re:`, CIDR, IPv6), 프로세스/목적지 대상 지정, SYN 버림, MTU, 플래핑, NAT 만료, RST 주입,
지연 스파이크, 스케줄, 연결 로그, 반복 가능성(시드), 시나리오, 설정 파일, 요약(PL/EN), UI 번역, 재현(유효
시드, 이벤트 로그, 보고서, CLI 명령). 별도의 테스트가 GUI 스모크(`smoke_gui.py`, 가짜 tkinter 위에서)도
실행하며, 저장소 규약(이름 짓기, 코어 패키지에 tkinter 없음, 허용된 계층 구조)도 테스트로 지켜집니다.

**CI/CD CLI 규약**은 따로 지켜집니다:
- `tests/test_cli_runtime.py` - 종료 코드(0/1/3/4/5/6/130/143), `--duration` 정확도("가장 가까운 보고
  시점까지"가 아님), stdout/stderr 분리, NDJSON, `-q`/`-v`, `--dry-run`, `--print-config`,
  `--min-packets`, 설정 파일에 대한 `--duration`의 우선순위. 보고 루프에는 주입된 시계가 쓰이므로
  지속 시간 테스트는 마이크로초 만에 실행됩니다.
- `tests/test_failsafe.py` - 세션이 `duration` 뒤에 스스로 멈추는 것, 죽은 캡처 스레드가 *fail-open*
  (드라이버 해제 = 네트워크 복귀)을 일으키는 것, GUI `_tick`이 예외에서 살아남는 것, 대상 지정 스레드가
  tkinter를 절대 건드리지 않는 것, 창을 닫으면 항상 엔진이 해제되는 것.

**GitHub Actions**는 매 푸시마다 같은 테스트를 실행하며(`.github/workflows/ci.yml`), Linux + **Windows**
매트릭스에서 **커버리지 게이트**가 걸린 스위트, 가짜 tkinter 위의 GUI 스모크, 종료 코드 검증, NDJSON 검사,
`--doctor`와 `--license`를 실행한 다음, **`.exe` 빌드와 빌드된 파일의 스모크 테스트**(`--version`,
`--simulate`, 잘못된 설정 -> 코드 3), 그리고 WinDivert 드라이버가 정말로 exe 옆에 함께 들어갔는지 확인한 뒤
내려받을 수 있는 산출물을 만듭니다.

<!-- ci-jobs:start -->
그 워크플로의 모든 작업과, 빨간불이 뜨면 무엇을 뜻하는지:

| 작업 | 하는 일 |
|---|---|
| `quick-checks` | 한 대의 머신에서 실행하는 짧은 검사 세 가지이며, 결과는 각각 따로 표시됩니다. **ruff**: 죽은 코드, 버그 형태, 복잡도 상한, 인수 개수 상한이 실행을 실패시키고, 보안 계열은 보고만 하고 막지 않습니다. **mypy**: 패키지 전체를 검사합니다. 풀 리퀘스트에서는 커밋 메시지와 설명도 검사합니다: 영어, 일반 하이픈, 특정 컴퓨터에만 해당하는 내용 없음 |
| `semgrep` | 기본 레지스트리 규칙 집합. ERROR, HIGH, CRITICAL은 실행을 실패시키고 나머지는 출력만 합니다 |
| `mutations` | 보호되는 동작을 하나씩 깨뜨려서 그 테스트가 빨간불이 되는지 증명합니다. 풀 리퀘스트는 건드린 항목만 실행하고, 주간 실행은 전부 실행합니다 |
| `fuzz` | 무작위 설정, 패킷, 파일, 클릭을 프로그램에 넣어 보는 테스트. 풀 리퀘스트보다 15배 많은 입력을 매번 새로 만들어 씁니다. 매주, 그리고 직접 시작할 때 실행합니다 |
| `audit` | 고정된 집합에 대한 **pip-audit**. 주간으로 실행하여 바뀌지 않은 버전 아래에서 세상이 움직였는지 묻고, requirements 파일을 수정하는 풀 리퀘스트에서는 집합이 움직였는지 묻습니다. 주간 실행은 이슈를 열고, 취약한 것을 고정하는 풀 리퀘스트는 그냥 실패합니다 |
| `tests` | Linux와 Windows에서 스위트, GUI 스모크, 실제 Tk 렌더 검사, CLI 검증 |
| `linux-capture` | 실제 커널에서 실행하는 Linux 캡처: root 권한의 명령줄을 전용 네트워크 네임스페이스 안에서 실행하며, 지연과 손실이 대상에만 적용되어야 한다. 병합에 필수는 아님 |
| `build` | 스모크 테스트를 거친 Windows 실행 파일과, 드라이버 검사 및 라이선스 레지스트리 스캔 |
| `cron-issue` | 주간 실행이 빨간불이 되면 이슈를 열며, 어떤 작업이 실패했는지에 따라 중복을 제거합니다. 크론은 놓치기 쉽고 다른 어떤 것도 그것을 알려 주지 않습니다. 수동으로 실행한 경우에도 응답하는데, 빨간 월요일을 기다리지 않고 이 작업을 시험해 볼 수 있는 유일한 방법입니다. 풀 리퀘스트에서는 절대 실행되지 않고, 스스로 이슈를 닫지도 않습니다 |
<!-- ci-jobs:end -->

**정적 검사 세 가지가 테스트와 나란히 실행됩니다.** 소스를 실행하지 않고 읽기 때문에 Linux에서만
실행됩니다. **ruff**는 죽은 코드나 버그 형태(`F`와 `B`)가 발견되면 풀 리퀘스트를 실패시키고, 보안
계열(`S`, `ASYNC`)은 막지 않는 주석으로만 보고합니다. 규칙 중 둘은 의견이 아니라 상한입니다. 함수를
통과하는 경로의 수에 대한 `C90`과 함수가 받는 인수의 수에 대한 `PLR0913`이며, 둘 다 오늘 존재하는 가장
넓은 값으로 설정되어 있으므로 무언가가 그것을 넘어 커질 때까지는 조용합니다. **mypy**는 패키지의 타입을
검사합니다. **semgrep**은 기본 레지스트리 규칙 집합으로 스캔하며, ERROR, HIGH, CRITICAL의 발견은 실행을
실패시키고 그 아래의 모든 것은 전부 출력합니다. 세 도구의 버전은 모두 고정되어 있으므로, 린터의 새
릴리스가 아무것도 바꾸지 않은 풀 리퀘스트를 빨간불로 만들 수 없습니다. ruff와 mypy는 CI가 정확한 파일
해시로 설치하는 `requirements-lint.txt`에, semgrep은 버전만 고정하는 `requirements-scan.txt`에 있습니다.
semgrep은 실행할 때 규칙을 내려받기 때문에, 고정으로도 안정적인 답을 약속할 수 없는 유일한 곳입니다.

**의존성은 세 방향에서 검사됩니다.** `audit` 작업은 설치된 상태의 런타임 및 빌드 집합에 pip-audit를
실행합니다. `review new dependencies`(`.github/workflows/dependency-review.yml`)는 알려진 권고가 있는
의존성이나 프로젝트가 배포할 수 없는 라이선스의 의존성을 추가하는 풀 리퀘스트를 실패시킵니다.
**OSV-Scanner**(`.github/workflows/osv-scanner.yml`)는 고정된 모든 requirements 파일을 OSV 데이터베이스와
대조합니다. `master`와 매주 Security 탭에 보고하고, 풀 리퀘스트에서는 그 풀 리퀘스트가 새 권고를 들여올
때만 실패시킵니다.

어떤 단위 테스트도 대신할 수 없어서 알아 둘 만한 단계가 하나 있습니다. 가상 화면 아래에서 **실제 Tk로 하는
GUI 렌더 검사**이며, 지원하는 최소 해상도 1366x768에서 **모든 언어로** 실행됩니다. 실제 창을 만들고, 모든
페이지를 돌아다니고, About 창을 열며, 버튼이 요구하는 것보다 좁을 때, 즉 텍스트가 잘릴 때 빌드를
실패시킵니다. 폴란드어 레이블은 영어보다 길어서 레이아웃이 깨지는 곳이 바로 거기이며, 영어에서는 보이지
않던 문제를 잡아낸 적이 있습니다.

릴리스는 `v*` 태그에서 두 번째 워크플로(`.github/workflows/release.yml`)를 통해 나갑니다. 태그를
`VERSION.txt`와 대조하고, 변경 로그가 아직 열려 있으면 게시를 거부하고, exe를 빌드하여 스모크 테스트를
하고, SPDX SBOM이 첨부된 **초안**을 엽니다. 일부러 아카이브는 게시하지 않습니다. 서명 키가 어떤
러너도 닿을 수 없는 하드웨어 카드에 있으므로, 아카이브는 관리자의 컴퓨터에서 서명(`tools/sign_release.py`)하여
거기서 업로드하며, 세 번째 워크플로가 실제로 배포되는 바이트를 증명합니다.

따라서 게시된 릴리스에는 zip, 이 README가 검증하라고 안내하는 `SHA256SUMS.txt`, SBOM, 증명 번들이
들어 있습니다. 정식 릴리스에는 다섯 번째 파일인 `.msi` 설치 관리자가 더해집니다. 릴리스 후보에는 없는데,
Windows Installer는 `-rc.1`을 무시하므로 후보와 그 릴리스를 같은 버전으로 취급하기 때문입니다.

## 프로젝트 구조

코드는 `beantester/` 패키지로 나뉘어 있습니다. 얇은 실행기 `bean_network_tester.py`가 루트에 남아 있으므로
기존의 모든 명령(README, 재현 보고서, PyInstaller)이 그대로 동작합니다.

```
bean_network_tester.py   실행기 + 호환성 파사드(공개 API를 다시 내보냄)
beantester/              구현 패키지
  core.py                패킷별 결정을 내리는 순수 코어(BeanCore)
  flow_table.py          크기 상한이 있는 흐름 기록표, NAT와 리셋용 (순수)
  damage.py              세션이 입힌 피해: 버림 이유, 손실/손상 비율
  engine.py              캡처/주입 스레드, 통계(BeanEngine)
  connlog.py             세션의 연결 로그: 흐름당 한 행, 그리고 그 상한
  wallclock.py           세션 자체의 시계로 잰 순간이 하루 중 몇 시였는지
  ice.py                 ICE 열: 어떤 UDP 흐름이 STUN을 나르는지, 그리고 데이터가 지나는 경로
  driverwait.py          도구가 받기 전에 패킷이 드라이버 큐에서 기다린 시간
  matchers.py            필터 표현식(목록/범위/!/>/</와일드카드/re:) - 공용
                         프로세스, IP, 포트 필드가 함께 쓰는 단일 기준
  settings.py            설정 모델, 설정 파일, apply_settings
  scenario.py  presets.py  filters.py  summary.py  repro.py  views.py
  cli.py                 인수 파서, CLI 모드, GUI/CLI 분기
  exitcodes.py           종료 코드 - CLI/CI-CD 규약(단일 기준)
  clilog.py              CLI 출력: 로그는 stderr([bean]), 데이터는 stdout(텍스트/NDJSON)
  winenv.py              Windows: 관리자 권한, 권한 상승(UAC), 콘솔 분리, DPI
  driver.py              WinDivert 드라이버 수명 주기 + --doctor / --cleanup-driver
  fields.py              필드 레지스트리 - 단일 기준: 타입, 레이블, 단위,
                         범위, 양식 섹션, 프로필 범위, CLI 플래그
  validators.py          숫자와 범위 검증(GUI, CLI, 설정 파일이 공용)
  portmap.py             소켓 표: 로컬 포트 -> PID (iphlpapi/ctypes, psutil로 대체),
                         그리고 Tools 탭을 위한 모든 소켓과 그 상태
  adapters.py            네트워크 어댑터와 나가는 경로(iphlpapi/ctypes), Tools 탭용
  proxy.py               이 계정과 이 컴퓨터가 쓰는 프록시(winhttp/ctypes와
                         레지스트리), 읽기 전용, Tools 탭용
  tcpreset.py            TCP 연결 하나를 리셋(iphlpapi/ctypes), Connections
                         페이지의 행 메뉴용
  targeting.py           실시간 대상 포트 집합: 프로세스 트리, 누락되면 재구성을 요청
  target_resolver.py     그 포트 집합을 패킷 경로 밖의 자체 스레드에서 재구성
  socketwatch.py         WinDivert SOCKET 이벤트에서 얻는 실시간 로컬 포트 -> PID (이벤트 기반 소스)
  jsonfile.py            원자적 쓰기 + 손상된 사용자 파일 격리
  ladder.py              경로 사다리: 통화 시나리오가 단계마다 차단하는 주소 (순수)
  crashlog.py            비정상 종료 로거: quiet/note/once, 격리, 백그라운드 보고
  appinfo.py             앱 식별 정보와 버전 리더(단일 출처: VERSION.txt)
  i18n.py  paths.py  utils.py  processes.py  synthetic.py  legal.py  scenario_runner.py
  nettools/              Tools 탭의 로직, 도구당 모듈 하나 - tkinter 없음,
                         그래서 창 없이 테스트됨
  gui/                   tkinter 인터페이스
    app.py               창 구성, 상태, 시작/중지, 변경 상태
    logview.py           로그 상자: 큐, 줄 버퍼, 위젯
    form.py              fields.FIELD_DEFS에서 생성되는 양식
    form_search.py       입력한 검색어를 필드 레지스트리와 대조(순수)
    scaling.py           DPI, 배율이 적용된 픽셀, 창/차트/툴팁 기하
    wheel.py             마우스 휠 정규화(순수 함수)
    scrollable.py        ScrollableFrame + 전역 휠 분배기 하나
    accordion.py         접을 수 있는 섹션
    ui_state.py          창 상태 저장(bean_network_tester_ui.json)
    prefs.py             ui.json에 저장되는 GUI 환경설정(언어, 차트, 로그)
    pages/               페이지 레지스트리: control, stats(하위 탭 3개), conns, toolbox(Tools)
    toolbox/             Tools 탭: 도구 레지스트리와 도구당 패널 하나
    field_actions.py     Control 페이지의 필드를 다른 곳에서 채우기(표 행 메뉴, Tools 탭)
    clipboard.py         텍스트 전체 복사, 클립보드를 다시 읽어 확인
    links.py             Donate와 GitHub 버튼 - 웹 페이지를 여는 유일한 코드
    configure.py         실제로 바뀌는 옵션만으로 위젯을 구성
    panels/              보조 창: "About", "Settings", 분리된 이벤트 로그
    widgets/             SortableTree(정렬, 행 비교, 행 메뉴), 그 머리글(열의 순서, 숨기기, 너비, 끌기),
                         행 복사
    table_layouts.py     각 표의 열 배치이며, 실행 사이에 ui.json에 보관
    table_menu.py        행 메뉴의 복사 항목이며, 모든 표에서 같음
    columns_dialog.py    "Columns" 창: 표가 어떤 열을 어떤 순서로 보여 줄지
    model_worker.py      표의 모델을 작업 스레드에서 재구성(UI가 막히지 않음)
    windows.py           보조 창의 기반 클래스와 레지스트리
    dialogs.py           messagebox/simpledialog를 대체하는 어두운 앱 내부 대화 상자
    ladder_dialog.py     "Path ladder" 창과 자동으로 채우는 내용
    rates.py             처리량 평균과 각 보기의 최고치(순수, 테스트 가능)
    scope.py             화면의 숫자가 다루는 범위(순수한 판정 하나)
    crash.py             GUI가 비정상 종료 로거에 전달하는 것: 보고 맥락, 브레드크럼
    csv_export.py        두 CSV 내보내기와 그것이 쓰는 열 이름
    session_repro.py     세션이 실행된 조건: 재현 보고서와 "Copy CLI command"
    applied.py           "Apply changes"가 양식과 비교하는 대상(순수 도우미)
    theme.py  chart.py  tooltip.py  profiles.py  icon.py  labels.py
lang/                    번역(en, pl, zh)
python/                  PyPI에 게시하는 pytest 도우미 (beannetworktester)
npm/                     npm에 게시하는 Playwright Test 도우미 (beannetworktester)
tests/                   pytest 테스트
smoke_gui.py             가짜 tkinter 위의 GUI 스모크
BeanNetworkTester.spec   빌드 레시피(onedir, console, asInvoker)
```

## 동작 원리 (간단히)

코어 `BeanCore.decide()`는 패킷의 운명을 다음 순서로 결정하는 순수 함수입니다:
대상 지정 -> LAN 모드 -> 차단(방화벽) -> NAT -> RST -> 플래핑 -> MTU -> SYN -> 손실 -> 손상 ->
지연/지터/스파이크 -> 처리량 제한(제한된 버퍼를 가진 토큰 버킷이며, 선택적으로 스케줄에서 가져옵니다) ->
중복. 캡처 스레드가 패킷을 읽고 결정을 실행합니다. 재주입 스레드가 정해진 순간에 패킷을 내보냅니다.
모든 무작위성은 하나의 생성기(선택적으로 시드를 지정)를 거칩니다.

## 참고 사항과 제한 사항

- 필터에 일치하는 트래픽을 수정합니다. 더 좁은 테스트에는 "Target process"나 "Target destination"을
  쓰세요.
- Ping = ICMP: 영향을 주려면 ICMP를 포함하는 필터를 고르세요.
- 속도 제한은 ping(작은 패킷)에서는 보기 어렵습니다. 파일 다운로드로 테스트하세요.
- 실제 연결을 끊으려면(RST) 캡처 드라이버가 필요합니다. Windows에서는 WinDivert, Linux에서는
  eBPFDivert입니다. 논리는 어디서나 실행되는
  테스트로 확인됩니다.
- 자신의 애플리케이션과 네트워크를 테스트하기 위한 도구입니다.

### 알아 두면 좋은 동작

- **스케줄은 반복됩니다** - 마지막 단계 뒤에 첫 단계로 돌아갑니다(`2:100:0, 2:500:0`은 100 KB/s로 2초,
  500 KB/s로 2초를 끝없이 번갈아 합니다). 세션 도중에 바뀐 스케줄을 적용하면 주기가 첫 단계부터
  다시 시작됩니다. 같은 스케줄을 다시 적용하거나 다른 설정을 바꾸면 주기는 그 자리에 그대로 있습니다.
- **스케줄은 고정 제한보다 우선합니다** - "Schedule" 필드가 비어 있지 않으면 "Download/Upload"(KB/s) 값은
  무시됩니다. 처리량이 스케줄 단계에서 나오기 때문입니다.
- **스케줄은 선택 사항이지만 유효해야 합니다** - 비어 있는 필드 = 스케줄 없음이고, 잘못된 항목(예:
  `1:100`, `2:abc:0`)은 오류로 보고됩니다. GUI는 세션을 시작하지 않고 CLI는 메시지와 함께 끝납니다.
  조용히 건너뛰는 것은 없습니다.
- **필터 표현식은 검증됩니다** - 프로세스/IP/포트 필드의 잘못된 항목(예: `999.1.1.1`, `2000-1000`,
  `>chrome`, `re:[`)은 조용히 아무것도 하지 않는 대신 오류로 보고됩니다. GUI에서는 필드가 빨간색으로
  바뀌고 그 아래에 이유가 표시되며, CLI는 `error: ...` 메시지와 함께 끝납니다. 주소 비교는 표기법에
  영향을 받지 않습니다(IPv6의 짧은 형태와 전체 형태는 같은 주소입니다).
- **긍정 항은 더해지고 제외는 빼집니다** - `80,443,!8080`은 "80 또는 443, 단 8080은 제외"를 뜻하고,
  `!53`만 쓰면 "53을 제외한 모든 것"을 뜻합니다. 항의 순서는 중요하지 않습니다. 자세한 내용과 예외적인
  경우는 [필터 구문](#필터-구문-프로세스--ip--포트)을 참고하세요.
- **범위는 양쪽 끝을 모두 포함합니다** - `8000-8100`은 8000과 8100을 포함하고(nmap/iptables와 같습니다),
  `80-80`은 정확히 포트 하나입니다.
- **"Target destination"의 IP와 포트는 AND로 결합됩니다** - 두 필드를 모두 설정하면 **두** 조건을 동시에
  만족하는 트래픽으로 좁혀집니다.
- **아주 낮은 속도 제한 = 실제 손실** - 기본 버퍼(1000 ms)에서는 버퍼가 가득 차면 제한을 넘는 초과분이
  버려지고 **"Rate-limit drop"** 통계(별도 카운터이며 "Loss"가 아닙니다)에 집계됩니다. 막힌 링크가 동작하는
  방식이므로, 이때 실효 손실은 설정한 "Loss" 비율보다 높을 수 있습니다. `--buffer 0`(무제한 버퍼)일 때만
  도구의 큐가 하드 상한인 **20 000**개 패킷 또는 **512 MB**까지 커지며, 그 뒤의 초과분은
  **"Queue overflow"**로 집계됩니다. 대상이 아닌 트래픽에는 같은 크기의 공간이 따로 있어 그대로 통과합니다.
- **비어 있는 Seed 필드 = 무작위 시드** - 프로그램은 그래도 구체적인 값을 뽑아 세션 패널에 보여 줍니다.
  설정 파일에서 값 `-1`은 "무작위로 정함"을 뜻하므로 `-1`을 일반 시드로 쓸 수 없습니다(음수를 포함한
  다른 모든 숫자는 정상적으로 동작합니다).
- **프로세스 대상 지정에는 자식 프로세스가 포함됩니다** - 소켓은 그것을 **연 프로세스나 그 조상 중
  하나**가 일치하면 대상에 속합니다. 그래서 `chrome.exe`(또는 브라우저 창의 PID)는 모든 연결을 쥐고 있는
  네트워크 프로세스도 잡습니다. 명시적인 제외가 이깁니다. `chrome, !chromedriver`는 부모를 통해
  `chromedriver`를 끌어들이지 않습니다.
- **프로세스 대상 지정은 느린 폴링이 아니라 소켓 이벤트로 구동됩니다.** WinDivert는 PID가 아니라 패킷을
  넘겨주므로, 패킷을 **로컬 포트**로 프로세스에 대응시킵니다. Windows에서는 도구가 시스템의 소켓
  이벤트(connect / bind / accept / close)를 일어나는 대로 지켜보므로, **이미** 범위 안에 있는 프로그램의
  새 연결 **또는 UDP 흐름**은 맨 첫 패킷부터 열화됩니다. 매번 새 포트를 쓰는 DNS 질의와 QUIC도
  여기에 해당합니다. 예외는 프로그램의 *첫* 연결입니다. 소켓을 하나라도 소유하기 전에는 그 프로그램을
  알아볼 단서가 없으므로 그 연결 하나는 건드리지 않고 지나갑니다. Linux와 시뮬레이션에서는
  대신 소켓 표를 초당 몇 번 검사하므로, 완전히 새로운 연결의 처음 몇 패킷이 빠져나갈 수 있고 아주 짧은
  교환(DNS 쿼리 하나)은 통째로 지나갈 수 있습니다. 어느 쪽이든 감시는 자체 스레드에서 실행되고 패킷을 처리하는 스레드에서는 절대 실행되지
  않으므로, 트래픽 손실로 이어질 수 없습니다.
- **테스트 중인 프로그램이 재시작되면 프로세스 id가 아니라 이름으로 겨냥하세요.** 측정 결과: 종료했다가
  새 프로세스 id로 돌아온 대상은 스스로 다시 잡히며, 재시작의 대가는 연결 정확히 하나, 즉 소켓을 소유하기
  전에 여는 연결뿐입니다. **프로세스 id**로 겨냥하면 절대 복구되지 않습니다. 그 id는 종료된 프로세스를
  가리켰기 때문에 재시작 이후의 모든 것이 건드려지지 않습니다. Windows가 나중에 같은 번호를 준 다른
  프로그램도 건드려지지 않습니다. 프로세스 id는 대상을 지정할 때 그것을 가졌던 프로세스만을 뜻합니다.
  명령줄에서는 그런 일이 일어날 때 실행이 그렇다고 알려 주고, 캡처한 트래픽 중 실제로 범위 안에 있던 양과
  함께 끝납니다. 창에서는 프로세스 필드 아래의 빨간 안내 문구입니다.
- **제외만 쓰면 도구가 식별하지 못하는 모든 것도 포함됩니다.** 프로세스 필드의 `!chrome`은 "chrome을 뺀
  모든 것을 열화"를 뜻하며, "모든 것"에는 소유 프로세스를 확인할 수 없는 모든 연결이 포함됩니다. 도구가
  열 수 없는 보호된 시스템 프로세스, 그리고 폴링 대체 방식에서는 완전히 새로운 소켓의 첫 패킷들입니다.
  **그러므로 애플리케이션을 보호하려고 제외를 쓰지 마세요.** 한 앱을 건드리지 않고 싶다면 망가뜨리고 싶은
  앱의 이름을 지정하세요(`--target thatapp`). 그러면 식별되지 않은 것은 건드리지 않고 지나가며, 이쪽이
  안전한 방향입니다. 아래의 포트에 대한 `!53`도 같은 원리입니다.
- **아무것도 잡지 못하는 대상 지정은 아무것도 망가뜨리지 않습니다** - 일치하는 프로세스에 열린 연결이
  없으면 트래픽은 건드려지지 않고 지나갑니다. 실행 중이 아닌 프로그램과 실행 중이지만 한가한 프로그램이
  모두 여기에 해당합니다. 그런 프로그램이 연결을 열면 도구는 몇 밀리초 안에 그것을 추가하므로, 그
  연결의 첫 패킷들은 건드려지지 않고 지나갈 수 있고 나머지는 열화됩니다. "아무것도 깨지지 않은 실행"은
  "앱이 버텼다"와 똑같아 보이기 때문에, 프로그램이 이를 분명히 알려 줍니다(필드 아래의 빨간 안내 문구와
  로그 항목).
- **이름만 쓴 프로세스 이름은 부분 문자열입니다** - `chrome`은 `chromedriver.exe`도 잡습니다. 오래된
  설정과의 호환성을 위해 일부러 유지한 동작입니다. 정확하게 지정하려면 `re:^chrome\.exe$`나 제외
  `chrome, !chromedriver`를 쓰세요.
- **모든 프로그램을 가리키는 대상은 아무것도 좁히지 못합니다** - `*.exe`, `exe`, `*`는 연결이 있는 거의
  모든 프로세스와 일치하므로, 그런 실행은 대상이 전혀 없는 실행과 같은 시작 시점 경고를 받습니다.
- **Statistics와 Connections는 기본적으로 캡처한 모든 트래픽을 보여 줍니다** - "Traffic to modify" 필터를
  통과하는 모든 것입니다. 대상 지정(프로세스 / IP / 포트)은 **무엇이 망가지는지**만 정하며 표와 카운터에
  보이는 것을 정하지 않습니다. Settings의 **"Scope"** 카드에 있는 두 스위치가 이를 바꾸는데, 둘은 같은
  것이 아닙니다:
  - **"Show only the targeted traffic"**는 카운터, 처리량 차트, Connections 표, 연결 CSV를 대상 지정이
    선택한 것으로 좁힙니다. 바뀌는 것은 보이는 것뿐이며, 무엇이 캡처되는지도, 무엇이 열화되는지도
    바뀌지 않고, 언제든 전환할 수 있습니다.
  - **"Capture only the targeted traffic"**는 *캡처 자체*를 좁힙니다. 드라이버가 목적지의 트래픽 외에는
    아무것도 넘겨주지 않으므로, 다룰 다른 것이 없어서 탭들이 그 트래픽만 다룹니다. 세션이 시작될 때
    고정되며, 드라이버의 필터 언어로 표현할 수 있는 목적지(단순한 주소, 목록, 범위, CIDR)에서만
    동작합니다. 와일드카드, `re:` 패턴, 또는 프로세스만으로 하는 대상 지정은 드라이버로 내려보낼 수
    없으며, 그때는 이 옵션이 아무 일도 하지 않습니다. 둘 중 어느 쪽을 얻는지는 START를 누르기 **전에**
    Scope 카드가 알려 주고, 시작할 때 로그가 다시 알려 주며, Session 패널의 **"Capture"** 행이 그
    실행에 대해 기록합니다.

  어느 쪽이 켜져 있든 **카운터 위와 Connections 표 위의 안내 문구가 그 수치가 실제로 무엇을 다루는지
  알려 줍니다**. 캡처가 좁혀졌고 *동시에* 프로세스 대상이 설정된 경우도 포함합니다. 이때 도구는 모든
  프로세스의 목적지 트래픽을 캡처하고 한 프로세스의 몫만 열화하므로, 카운터는 열화보다 더 많은 것을
  다룹니다.
  **"Show only"가 켜져 있어도 카운터 세 개는 전체 트래픽을 유지합니다.** "Queue overflow", "Dropped at
  stop", "Send failed"는 대상으로 지정하지 않은 트래픽을 포함해 *이 도구*가 잃은 패킷을 세며, 그것을
  숨기면 도구 자신의 피해를 숨기게 되기 때문입니다. 통계 CSV도 "Show only" 스위치를 따르지 않습니다. 덧붙이는
  로그이므로 두 합계를 별도의 열에 담습니다. 하지만 "Capture only"는 애초에 무엇이 집계되었는지를
  바꾸므로 행마다 `capture_narrowed`에 기록합니다. 재현 보고서와 `--format json`은 항상 두 숫자를 모두
  담습니다.
- **속도 제한은 평균을 형성합니다** - 토큰 버킷은 짧은 버스트를 통과시키므로, "Download/Upload peak"(1초
  창으로 평균을 낸 값)는 설정한 제한보다 약간 높을 수 있습니다. 중복은 제한에 포함됩니다(두 번째 사본도
  링크를 지나가기 때문입니다).
- **창에는 최대 크기가 있고 최대화할 수 없습니다** - 레이아웃(두 열 + 로그 막대)이 4K까지 늘어나면 의미가
  없어지므로 크기에 상한을 두고 최대화 버튼을 없앴습니다.
- **지속 시간은 START부터 셉니다** - 세션 도중에 필드를 바꿔도 아무 일도 일어나지 않습니다(트래픽 필터와
  같습니다). 제한에 도달하면 프로그램은 그냥 STOP하고 결과를 화면에 남겨 둡니다.
- **STOP은 지연 큐에서 기다리던 패킷을 버립니다** - 세션의 끝은 즉각적입니다. `latency`가 크면 일회성
  "공백"으로 보입니다. 버그가 아닙니다.
- **세션 도중의 실패는 항상 네트워크가 복원된 채로 끝납니다** - 캡처 스레드나 주입 스레드가 죽거나 10초
  동안 진행하지 못하면, 엔진은 아무도 닿을 수 없는 열린 핸들을 쥐고 있는 대신 스스로 STOP하고 드라이버를
  해제합니다(*fail-open*). 이것은 "사용자가 갑자기 인터넷을 쓸 수 없게 되는" 실제 경로였습니다. 이유는
  로그와 이벤트 로그에 기록됩니다. STOP 뒤에도 여전히 멈춰 있는 스레드는 기다리지 않고 남겨 두며, 다음
  START가 로그에 그렇다고 알려 줍니다.
- **프로그램을 닫으면 WinDivert 드라이버가 해제됩니다** - 세션마다가 아니라(세션 재시작은 즉각적이어야
  합니다) **종료할 때 한 번**입니다. 드라이버가 로드되어 있는 동안 커널은 exe 옆에 있는
  `WinDivert64.sys`를 열어 두며, 그러면 **비어 보여도 프로그램 디렉터리를 삭제할 수 없습니다**(Windows는
  열린 핸들이 있는 파일도 삭제할 수 있게 해 줍니다. 목록에서는 사라지지만 *삭제 보류* 상태로 남아
  디렉터리를 막습니다). 무언가 남았다면 재시작 없이 구하는 방법은 `BeanNetworkTester.exe --cleanup-driver`
  (또는 `sc stop WinDivert` + `sc delete WinDivert`)입니다. 종료할 때 프로그램은 자신이 로드한
  `WinDivert` 서비스만 건드리며, 이 프로그램의 다른 복사본이 쓰고 있는 동안에는 로드된 채로 둡니다.
  `--cleanup-driver`는 다른 프로그램이 설치하는 `WinDivert1.4`와 `WinDivert1.1`도 멈춥니다.
- **"Duration"과 "Traffic to modify"는 START할 때만 반영됩니다** - 그래서 세션 동안 둘 다 **잠깁니다**
  (아무것도 하지 않는 편집 가능한 필드는 회색으로 비활성화된 필드보다 나쁩니다).

## Bean Network Tester를 다룬 글

- [How to Test Applications Under Poor Network Conditions with Bean Network Tester](https://www.softwaretestingmagazine.com/knowledge/how-to-test-applications-under-poor-network-conditions-with-bean-network-tester/) - Software Testing Magazine (영어)
- [Symulacja niekorzystnych warunków sieciowych podczas testowania aplikacji z Bean Network Tester](https://testerzy.pl/baza-wiedzy/narzedzia/symulacja-niekorzystnych-warunkow-sieciowych-podczas-testowania-aplikacji-z-bean-network-tester) - testerzy.pl (폴란드어)

## 기여하기

기여를 환영합니다. [CONTRIBUTING.md](CONTRIBUTING.md)에 테스트를 설정하는 방법과 프로젝트가 따르는 규약이
설명되어 있습니다. [행동 강령](CODE_OF_CONDUCT.md)도 읽어 주세요. 버그 보고와 기능 요청은 이슈
템플릿을 통해 받고, 보안 문제는 [보안 정책](SECURITY.md)에 따라 비공개로 처리합니다.

## 프로젝트 후원

이 프로젝트는 **DonislawDev**가 개발하며 무료입니다. 도구가 시간을 아껴 주었고 더 많은 기능이 나오기를
바란다면 개발을 **자발적으로** 후원할 수 있습니다:

**https://donislawdev.com/support/**

후원은 전적으로 선택 사항이며 모든 기능은 후원 없이도 동작합니다. 프로그램에서는 **Donate** 버튼(창
헤더와 About 창)이 그곳으로 연결됩니다. 그 옆의 **GitHub** 버튼은 이 프로젝트의 페이지를 엽니다.

## 작성자

**DonislawDev** - https://donislawdev.com/

Bean Network Tester는 AI의 도움을 받은 워크플로로 만들어졌습니다.

## 라이선스

Bean Network Tester는 **GNU General Public License, version 3 (GPLv3)**에 따라 배포되는 **무료 오픈 소스
소프트웨어**입니다. [LICENSE](LICENSE) 파일을 참고하세요.

요약하면, 어떤 목적(개인용이든 상업용이든)으로든 자유롭게 사용할 수 있고, 동작 방식을 연구하고 바꿀 수
있으며, 수정본을 포함해 사본을 재배포할 수 있습니다. 단, 프로그램을 같은 GPLv3 조건으로 넘기고 해당하는
소스를 제공해야 합니다. 프로그램은 "있는 그대로" 제공되며, 보증은 없고 작성자는 책임을 지지 않습니다.
작성자는 **DonislawDev**입니다.

### 상표와 프리셋에 쓰인 수치

Ookla, Speedtest, Starlink, HughesNet, Viasat는 각 소유자의 상표입니다. 이 프로젝트에서 그 이름을 쓰는
이유는 오직 하나, 프리셋의 숫자가 **누구의 공개된 측정**에서 나왔는지 밝히기 위해서입니다. Bean Network
Tester는 그들 중 누구와도 제휴, 승인, 후원 관계가 없으며, 그들의 데이터는 여기서 재배포되지 않습니다.
기술 문서가 흔히 하듯 출처를 밝힌 개별 수치만 인용합니다.

### 만든 결과물은 여러분의 것입니다

**GPL은 프로그램에 적용되며 여러분의 산출물에는 적용되지 않습니다.** 직접 작성한 시나리오 파일, 저장한
프로필과 설정 파일, 재현 보고서, 내보낸 CSV, 로그 파일, 스크린샷은 여러분 자신의 작업물입니다. Bean
Network Tester를 사용한다고 해서 그것들이 GPL의 적용을 받게 되지 않으며, 무언가를 공개해야 할 의무도
생기지 않습니다. 비공개로 두든, 비공개 소스 제품에 포함해 배포하든, 판매하든 여러분의 자유입니다.

구분해야 할 것이 하나 있습니다. 프로그램 **과 함께** `scenarios/` 디렉터리에 들어 있는 예시 시나리오는
프로젝트의 일부이며 나머지와 마찬가지로 GPLv3입니다. 직접 작성한 시나리오는 그중 하나에서 출발해 숫자만
바꾼 것이라도 해당하지 않습니다.

### 테스트용 패키지: MPL-2.0

테스트용 `beannetworktester` 패키지(pip와 npm, 테스트에서 import하는 부분으로, 이 저장소의
`python/beannetworktester`와 `npm/beannetworktester`)의 코드는 GPL이 아니라 Mozilla Public License
2.0(MPL-2.0)을 따릅니다. 비공개 소스 프로젝트를 포함해 어떤 프로젝트의 테스트에서도 사용할 수 있으며,
테스트는 여러분의 것으로 남습니다. 이 파일 중 하나를 수정해 배포하면 그 파일은 MPL-2.0으로 남습니다.
패키지에 들어 있는 프로그램은 다른 곳과 같은 GPLv3 프로그램이며, 별도의 프로그램으로 실행됩니다.

## 서드파티 구성 요소

프로그램은 다른 저자들이 각자의 라이선스로 배포하는 라이브러리를 사용합니다. 그중에는 **LGPLv3**의
**[WinDivert](https://www.reqrypt.org/windivert.html)**와
**[PyDivert](https://github.com/ffalcinelli/pydivert)**, **[psutil](https://github.com/giampaolo/psutil)**(BSD),
**[CPython](https://www.python.org/)**(PSF), **[Tcl/Tk](https://www.tcl-lang.org/)**,
**[OpenSSL](https://www.openssl.org/)**(Apache 2.0, Windows zip에 포함되며 NAT and STUN 도구의 TLS에 쓰입니다.
Linux 패키지는 시스템의 것을 씁니다), 그리고 **[PyInstaller](https://pyinstaller.org/)** 부트로더가 있습니다. 전체 목록, 버전, 소스 주소는
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)에 있고, 라이선스 전문은 `licenses/` 디렉터리에
있습니다. 프로그램 안에서는 `--license`(CLI) 또는 인터페이스의 **About** 버튼으로 볼 수 있습니다.

LGPL 라이브러리는 인터페이스가 호환되는 자신의 버전으로 교체할 수 있으며, 둘은 교체 방식이 다릅니다.
**WinDivert**는 실행 시점에 디스크에서 로드되는 DLL과 드라이버이므로 `_internal\pydivert\windivert_dll\`의
파일을 바꾸면 됩니다. 프로그램이 단일 파일이 아니라 **onedir**로 빌드되는 이유가 이것입니다. **PyDivert**는
순수 Python이며 .exe에 컴파일되어 들어가므로, 내 버전에 맞춰 프로그램을 다시 빌드하거나 소스에서
실행해서 교체합니다. 수정한 사본을 .exe 옆에 두는 것은 동작하지 않으며,
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md)는 직접 알아내게 두지 않고 그 사실을 밝힙니다. GPLv3는
이 구성 요소들의 라이선스와 호환되며, 프로젝트의 라이선스에는 그로부터 생기는 권리를 제한하는 것이
없습니다.

## 개인정보 보호: 텔레메트리 없음

Bean Network Tester는 **스스로는 아무것도 보내지 않습니다**. 텔레메트리도, 업데이트 확인도, 외부 서비스도 없습니다. 도구는 여러분의 컴퓨터에서 네트워크 트래픽을 캡처하며, 그 데이터는
컴퓨터를 **절대 떠나지 않습니다**. 밖으로 나가는 것은 사용자가 요청할 때의 다섯 가지뿐입니다. 하나는 사용자가 해당 버튼을 직접 클릭할 때 브라우저에서 여는 페이지(후원 페이지 또는 GitHub의
프로젝트 페이지)이고, 둘째는 Tools 탭의 **Ping** 도구가 보내는 에코 요청으로, 입력한 주소로만 Ping부터 Stop까지 보냅니다. 셋째는 같은 탭의 **NAT and STUN** 도구로,
Check를 누르면 입력한 두 서버에 몇 가지 요청을, 이 네트워크 자신의 공인 주소로 작은 테스트 패킷을 보냅니다. 넷째는 같은 탭의 **Port scan** 도구로, 선택한 각 포트에 TCP 연결 하나
또는 UDP 데이터그램 하나를(응답이 없어 다시 묻는 포트에는 하나 더) 입력한 주소로 Scan부터 끝 또는 Stop까지 보냅니다. 주소 대신 이름을 입력하면 다른 모든 프로그램과 마찬가지로
Windows가 먼저 그 이름을 조회합니다. 다섯째는 AI 어시스턴트 앱으로, 앱을 추가하고 **Settings > AI assistants**에서
**Allow AI assistants to read and plan**을 켠 경우입니다. Bean Network Tester가 그 앱에 알려 주는 내용(테스트 결과, 프로그램 이름, 주소)은 그 앱이
쓰는 AI 서비스로 갑니다. 두 번째 스위치도 켜면 앱이 요청한 네트워크 검사는 앱이 지정한 곳으로 갑니다. NAT and STUN은 찾아낸 공인 주소를 넘기지 않습니다. 자세한 내용은
[AI 어시스턴트 (MCP)](#ai-어시스턴트-mcp)를 보세요.

## SmartScreen과 백신 프로그램에 대한 안내

**0.5.0부터 .exe는 서명됩니다.** 개인 키가 관리자의 책상을 떠나지 않는 하드웨어 카드에 있는 인증서로
서명하므로, Windows가 "알 수 없는 게시자"라고 하는 대신 게시자를 표시합니다. 이것이 무엇을 해 주고
무엇을 해 주지 않는지 알아 두세요. 새 인증서에는 아직 SmartScreen 평판이 없으므로 한동안 경고가 나타날 수
있고, 일부 백신 도구는 관리자 권한을 요청하고 네트워크 드라이버를 로드하는 프로그램에 대해 여전히 오탐을
낼 수 있습니다. 달라지는 것은 경고에 이제 누가 서명했는지가 표시된다는 점입니다. **WinDivert 드라이버
자체는 작성자가 디지털 서명했습니다**. 릴리스의 SHA-256 체크섬(`SHA256SUMS.txt`)을 비교하여 파일이 변경
없이 도착했는지 확인할 수도 있습니다.

**변경되지 않았다는 것만이 아니라 다운로드에 무엇이 들어 있는지도 확인할 수 있습니다.** 모든 릴리스
아카이브에는 그 안에 있는 모든 것을 나열한 서명된 증명서가 함께 있으며, 이 저장소 자체의 워크플로가
내려받은 바로 그 바이트에 대해 만든 것입니다:

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip -R donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

체크섬은 파일이 릴리스 페이지가 말하는 것과 일치한다는 것을 증명합니다. 이것은 그 옆의 자재 명세서가
바로 그 바이트를 설명한다는 것, 그리고 그 증명서가 파일을 건네준 사람이 아니라 이 저장소의 워크플로가
만든 것이라는 것을 증명합니다.

`--predicate-type`은 생략할 수 없습니다. 이것이 없으면 `gh`는 빌드 출처 증명서를 찾아 `HTTP 404`로
답합니다. 내려받는 아카이브는 러너에서 빌드된 것이 아니라 **관리자의 컴퓨터에서 서명된** 것이고, 서명 키가
어떤 러너도 닿을 수 없는 카드에 있기 때문입니다. 출처는 워크플로 안에서 서명되지 않은 빌드에 대해
증명됩니다. 릴리스와 함께 제공되는 것은 서명된 파일에 대한 자재 명세서입니다.

이 명령은 GitHub에 어떤 증명서가 존재하는지 묻습니다. 증거는 **파일로도** 제공됩니다.
`BeanNetworkTester-vX.Y.Z.sigstore.json`이며, 아카이브와 함께 전달된 증거로 아카이브를 확인할 수
있습니다:

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip --bundle BeanNetworkTester-v0.5.0.sigstore.json --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

추가 플래그 두 개가 모두 필요하며 어느 것도 장식이 아닙니다. `--repo`는 서명 신원이 일치해야 하는 저장소를
지정합니다. `--predicate-type`이 있는 이유는 이 번들이 **SBOM** 증명서이기 때문이며, 달리 말하지 않으면
`gh`는 빌드 출처 증명서를 찾습니다. 이것이 없으면 "no attestations found with predicate type"이
나오는데, 도구가 고장 난 것이 아니라 정확한 것입니다. 파일이 올바르면 아무것도 출력하지 않고 0으로
종료합니다. 한 바이트만 바꾸면 1로 종료합니다.

세 가지 증명이 있으며 서로 다른 질문에 답한다는 것을 알아 두면 좋습니다. **서명**은 누가 그 파일을
보증하는지 알려 줍니다. **위의 번들**은 이 정확한 아카이브를 자재 명세서에 묶으며, 서명한 뒤에 내려받은
바이트에 대해 만들어집니다. **빌드 출처**는 그 뒤에 서명된 빌드를 어떤 커밋과 어떤 워크플로가
만들었는지 알려 줍니다. 서명이 바이트를 바꾸므로 반드시 서명되지 않은 빌드를 설명하며, 다운로드에 들어
있지 않고 이 저장소의 증명서 저장소에 있습니다.

### 다운로드에 들어 있는 것과 확인하는 방법

모든 릴리스에는 **SBOM**이 함께 있습니다. 빌드에 들어 있는 모든 서드파티 구성 요소를 버전, 라이선스,
소스 위치와 함께 표준 SPDX 형식으로 나열한 목록입니다. `BeanNetworkTester.exe --license`가 출력하는 것과
같은 목록을 도구가 읽을 수 있는 형태로 담은 것입니다.

SBOM은 그것이 설명하는 **아카이브에 대해 서명되므로** 둘을 분리할 수 없습니다:

```bash
gh attestation verify BeanNetworkTester-vX.Y.Z-windows-x64.zip --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

체크섬은 파일이 변경 없이 도착했다는 것을 알려 줍니다. 증명서는 *이* 자재 명세서가 *이* 아카이브에
속하며 그 증명서를 이 저장소의 릴리스 워크플로가 만들었다는 것을 알려 줍니다. `--predicate-type`을
빼면 `gh`는 대신 빌드 출처 증명서를 찾고 `HTTP 404`로 답합니다.
