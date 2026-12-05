# 학교 업무용 Claude 스킬 모음 (school-ai-skills)

AI가 쓴 학교 문서를 **결재 전에 검증**하고, 회의 기록을 **조치 가능한 형태로 정리**하는 Claude 스킬 모음입니다.
코딩 없이 프롬프트(SKILL.md)만으로 동작하며, 현직 초등학교 교사가 실제 교무 업무에 쓰면서 다듬었습니다.

## 왜 만들었나

생성형 AI로 공문·계획서·보고서 초안을 빠르게 만들 수 있게 됐지만, 학교 문서는 **원자료에 없는 사실, 지어낸 규정 근거, 틀린 날짜**가 하나만 섞여도 문제가 됩니다.
이 저장소의 스킬은 "AI가 쓰고 → 다른 AI가 반대 입장에서 검증하고 → 근거를 추적하는" 흐름을 학교 상황에 맞게 정리한 것입니다.

## 수록 스킬

| 스킬 | 하는 일 | 이럴 때 |
|---|---|---|
| [school-draft-challenge](skills/school-draft-challenge/SKILL.md) | 초안을 "승인 거부" 입장에서 문장 단위로 원자료와 대조 | 결재 올리기 전 검토 |
| [school-evidence-trace](skills/school-evidence-trace/SKILL.md) | 핵심 주장마다 출처 파일·위치·원문 문장을 붙인 근거 추적표 작성 | 감사·결재 대비 근거 정리 |
| [school-minutes-actions](skills/school-minutes-actions/SKILL.md) | 회의 녹취·메모를 결정사항 조치대장·미결사항·다음 안건으로 정리 | 교무회의·부장회의 후 |

### 권장 흐름

```
회의 → school-minutes-actions → (AI로 문서 초안 작성)
     → school-draft-challenge (새 대화에서) → school-evidence-trace → 결재
```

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

## 기여하기

새 스킬 제안, 다른 학교급·업무에 맞춘 변형, 사용 후기 모두 환영합니다. [CONTRIBUTING.md](CONTRIBUTING.md)를 참고하세요.

## 출처와 라이선스

- 일부 스킬의 아이디어는 온세이프티 「Safety Agent Prompt Book」의 21·27·28번 프롬프트를 학교 업무용으로 다시 쓴 것입니다(각 SKILL.md에 표기).
- 이 저장소의 내용은 [MIT License](LICENSE)를 따릅니다.
