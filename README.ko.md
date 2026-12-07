# bloodborne-mac-rt (한국어)

Bloodborne의 macOS 네이티브 포트인 [bloodborne-mac](https://github.com/bloodborne-native/bloodborne-mac)에
Apple Silicon의 Metal 레이 트레이싱을 붙이는 패치입니다.

![폐성 카인허스트에서 레이 트레이싱 끔/켬](docs/rt-off-on.jpg)

*폐성 카인허스트의 홀, 같은 카메라에서 레이 트레이싱 끔(왼쪽)과 켬(오른쪽). 켜면 창으로 들어온 달빛이 사냥꾼을
비추고, 공기 중에 빛줄기가 생기며, 바닥에 창살 그림자가 드리워집니다.*

**영상:** [Bloodborne Real-Time Ray Tracing + DLSS 5 Neural Rendering (Mac Studio M5 Max)](https://www.youtube.com/watch?v=sspk2KfWaSQ)
여러 장소에서 원본, 레이 트레이싱, 레이 트레이싱 + 뉴럴 렌더링을 비교합니다. 영상의 뉴럴 렌더링은
[MLX-DLSS](https://github.com/iamwavecut/MLX-DLSS)로 한 오프라인 후처리이며 이 패치에는 들어 있지 않습니다.

이 저장소에는 포트가 아니라 패치가 들어 있습니다. bloodborne-mac v0.10.3이 쓰는
[bloodborne-runtime](https://github.com/bloodborne-native/bloodborne-runtime)(커밋 `c61d264`)의
렌더러를 고치며, 패치한 runtime은 직접 빌드해서 씁니다. 설계는 Windows 포트용 Vulkan 레이 트레이싱인
[bloodborne-pc-path-tracing](https://github.com/Joaovitor404silva/bloodborne-pc-path-tracing)
(Joaovitor404silva)을 따랐고, 그 일부를 Metal로 옮겼습니다. 자세한 내용은 [README.md](README.md)를 보세요.

## 추가되는 것

M5 Max, 1080p에서 60 FPS를 유지합니다.

- 촛불·등불·가로등·불·화형대 같은 게임 자체 광원의 레이 트레이싱 소프트 섀도
- 달빛 그림자
- 한 번 튕긴 빛(GI)
- 젖은 돌·금속의 반사
- 달빛 줄기와 등불 주변의 안개
- 자동 노출

## 필요한 것

- Apple Silicon Mac, macOS 15 이상
  - M5 Max에서만 테스트했습니다.
  - 하드웨어 RT는 M3부터라서 M1/M2에서는 많이 느릴 수 있습니다.
- 본인이 덤프한 Bloodborne(CUSA03173) 1.09 업데이트
  - 준비 방법은 bloodborne-mac의
    [Game files](https://github.com/bloodborne-native/bloodborne-mac/blob/main/docs/guide/game-files.md) 문서를 보세요.
- 빌드 도구: Xcode 명령줄 도구와
  `brew install bash pkgconf glslang nasm cmake ninja spirv-tools clang-format`

## 빌드와 실행

```bash
git clone https://github.com/kairess/bloodborne-mac-rt.git && cd bloodborne-mac-rt
bash scripts/setup.sh                        # runtime 클론, 패치 적용, 빌드 (첫 빌드는 의존성까지 최대 1시간)
echo "ray_tracing=1" >> runtime/bbport.ini
BB_GAME_DIR=/path/to/CUSA03173 bash runtime/run.sh
```

- 세이브는 `runtime/user/`에 저장되어 앱과 따로 관리됩니다.
  - 앱 세이브를 쓰려면 `~/Library/Application Support/bloodborne_mac/user/savedata`를 복사해 오세요.
  - 백업을 먼저 해 두세요.
- 플레이 중 **F9**로 레이 트레이싱을 켜고 끌 수 있습니다.
- 게임 메뉴(**F1**)의 Graphics에 레이 트레이싱 스위치가 있습니다. 재시작 후 적용됩니다.
- `bbport.ini`에 `rt_<이름>=<값>`을 쓰면 세부 설정을 바꿀 수 있습니다. 설정 표는 README.md에 있습니다.

## 라이선스

GPL-2.0-or-later. 비공식 팬 프로젝트이며 Sony Interactive Entertainment, FromSoftware, Apple과
관계없습니다.
