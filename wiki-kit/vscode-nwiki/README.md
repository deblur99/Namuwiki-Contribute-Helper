# nwiki (VS Code / Cursor)

`.nwiki` 언어 지원 확장 — 자동완성, 스니펫, 문법 진단, Quick Fix, 정렬, 저장 시 빌드.

## 로컬 설치

Extension Development Host(F5) 없이 Cursor/VS Code에 직접 심볼릭 링크로 설치한다.

```bash
cd wiki-kit/vscode-nwiki
npm install
npm run install:local
```

이후 **Developer: Reload Window** (`Cmd+Shift+P`).  
Output 채널 `nwiki`에 `nwiki extension activated`가 보이면 로드된 것.

| 명령 | 설명 |
|------|------|
| `npm run install:local` | 컴파일 후 `~/.cursor/extensions/<publisher>.nwiki-<ver>`에 링크 |
| `npm run uninstall:local` | 로컬 링크 제거 |
| `npm run watch` | 소스 변경 시 재컴파일 — 반영은 Reload Window |

코드 수정 후: `npm run compile`(또는 watch) → Reload Window.

## 기능

| 기능 | 설명 |
|------|------|
| 자동완성 | 태그·속성·`Box`/`Folding`/`Heading`/`Badge`·`category`/`include`/`includeFrame`/`import` · `import("….json")` 키 (`${ns.`) |
| `.` 멤버 완성 | `includeFrame(.` → CommonFrame, `Type.` → init/정적, 값.` → 인스턴스, `attr=` → 기대 enum |
| `///` 문서 · 호버 | `///` 마크다운 문서 주석 → 식별자 호버/자동완성 툴팁. Enter 시 같은 열에 `/// ` 연속 |
| 스니펫 | `tbl`, `tr`, `tc`, `tx`, `lk`, `img`, `cmt`, `cat`, `imp` … |
| 스타터 | `nwframe` / `nwprofile` / `nwpage` 약어, 또는 명령 팔레트 Insert * Template (문서명=`nwiki.json`/`document`) |
| Emmet | `nwiki`에서 제외 (HTML 오제안 방지). 스타터는 스니펫·명령으로 제공 |
| Go to Definition | `import Name from "path"` — Name·경로에 Cmd/Ctrl+클릭 → 해당 `.json`/`.nwiki` 파일 |
| import 경로 완성 | `from "` / `/` 입력 시 상대 경로·`.json`/`.nwiki`/폴더 자동완성 |
| import 바인딩 완성 | `import Desig` → `DesignSystem` 선택 시 `from "…"`까지 넣고 다음 줄에 커서 |
| 진단 | 빨간 밑줄 + hover (파서·오타·알 수 없는 태그·JSON/nwiki import 실패) |
| Quick Fix | `Ctrl+.` / `Cmd+.` — 오타·태그 제안, 누락 `.json`(빈 `{}` 생성)·`.nwiki`(New Component) |
| 정렬 | 저장 시(기본), `Ctrl+Alt+L` / `Cmd+Option+L`, 선택적 개행 시 |
| 빌드 | 확장 내장 `runtime/` 엔진으로 빌드 (문서 폴더만 열어도 OK). `nwiki.json` 있으면 `{프로젝트}/outputs/<stem>.md` |
| 프리뷰 | 빌드 후 근사 HTML Webview — 라이트/다크, 뷰포트 프리셋, 배율(Cmd/Ctrl+휠·+/-) |
| 태그 닫기 | `/` → `/>` (속성 있는 태그는 `<Tag \| />` 슬롯, ↑↓면 여백 취소) · `>` → `></Tag>`, Enter 시 줄바꿈 확장 |
| 태그 여러 줄 | 커서 `<Tag …>` 안 + `Ctrl+M` — 속성 여러 줄 ↔ 한 줄 토글 (Xcode Format to Multiple Lines) |
| 주석 | `<template>` 안 `<!-- … -->` / 밖 한 줄 `//`·여러 줄 `/* */` (저장 시 포맷이 맞춤). 문서 `///` 유지·엔진 제거. Cmd+/ 기본은 밖 스타일(`//`) |
| 감싸기·각주 | 선택(없으면 현재 줄) → 바깥 링크 `⌘⌥K` / `Ctrl+Alt+K`, Box `⌘⌥B` / `Ctrl+Alt+B`. 커서에 `<Comment text>` 삽입 `⌘⌥/` / `Ctrl+Alt+/`. macOS `⌥` = Option (`alt`) |

## 설정

- `nwiki.formatOnSave` (기본 true)
- `nwiki.formatOnNewline` (기본 false)
- `nwiki.buildOnSave` (기본 true)
- `nwiki.openOutputAfterBuild` (기본 true)
- `nwiki.previewAfterBuild` (기본 true)
- `nwiki.pythonPath` (기본 `python3`)

## 명령 팔레트

- `nwiki: New Document` — 문서 폴더 스캐폴드 (`index.nwiki`, `data/design-system.json`, …)
- `nwiki: New Component` — `components/<Name>.nwiki` 골격 생성 (`props` + `<template>`)
- `nwiki: Create Missing JSON` — 경로에 빈 `{}` JSON 생성 후 열기 (Quick Fix에서도 호출)
- `nwiki: Insert Frame Template` / `Insert ProfileTable Template` / `Insert Article Template` — 현재 문서명로 삽입
- `nwiki: Open Spec Guide` — `wiki-kit/docs/SPEC.nwiki` 열기
- `nwiki: Build File`
- `nwiki: Open Build Output`
- `nwiki: Preview Build Output`
- `nwiki: Format Document`
- `nwiki: Format Tag to Multiple Lines` (`Ctrl+M`)
- `nwiki: Wrap with External Link` (`Cmd+Option+K` / `Ctrl+Alt+K`)
- `nwiki: Wrap with Box` (`Cmd+Option+B` / `Ctrl+Alt+B`)
- `nwiki: Insert Comment Footnote` (`Cmd+Option+/` / `Ctrl+Alt+/`)

문서명 추론 순서: `nwiki.json` → `document()`/`frame()` → 폴더명 → 입력 폴백.

빌드 툴체인은 `npm run compile` 때 `runtime/`으로 동기화된다. 워크스페이스에 wiki-kit이 없어도 문서 폴더만으로 빌드·프리뷰가 된다.
