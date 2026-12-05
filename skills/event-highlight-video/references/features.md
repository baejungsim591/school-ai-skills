# event-highlight-video 추가 기능 모음

SKILL.md의 기본 흐름에 더해 쓸 수 있는 효과와 모드다. 실측 시간은 RTX 3070 Ti 8GB, 1080p 기준.

## 전환 효과 (gl_trans.py)

gl-transitions(MIT)의 GLSL 전환을 numpy/OpenCV로 옮겼다.

| 이름 | 모습 | 어울리는 구간 |
|---|---|---|
| `heart` / `circleopen` | 하트·원형으로 열림 | 감동·편지 |
| `dreamyzoom` | 하얗게 번지며 회전 줌 | 회상·감동 |
| `crosszoom` / `directionalwarp` | 모션블러 휙 / 대각 접힘 | 운동·모험 |
| `glitch` / `squareswire` | RGB 어긋남 / 격자 사각형 | 파티·장기자랑 |
| `pixelize` | 모자이크 | 게임·코딩 |
| `ripple` / `wind` | 물결 / 가로 바람 결 | 물놀이 |
| `windowslice` / `radial` | 세로 창살 / 시계 방향 원 쓸기 | 아무 데나 |

- 장면 하나: `captions`의 `"trans": "heart"`. 구간 전체: `"trans_by_chapter": {"챕터 제목": ["crosszoom", "glitch"]}`(돌아가며 사용). 챕터가 없으면 `"trans_default": [...]`, 둘 다 없으면 디졸브.
- 한 영상에 다 쓰지 말고 챕터마다 2~3개만. crosszoom·glitch는 전환 한 번에 렌더가 6~10초 더 걸린다.

## 모션 그래픽 (motion_gfx.py)

iart-ai 모션 스킬(MIT)의 규칙(등장 easeOutExpo 0.4~0.6초, 줄 80ms·단어 50ms·글자 30ms 간격, 화면 가장자리 6% 안쪽)을 따른다.

- 키네틱 제목: `"kinetic": "오늘은\n*물놀이* 하는 날!"` 또는 `{"text", "mode": "mask|blur|wipe|chars|pop", "pos": "top|center|bottom" 또는 [x,y], "size": 110}`. mask=아래에서 쑥(깔끔), blur=흐릿→선명(감성), wipe=왼→오, chars=글자마다(귀여움), pop=단어마다 톡(예능).
- 하단 이름 자막: `"lower": ["장소", "설명"]` 또는 `{"title", "sub", "color", "side"}`. **장소·활동 이름에만 쓰고 사람 이름은 넣지 않는다.**
- 가운데 큰 글씨는 얼굴을 가릴 수 있으니 사진을 보고 `pos`를 정한다.

## 똑똑한 편집 (smart_edit.py)

- `"spot": "auto"` 얼굴 자동 돋보기(사진당 약 20ms). 화면 높이 6% 미만의 작은 얼굴은 무시한다.
- 영상 `"start": "auto"` 또는 전체 `"auto_moment": true` → 선명도·적당한 움직임·얼굴 수로 가장 좋은 구간을 고른다.
- 흔들림 보정 `"stab": true` / `"auto"`(흔들림이 클 때만) / 전체 `"stabilize": "auto"`. ffmpeg vid.stab 사용.
- 색감 LUT `"look": "warm_film"`(전체) / `"look_by_chapter"` / 장면별 `"look"`, 세기 `"look_strength": 0.85`. 기본 6종: warm_film(회상·가족), teal_orange(모험·풍경), soft_pastel(유치원·봄), mono_film(옛날·엔딩), vivid_pop(운동회·물놀이), cool_morning(아침·바다). 다른 .cube 파일도 된다. `grade: "film"`과 함께 쓰지 않는다(색이 두 번 바뀜).

## 고급 편집 (pro_edit.py)

- **얼굴 모자이크(학생 개인정보)**: `"privacy": {"mode": "small", "min_face": 0.12}`(작은 얼굴 = 지나가는 사람·다른 반 학생을 가림) / `"all"`. 장면 하나만: `"blur": [1, 2]`(`--faces` 미리보기의 얼굴 번호) 또는 `"all"`.
  - ⛔ `except` 모드(등록한 얼굴만 남기기)는 **쓰지 않는다.** 실측에서 등록한 사람의 옆얼굴·선글라스·다른 조명 얼굴을 자주 못 알아보고 가렸고, 닮은 형제는 등록하지 않았는데도 남겼다. 공개 영상은 `all`/`small` + 장면별 `blur`를 쓰고 **렌더 후 1~2초 간격 격자 이미지로 모든 장면을 직접 본다.**
- 비슷한 사진: `--dups`(묶음 미리보기), 자동 선별에서는 `"dedup": true`(기준 `"dedup_threshold": 10`).
- 사람 오려내기(사진): `"pop_out": true`. 큰 글씨를 사람 뒤로: kinetic에 `"behind": true`.
- 슬로모션(영상): `"slowmo": 2` 또는 `4`. RIFE가 없으면 ffmpeg 보간으로 자동 대체.
- 노래방 자막: `python transcribe.py --words 파일명` → `_speech.json`. 깨끗한 문장만 `subs`로 옮기고 `"karaoke": true`. **받아쓰기 결과는 자동으로 넣지 않는다**(장난말·잘못 들은 말이 섞임).
- 침묵 잘라내기: 긴 말 영상에 `"trim_silence": true`(auto-editor).

## 마무리

- 음량: 자동으로 -14 LUFS(유튜브·인스타 기준). 끄려면 `"loudness": null`.
- 말소리 잡음 줄이기: `"speech": true` 영상은 자동 적용. 끄려면 `"denoise": false`.
- 세로판을 처음부터 렌더: `"size": [1080, 1920]`. 사진은 얼굴 중심으로 9:16 자르기, 넓게 퍼진 단체사진은 `"frame": "wide"`. 자막은 쇼츠 하단 UI를 피해 화면 80% 높이 위로.
- 완성본 → 세로: `python vertical.py 완성본.mp4 [--mode track|fit]`. 큰 글씨를 많이 쓴 영상은 fit.
- 글자가 화면보다 넓으면 자동으로 줄인다. 시네마틱 레터박스 `"letterbox": 2.35`.

## 배경음악

- `compose.py`(FluidSynth 필요): `"music": "compose.py"`, `"music_genre"`, `"music_by_chapter": {"챕터 제목": "장르"}`, `"music_seed"`. 장르 9종: pop_rock, edm, gugak(5음계 국악 퓨전 느낌), funky, piano_ballad, acoustic_folk, lofi, chiptune, ukulele_pop. 120BPM 고정. 단독 시험: `python compose.py 30 시험.wav --genre gugak [--keep-mid]`.
- `ai_music.py`(선택): ACE-Step 1.5(MIT)를 따로 설치하고 환경변수 `ACE_STEP_DIR`(기본 `~/ace-step-1.5`)로 위치를 알려 준다. 첫 실행 때 모델 약 8GB, 8GB 그래픽카드면 CPU 오프로드 필요. 템포가 요청과 조금 다를 수 있어 박자가 중요하면 compose.py. AI 곡은 기존 곡과 우연히 비슷할 수 있으니 공개 전 들어 본다.
- 직접 받은 곡: `python bgm_fit.py 곡.mp3 --name song1 --nomix` → 템포를 재서 120BPM에 맞게 살짝 늘이고 첫 박을 0초에 맞춘 `bgm/song1.wav`. cfg `"music_file"`로 지정. 곡 구간 재배치는 `arrange_bgm.py`.

## Lottie 움직이는 스티커 (lottie_fx.py)

- `"lottie": "party"` / `["party", "fire"]` / `{"name": "heart", "pos": [0.25, 0.3], "size": 300, "loop": true}`.
- 이름: party, confetti, balloon, laugh, heart, clap, thumbs, fire, sparkle, star_struck, cry, wow, cool, rocket, trophy, muscle, sun, rainbow, cake, camera, music, smile, thinking, sleep, yum, hug, wave, victory, check, bulb 등(구글 Noto 애니메이션 이모지, CC BY 4.0).
- 한 장면에 2개까지. 얼굴을 가리지 않게 `pos`를 정한다.

## 스타일 모드

- **여행 브이로그**: `grade: "film"`, `caption_style: "vlog"`(작은 흰 자막), `music: "gen_music_tropical.py"`. `place: ["영문 장소명", "설명"]` 장소 카드, `doodle: [["plane|palm|sun|heart|star|arrow...", x, y, 크기]]` 낙서, `laugh: true` 화면 가득 ㅋㅋㅋ.
- **둥근 액자·상자 카드**: `"rframe": true` 노란 둥근 액자 + 흐린 배경, `"rframe_badge": ["10월","13"]` 달력 배지, `"card_style": "box"`, `"opening_style": "drop"`(사진이 툭툭 쌓이는 오프닝) 또는 `"none"`.
- **템플릿풍 효과(직접 구현)**: `"search_intro": "검색어"` 검색창 타이핑, `"flip_board"` 공항 출발 게시판, `"callout"` 콜아웃, `"scramble"` 글자 해독, `"polaroid"` 플래시→폴라로이드.
- **레이스 중계**: `"opening_style": "countdown"`(신호등 3·2·1·GO), `"card_style": "race"`(STAGE 카드), `"caption_style": "sport"`, `"hud"`(LIVE·촬영 시각 시계·코스 진행 막대), 장면 `"cp"`, `"speed": true`, `"finish": "FINISH!"`. 시계·거리는 실제 값만 쓰고 속도·km를 지어내지 않는다. 썸네일은 `race_thumb.py`.
- 하루 행사: `"no_day_card": true`. 릴스용 짧은 렌더: `"no_credits": true`.
- 한 행사로 여러 편을 만들면 편마다 스타일을 나눈다(전체=시네마틱, 1일차=예능, 2일차=다큐, 3일차=필름 브이로그 등).

## 영상 위주 자료

- 액션캠 영상이 수십 GB면 zip에서 바로 읽기가 느리다 → 영상마다 꺼내 1080p 사본을 만들어 쓴다.
- 카메라가 여러 대면 카메라마다 파일 번호가 겹치므로 카메라도 함께 지정한다(JPG는 EXIF SerialNumber로 구분).
- 동시 렌더: `python run_job.py cfg_a.json cfg_b.json` → 작업마다 `_w/<이름>/`에 따로 렌더.

## 캡컷·파이널컷용 재료

- 자막 .srt는 기본으로 완성본 옆에 생긴다(끄려면 `"export_srt": false`). 캡컷에서 자막을 다시 얹을 거면 `--nosubs`로 자막을 굽지 않는다(안 그러면 두 겹).
- `--export-motion` → 효과마다 알파 채널 `.mov`(ProRes 4444) + 시작 시각 목록. `=all`이면 예능 자막도 투명 클립으로. 캡컷이 .mov 알파를 못 읽으면 `"motion_format": "webm"`. ProRes라 용량이 크다(4분 영상, 클립 95개에 약 1.3GB).

## 영상 피드백 페이지

- `feedback_server.py` + `feedback_page.html`을 작업 폴더에 복사해 `python feedback_server.py`로 연다(127.0.0.1에서만 열림).
- 영상을 보다가 멈추고 메모하면 작업 폴더 `피드백.json`의 `items`에 `{id, video, time, time_label, text, done, done_note, done_at}`로 쌓인다.
- "피드백 반영해줘"라고 하면 `done: false` 항목을 읽어 장면을 찾아 고치고 다시 렌더·확인한 뒤, 반영한 항목만 `done: true`와 `done_note`를 적는다. 파일은 통째로 덮어쓰지 말고 해당 항목만 바꿔 저장한다.
