---
name: event-highlight-video
description: 학교 캠프·현장체험학습·운동회·졸업식 같은 행사 사진과 영상(zip 또는 폴더)을 모아 예능 스타일 기념 하이라이트 영상(mp4)으로 만든다. 사진을 직접 보고 장면을 골라 짧고 재밌는 자막을 쓰고, 챕터 카드·말풍선 스티커·얼굴 돋보기·세로 사진 분할 화면·REC 프레임·글자 마스크 오프닝·크레딧, 박자에 맞춘 컷, 저작권 걱정 없는 직접 합성·작곡 배경음악, 세로 쇼츠판·썸네일·자막 .srt까지 만든다. "캠프 영상 만들어 줘", "사진으로 기념 영상", "행사 영상 편집", "체험학습 영상", "이 zip으로 영상", "레퍼런스처럼 영상 만들어"에 사용한다. Windows + Python + ffmpeg 기준.
---

# 행사 사진·영상 → 예능 스타일 하이라이트 영상

캠프·행사 사진 수백 장을 받아 편집 프로그램 없이 완성 영상을 만드는 워크플로다.
아래 기본값은 현직 교사가 실제 학교 행사 영상 여러 편을 만들며 고친 결과다. **처음부터 이 기본값으로 만든다.**

학교 영상이면 `school-video-rules`를 먼저 읽는다(학교 이름 표기, 초상권, 넘기기 전 점검표).

## 준비물 확인

- 사진·영상: zip(여러 개, 수 GB도 됨) 또는 폴더. zip은 **풀지 않고** 스크립트가 직접 읽는다(디스크 절약).
- 일정표(PDF 등): 날짜·활동 이름·챕터 구성에 쓴다. 없으면 사진 촬영 시각으로 판단한다.
- 레퍼런스 영상(선택): 있으면 먼저 분석한다(아래 "레퍼런스 분석").
- 사진 폴더 위치를 모르면 묻는다(다운로드·바탕화면부터 찾아본다).

## 작업 폴더 세팅

행사마다 작업 폴더(예: `영상작업\<행사명>`)를 만들어 zip을 넣고, 이 스킬의 `scripts/`를 **그 폴더로 복사**한다(스크립트는 자기 폴더를 작업 폴더로 쓴다).
`references/example_captions.json`을 `captions.json`으로 복사해 고쳐 쓰면 빠르다(가상의 1박 2일 체험학습 예시).

```
make_video.py        본체 (색인→선별→렌더→음악 믹스)
gen_music_hype.py    신나는 EDM·케이팝풍 BGM 합성(기본, 추가 설치 없음) — 드롭 지점에 정확히 빵
gen_music_upbeat.py  조금 차분한 댄스팝 / gen_music_tropical.py 트로피컬 (cfg "music"으로 선택)
compose.py           배경음악 작곡기(장르 9종, 챕터마다 장르 전환) — 추가 도구 FluidSynth 필요
ai_music.py          AI 작곡(ACE-Step 1.5, 선택) — 실패하면 compose.py로 대체
contact_sheets.py    전체 사진 썸네일 모음(파일명·시각·영상 길이·세로 표시)
transcribe.py        영상 속 말소리 받아쓰기(faster-whisper) → 자막용
verify_beats.py      컷이 박자에 맞는지 검사
gl_trans.py          gl-transitions(MIT) 전환 12종을 numpy로 옮긴 것 — make_video.py가 import
motion_gfx.py        키네틱 타이포·하단 이름 자막 — make_video.py가 import
smart_edit.py        얼굴 자동 돋보기·영상 명장면 자동 선택·흔들림 보정·색감 LUT — make_video.py가 import
pro_edit.py          얼굴 모자이크·비슷한 사진·사람 오려내기·슬로모션·노래방 자막·침묵 잘라내기
finish.py            음량 맞추기(-14 LUFS)·말소리 잡음 줄이기
vertical.py          완성본 → 세로 쇼츠·릴스(얼굴 따라가기)
thumbnail.py         유튜브 썸네일 후보(사람 오려내기 + 큰 제목) / race_thumb.py 레이스 스타일용
capcut_export.py     캡컷용 자막 .srt·투명 배경 모션 클립 내보내기
lottie_fx.py         Lottie 움직이는 스티커(Noto 애니메이션 이모지)
race_fx.py, scribble_fx.py, arrange_bgm.py, bgm_fit.py   레이스 중계 스타일·낙서 효과·받은 곡 재구성·템포 맞추기
run_job.py           렌더 여러 개 동시 실행
feedback_server.py + feedback_page.html   영상 보며 시각별 수정 메모 남기는 로컬 페이지
upload_youtube.py    유튜브 업로드(비공개·일부공개만)
models/              YuNet 얼굴 검출 모델(동봉) — SFace는 추가 도구
vendor/imagededup_nocy   imagededup 수정본(C++ 확장 없이 설치)
```

필요 패키지: numpy, opencv-python(4.8 이상), pillow, pillow-heif, imageio-ffmpeg, scipy.
기능별 선택 패키지: scenedetect(명장면), rembg(사람 오려내기, 첫 사용 때 모델 약 176MB를 받음), auto-editor(침묵 자르기), noisereduce(잡음), mido(작곡), rlottie-python(Lottie), faster-whisper(말소리 자막), imagededup(`pip install --no-deps --no-build-isolation vendor/imagededup_nocy`).

글꼴: 기본은 배달의민족 도현체(`BMDOHYEON_ttf.ttf`, 무료 글꼴 — 사용자 글꼴 폴더에 설치). 없으면 맑은 고딕 굵게로 대신한다. cfg `"font"`로 바꿀 수 있다.

## 추가 도구 (선택 — 용량이 커서 저장소에 넣지 않음)

없어도 기본 영상은 만들어진다. 쓰려면 아래 위치(스킬 폴더 기준 `tools/`, 또는 `~/.claude/skills/event-highlight-video/tools/`)에 둔다.

| 기능 | 받을 곳 | 둘 위치 | 없으면 |
|---|---|---|---|
| 작곡기 연주 | FluidSynth v2.6.1 `fluidsynth-v2.6.1-win10-x64-cpp11.zip` (github.com/FluidSynth/fluidsynth 릴리스, LGPL-2.1) | `tools/fluidsynth/fluidsynth-v2.6.1-win10-x64-cpp11/` | `gen_music_hype.py`로 자동 대체 |
| 작곡기 악기 소리 | MuseScore_General.sf3 (약 40MB, ftp.osuosl.org/pub/musescore/soundfont/MuseScore_General/, MIT) | `tools/soundfonts/MuseScore_General.sf3` | 위와 같음 |
| GPU 슬로모션 | rife-ncnn-vulkan 20221029 windows zip (github.com/nihui/rife-ncnn-vulkan 릴리스, MIT, 약 430MB — 안의 `rife-ncnn-vulkan.exe`, `vcomp140.dll`, `rife-v4.6/`만 있으면 됨) | `tools/rife/` | ffmpeg 보간으로 자동 대체 |
| 얼굴 대조(모자이크 except 모드) | face_recognition_sface_2021dec.onnx (약 39MB, github.com/opencv/opencv_zoo, Apache-2.0) | `scripts/models/` | except 모드만 못 씀(권장하지도 않음) |

색감 LUT 6종(`luts/*.cube`)은 처음 쓸 때 자동으로 만들어진다(`python smart_edit.py --make-luts`로 미리 만들어도 됨).
Lottie 이모지는 처음 쓸 때 구글 서버(fonts.gstatic.com)에서 받아 `lottie/`에 저장한다.

## 전체 흐름

1. `captions.json`에 기본 정보(title, subtitle, days, day_topics, credits) 작성 → `python make_video.py --plan`으로 색인(`index.json`) 생성.
2. `python make_video.py --dups` → `_dups/`에 날짜별 비슷한 사진 묶음(묶음마다 한 장만 고르면 됨). `python contact_sheets.py` → `_sheet_MM-DD_N.jpg`를 **전부 직접 본다.** 무엇이 찍혔는지 알아야 자막을 쓴다.
3. 장면 선별 + 자막 작성 → `captions.json`의 `only`, `captions`, `chapters` 채우기.
4. 돋보기: `python make_video.py --faces` → `_faces/*.jpg`에 얼굴 번호가 그려진다. 쓸 사진에 `"spot": "auto"`(가장 큰 얼굴) / `"auto2"`(두 번째)를 넣고 `--spots`로 확인. 얼굴이 작거나 못 찾으면 좌표 `[x중심, y중심, r]`(화면 비율)로 직접 지정.
5. 하루치 시험 렌더 `--day YYYY-MM-DD --nomusic` → 프레임 몇 장 뽑아 보고 수정.
6. 전체 렌더(3~4분 영상이 약 10분 — 백그라운드로 돌린다).
7. 검증(아래) 후 `<행사명>_영상.mp4`로 이름 바꿔 전달. 이전 버전은 `_이전버전`으로 남긴다.
8. 올릴 곳에 맞춰: `python vertical.py <행사명>_영상.mp4` → 세로판, `python thumbnail.py` → 썸네일 후보(사용자가 고름).

## 기본 스타일 (교사 피드백으로 확정된 값)

- **줌**: 모든 사진 한 방향 천천히 줌인, 일정 속도. 줌인·아웃 번갈기와 가감속은 금지("줌이 두 번 된다"는 불만이 있었음).
- **전환**: 0.5초 디졸브 기본, 챕터 카드는 세로 블라인드(strips), 오프닝은 플래시. 이전 화면으로 되돌아가는 반복 금지.
- **자막**: 사진을 직접 보고 장면에 맞게 짧고 재밌게(예능 톤). `*강조어*`는 노란색. 다음 자막까지 끊김 없이 유지, 길면 두 줄.
- **효과는 확실히, 그러나 골고루**: 스티커·이름표·큰 글씨·돋보기를 섞되 매 장면에 다 넣지 않는다(사진 2~3장에 하나 정도).
- **돋보기 안에는 얼굴 전체(머리~턱)**가 들어와야 한다. 좌표는 추측하지 말고 `--spots --grid`의 실제 프레임에서 잰다.
- **세로 사진**: 버리지 말고 2~3장씩 `["a","b","c"]` 분할 화면으로. 흐린 셀카는 뺀다.
- **음악**: 신나는 곡 120BPM. 사진 2초 = 1마디라 컷이 박자에 딱 맞는다. DAY 카드와 마지막 단체사진(`"drop": true`)에서 빌드업→드롭.
- **영상 클립 소리**: 원본 소리를 살리고 음악은 줄인다(덕킹). 말(편지 낭독·인터뷰)은 `speech: true`로 음악을 더 줄이고 자막을 단다.
- **빼는 것**: 점심·회의 등 아이들이 없는 시간, 비슷한 장면 연속, 영상 바로 뒤 같은 장면 사진.
- **크레딧**: 개인 이름을 넣지 않는다(단체명·학년만) — 학생 개인정보 보호.
- 시간표와 실제 사진이 다를 수 있으니 **사진 기준**으로 챕터를 잡는다(`manual_chapters: true` + `chapters`).
- **매번 다르게**: 같은 BGM·효과 세트를 반복하면 "다 똑같다"는 말을 듣는다. 챕터마다 음악 장르(`music_by_chapter`)·전환(`trans_by_chapter`)·글자 등장 방식(kinetic `mode`)·색감(`look_by_chapter`)을 바꾸고, 시작 전에 이번 영상의 음악·편집 컨셉을 한두 줄로 알린다.

## captions.json 핵심 필드

| 필드 | 뜻 |
|---|---|
| `src_dir` | zip·사진 폴더(기본: 스크립트 폴더) |
| `days`, `day_topics` | 날짜 목록, DAY 카드 설명 |
| `intro` | `{"word": "GO GO", "photo": "단체사진"}` 글자 마스크 오프닝 |
| `collage` | 오프닝 콜라주 12장 |
| `only` | 날짜별 순서대로 쓸 파일(문자열) 또는 세로 분할(리스트) |
| `chapters` | `{"파일명": ["챕터 제목", "설명"]}` 그 장면 앞에 NEXT 카드 |
| `captions` | 파일별 효과(아래). 분할 화면은 첫 파일 이름으로 |
| `card_bg` | `{"날짜": "파일", "ending": "파일"}` 카드 배경 |
| `credit_photos`, `credits`, `ending`, `ending_sub` | 엔딩·크레딧 |
| `bpm`(120), `music` | 음악 생성기(기본 gen_music_hype.py) 또는 `music_file`(직접 준비한 곡) |

`captions` 항목: `text`(자막, `*강조*`), `style`(default/cute/mint/sky/yellow), `fx`(말풍선 스티커 "ㅋㅋㅋ"), `label`(왼쪽 위 이름표: 장소·활동), `big`(가운데 큰 글씨 "출발!!!"), `spot`(돋보기), `frame`(흰 액자), `sec`(길이), `start`(영상 시작 초 또는 `"auto"`), `parts`+`subs`+`speech`(긴 말 영상 구간·자막, 시각은 원본 기준), `rec`(false면 REC 프레임 끔), `trans`(전환 이름), `drop`(음악 드롭).

더 많은 효과(키네틱 타이포, 하단 이름 자막, 색감 LUT, 얼굴 모자이크, 슬로모션, 노래방 자막, Lottie, 레이스 중계 스타일, 브이로그 모드 등)는 `references/features.md`에 있다.

## 스크립트 옵션

- `--plan` 색인·선별만 / `--spots [--grid]` 돋보기 확인 이미지
- `--day YYYY-MM-DD --nomusic` 하루치 빠른 확인 / `--quick`
- `--remix` 화면은 그대로 두고 음악·효과음만 다시 섞기(1분 안쪽) — 음악만 바꿀 때
- `--nosubs` 자막을 굽지 않음(캡컷에서 .srt로 다시 얹을 때) / `--export-motion[=all]` 투명 배경 효과 클립
- `only`에 `"파일명#2"`처럼 쓰면 같은 영상의 다른 구간을 한 번 더 쓴다(`captions`도 `"파일명#2"` 키로).

## 레퍼런스 분석 (영상을 받았을 때)

1. ffmpeg `select='gt(scene,0.28)',showinfo`로 컷 수·평균 컷 길이를 잰다.
2. `fps=1/3,drawtext(시각),tile=5x5`로 시각 표시 격자 이미지를 만들어 **직접 본다**. 특징적인 순간만 고해상도로 몇 장 더.
3. 자막 글꼴·색·위치, 스티커·이름표, 전환, 화면 프레임(REC·액자), 오프닝·엔딩 구성을 정리해 사용자에게 짧게 보고한 뒤 반영한다. 없는 효과는 `make_video.py`에 추가 구현한다.
4. 브랜드 로고·UI(방송사·OTT 화면 등)를 그대로 흉내 내지 말고 일반적인 형태로 바꾼다. 저작권 있는 가요는 쓰지 않고 비슷한 분위기로 합성한다.

## 흔한 함정

- **작업 폴더 이름이 한글**이면 OpenCV가 모델 파일(.onnx)을 못 연다 → 스크립트가 모델을 `%TEMP%\ehv_models`(영문 경로)에 복사해 쓰도록 고쳐 두었다. 새 도구를 붙일 때도 한글 경로에서 한 번 시험한다.
- zip 속 한글 폴더 이름이 깨짐(CP949) → 스크립트가 복원해 `8월13일` 같은 폴더 날짜를 읽는다.
- 일부 MOV의 촬영 시각이 몇 시간 틀림 → 격자 이미지 내용으로 판단해 `only` 순서로 바로잡는다. 시계가 2000년으로 된 카메라는 다른 카메라의 같은 장면 시각과 비교해 보정한다.
- 파일 이름에 `(1)`이 붙은 중복 → 색인에서 빠지지만 `only`에는 실제 파일 이름을 쓴다(`--plan`이 "없음:"을 출력하면 오타).
- 카드·클립 길이는 0.5초(한 박) 단위여야 컷이 박자에 맞는다(스크립트가 반올림).
- 완성본은 100MB가 넘기 쉽다. 메신저로 보내기 어려우니 파일 위치를 알려 준다.
- 클라우드 동기화 폴더(아이클라우드 등)는 C드라이브를 가득 채울 수 있다 → 렌더 전 여유 공간을 확인한다.

## 검증 (보내기 전에 반드시)

- `python verify_beats.py` → 박자 어긋남 0 확인. `_audio_plan.json`의 드롭 전후 음량이 크게 뛰는지 확인.
- 효과 순간(`_timeline.json`의 fx 시작 + 0.7초)과 오프닝·챕터·말 자막·엔딩 프레임을 뽑아 **직접 본다**: 돋보기에 얼굴 전체가 들어왔는지, 스티커가 중요한 부분을 가리지 않는지, 큰 글씨가 화면 속 내용을 덮지 않는지.
- 사용자에게는 구성(DAY별 장면), 넣은 효과, **확인이 필요한 것**(학생 이름·모둠 이름·활동명, 초상권 동의)을 짧게 보고한다.

## 함께 주는 것

영상을 전달할 때 요청이 없어도 함께 만든다: 썸네일 후보(가로 1280×720 2~3장 + 쇼츠용 세로 1080×1920 2~3장), 유튜브 제목(가로용·쇼츠용), 설명란(챕터 타임스탬프), 해시태그, 자막 `.srt`.

## 유튜브 업로드 (선택, upload_youtube.py)

- 표준 라이브러리만 쓴다. **비공개(private)·일부공개(unlisted)로만 올리고 공개(public)는 스크립트가 거절한다.** 사람이 YouTube Studio에서 초상권 동의를 확인한 뒤 직접 공개로 바꾼다. 업로드도 사용자가 요청할 때만 실행한다.
- 미리보기: `python upload_youtube.py 영상.mp4 --thumb thumb.jpg --dry-run`
- 준비(한 번): Google Cloud 프로젝트 → YouTube Data API v3 사용 설정 → OAuth 동의 화면(외부, 테스트 사용자 = 채널 계정) → OAuth 클라이언트 ID(데스크톱 앱) JSON을 `%USERPROFILE%\.youtube_upload\client_secret.json`에 둔다(작업 폴더·채팅에 두지 말 것). 첫 실행 때 브라우저에서 허용하면 refresh 토큰만 같은 폴더에 저장된다.
- 처음에 403 access_denied가 나면 OAuth 동의 화면의 「테스트 사용자」에 채널 계정을 넣는다.

## 라이선스 메모

동봉·사용한 외부 코드와 모델: gl-transitions(MIT, `gl_trans_LICENSE.txt`), iart-ai 모션 규칙(MIT, `motion_gfx_LICENSE_iart.txt`), OpenCV Zoo YuNet·SFace(`models/*_LICENSE.txt`), imagededup(Apache-2.0, `vendor/imagededup_nocy/LICENSE`). Noto 애니메이션 이모지는 CC BY 4.0이라 쓰면 출처 표기가 필요하다(`"lottie_credit": true`면 크레딧에 자동으로 붙고, 아니면 유튜브 설명란에 적는다).
