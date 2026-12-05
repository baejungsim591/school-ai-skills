# 학교 업무용 Claude 스킬 모음 (school-ai-skills)

AI가 쓴 학교 문서를 **결재 전에 검증**하고, 회의 기록을 **조치 가능한 형태로 정리**하고, 학교 소식·보고서·수업 자료를 **빠르게 만드는** Claude 스킬 모음입니다.
대부분 코딩 없이 프롬프트(SKILL.md)만으로 동작하며(`elementary-math-worksheet`와 영상 스킬 2종은 파이썬 도구 포함), 현직 초등학교 교사가 실제 교무 업무에 쓰면서 다듬었습니다.

## 왜 만들었나

생성형 AI로 공문·계획서·보고서 초안을 빠르게 만들 수 있게 됐지만, 학교 문서는 **원자료에 없는 사실, 지어낸 규정 근거, 틀린 날짜**가 하나만 섞여도 문제가 됩니다.
이 저장소의 스킬은 "AI가 쓰고 → 다른 AI가 반대 입장에서 검증하고 → 근거를 추적하는" 흐름을 학교 상황에 맞게 정리한 것입니다.

## 수록 스킬

### 결재·회의 (검증 중심)
| 스킬 | 하는 일 | 이럴 때 |
|---|---|---|
| [school-draft-challenge](skills/school-draft-challenge/SKILL.md) | 초안을 "승인 거부" 입장에서 문장 단위로 원자료와 대조 | 결재 올리기 전 검토 |
| [school-evidence-trace](skills/school-evidence-trace/SKILL.md) | 핵심 주장마다 출처 파일·위치·원문 문장을 붙인 근거 추적표 작성 | 감사·결재 대비 근거 정리 |
| [school-minutes-actions](skills/school-minutes-actions/SKILL.md) | 회의 녹취·메모를 결정사항 조치대장·미결사항·다음 안건으로 정리 | 교무회의·부장회의 후 |

결재·회의 스킬은 이 순서로 쓰면 좋습니다.

```
회의 → school-minutes-actions → (AI로 문서 초안 작성)
     → school-draft-challenge (새 대화에서) → school-evidence-trace → 결재
```

### 학교 소식·보고서
| 스킬 | 하는 일 | 이럴 때 |
|---|---|---|
| [school-content-repurpose](skills/school-content-repurpose/SKILL.md) | 행사 하나를 가정통신문·홈페이지 기사·소식지·인스타·학부모 문자·신입생 홍보 글로 한 번에 | "가정통신문이랑 인스타 글 같이" |
| [excel-report-flow](skills/excel-report-flow/SKILL.md) | 엑셀 원본 → 정리·수식·피벗·차트·결론·한 장 보고서·발표·자동화 8단계 | 설문·예산·실적 표를 보고서로 |
| [youtube-channel-flow](skills/youtube-channel-flow/SKILL.md) | 학교·교사 채널 기획→제목→썸네일→대본→쇼츠→설명란→성과 분석 8단계 | 학교 유튜브 운영 |

### 수업 준비·도구
| 스킬 | 하는 일 | 이럴 때 |
|---|---|---|
| [ai-image-prompt-studio](skills/ai-image-prompt-studio/SKILL.md) | 이미지 생성 AI용 프롬프트 설계(스티커 시트·화풍 변환·수업용 포스터·카드뉴스 배경) | 수업 자료·학급 굿즈 이미지 |
| [app-build-flow](skills/app-build-flow/SKILL.md) | 학급·수업용 작은 웹 도구를 범위→화면→데이터→구현→테스트→출시→README 8단계로 | "학급용 간단한 앱 만들어 줘" |
| [elementary-math-worksheet](skills/elementary-math-worksheet/SKILL.md) | 교재 사진·단원으로 개념 설명서·수준별 시험지·모의고사를 A4 PDF로. 정답은 코드로 다시 계산(assert), 조사 자동 교정, 도형 그림 검산. [견본 PDF](skills/elementary-math-worksheet/output/견본_분수와넓이.pdf) | 단원평가·심화 문제 만들기 (Python·Chrome 필요) |
| [compact-first](skills/compact-first/SKILL.md) | 긴 대화를 이어서 할 때 본 작업 전에 현재 상태를 5줄로 정리·확인 | "아까 하던 거 이어서" |

### 학교 영상
| 스킬 | 하는 일 | 이럴 때 |
|---|---|---|
| [school-video-rules](skills/school-video-rules/SKILL.md) | 학교 영상 공통 규칙: 화면 방향, 학교 이름 표기 통일, 토큰을 아끼는 확인 방법(격자 이미지·소리 수치), 넘기기 전 점검표, 초상권 확인 | 어떤 학교 영상이든 먼저 |
| [event-highlight-video](skills/event-highlight-video/SKILL.md) | 행사 사진·영상 zip → 예능 스타일 하이라이트 영상. 자막·챕터 카드·스티커·얼굴 돋보기·분할 화면·박자 컷·합성 BGM·세로판·썸네일·.srt | 캠프·체험학습·운동회 기념 영상 (Windows·Python·ffmpeg 필요) |
| [moving-postcards-reel](skills/moving-postcards-reel/SKILL.md) | 자막을 줄이고 띠 콜라주·큰 제목·박자 격자 컷·필름 색감으로 보여 주는 시네마틱 릴스 | 감성 있는 15초~1분 릴스·쇼츠 (Python·ffmpeg 필요) |

## 사용 방법

### claude.ai (웹·앱)
1. 원하는 스킬 폴더(예: `skills/school-draft-challenge`)를 zip으로 압축합니다.
2. claude.ai 설정의 스킬(Skills) 메뉴에서 zip을 업로드합니다.
3. 대화에서 "결재 올리기 전 검토해줘"처럼 요청하면 스킬이 쓰입니다.

### Claude Code
`skills/` 아래 폴더를 `~/.claude/skills/`에 복사합니다.

### 스킬 기능이 없는 환경
`SKILL.md`의 본문을 그대로 복사해 프롬프트로 붙여 넣어도 동작합니다.

## 주의

- 스킬은 **원자료를 함께 넣어야** 제대로 검증합니다. 원자료 없이 돌리면 "대조 불가"로 안내합니다.
- 개인정보(학생 이름, 연락처 등)가 담긴 문서는 소속 기관의 생성형 AI 활용 지침을 먼저 확인하세요.
- 스킬 결과도 최종 판단은 사람이 합니다.
- 학생이 나오는 사진·영상·홍보 글은 초상권·개인정보 공개 동의를 먼저 확인하세요.

## 기여하기

새 스킬 제안, 다른 학교급·업무에 맞춘 변형, 사용 후기 모두 환영합니다. [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.

## 출처와 라이선스

- 일부 스킬의 아이디어는 온세이프티 「Safety Agent Prompt Book」의 21·27·28번 프롬프트를 학교 업무용으로 다시 쓴 것입니다(각 SKILL.md에 표기).
- `youtube-channel-flow/references/`는 우주보스님의 「릴스 훅 200개」 분류와 「유튜브 업로드 필수 세팅」 영상들을 참고해 원리와 학교·교사 채널용 예시를 새로 썼습니다(각 파일에 표기).
- `ai-image-prompt-studio` 2절은 Google의 Gemini 이미지 생성 프롬프트 안내를 요약한 것입니다.
- 이 저장소의 내용은 [MIT License](LICENSE)를 따릅니다.
