# 이 포크에 대해 (rlaeogus031128/snowlit)

[jaein4722/snowlit](https://github.com/jaein4722/snowlit) 0.3.1을 가져와서 개인용으로 고친 저장소입니다.
원본과 같은 AGPL-3.0-or-later를 따릅니다. 혼자 쓰는 건 상관없고, 남에게 배포하거나 서버로 열어 주면
고친 소스도 같이 공개해야 합니다.

## 원본에 없는 것

- **논문별 노트**: 리더 오른쪽 "노트·태그" 탭. Markdown으로 쓰고 미리보기, 입력이 멈추면 자동 저장.
  논문 폴더의 `notes.md`로 남아서 Snowlit 밖에서도 열 수 있고, PDF를 바꿔도 지워지지 않습니다.
  `[p.3]`처럼 쓰면 그 쪽으로 가는 링크가 됩니다.
- **하이라이트 5색과 단축키**: 본문을 긁고 `1`~`5`(위에서부터 분홍보라, 노랑, 초록, 하늘, 빨강). 짧은 단어도 긁은 자리에 칠해집니다.
  칠한 곳에 마우스를 올리면 테두리가 생기고, 누르면 색 바꾸기(`1`~`5`)·주석(`C`)·지우기(`R`)가 됩니다.
- **주석**: 본문을 긁고 `C`. 하이라이트와 따로 저장되고, 오른쪽 "주석" 탭에 모입니다. 예전에 하이라이트에 단 메모는 주석으로 옮겨집니다.
- **AI 하이라이트 기준**: 1 기존 연구의 문제, 2 그걸 풀려는 주장, 3 구현 방법, 4 결과(색도 1~4와 같음, 밑줄로 구분).
  하나씩 지울 수 있습니다. 5번 색은 AI가 쓰지 않습니다.
- **번역 나란히 보기**: "번역" 메뉴 → 나란히 보기. 왼쪽 원문, 오른쪽 번역이 함께 스크롤되고, 보고 있는 쪽부터 번역합니다.
  원문에 단 하이라이트와 주석은 번역문의 해당 문장에도 표시되고, 거기서 눌러 고치거나 지울 수 있습니다.
- **Markdown 내보내기**: 태그 + 노트 + 내 하이라이트(색, 쪽) + 내 주석을 파일 하나로.
- **태그**: 리더의 "노트·태그" 탭에서 달기(기존 태그 자동완성), 라이브러리 왼쪽 "태그" 목록으로 거르기,
  목록의 `#태그`를 눌러 거르기, 여러 편 골라서 한 번에 태그 달기/빼기. 대소문자만 다른 태그는 하나로 칩니다.
- **Ctrl/Cmd+클릭으로 새 탭**: 라이브러리 목록에서 논문을 새 탭으로 엽니다(원본은 체크). 체크는 체크박스나 Shift+클릭으로.
  탭이 없는 데스크톱 앱에서는 원본처럼 체크합니다.
- **같은 논문의 다른 PDF**: 이미 있는 논문의 수정본 등을 업로드하면 조용히 버리지 않고, 이름을 정해 별도 논문으로
  추가할지 묻습니다. 별도로 추가한 논문은 서지를 자동으로 찾지 않습니다.
- **MCP 도구** (`snowlit mcp`, 모두 읽기 전용):
  - `get_annotations(paper_id, as_markdown=false)`: 한 논문의 태그, 노트, 내가 단 하이라이트와 주석
  - `list_annotations(folder_id, tag, query, limit)`: 노트나 하이라이트가 있는 논문들을 한 번에
  - `list_tags()`: 태그와 논문 수
  - `search_papers`에 `tag` 인자 추가, 결과에 태그 포함
  - `paper_card`에 "Reader's notes"(태그, 노트, 내 하이라이트) 섹션 추가
- **HTTP API**: `GET /api/tags`, `GET /api/papers?tag=`, `GET|PUT /api/papers/{id}/note`,
  `GET /api/papers/{id}/reader-notes`, `GET /api/papers/{id}/notes.md`, `GET /api/reader-notes`,
  `POST /api/papers/batch`의 `add_tag` / `remove_tag`.
- **데스크톱 앱 업데이트 주소**를 이 저장소로 바꿨습니다. 원본 릴리스가 고친 앱을 덮어쓰지 않습니다.
  (이 저장소에 릴리스가 없으면 업데이트 확인은 조용히 실패하고 끝납니다.)

## 설치 (Python 패키지, 가장 간단)

```bash
git clone https://github.com/rlaeogus031128/snowlit.git
cd snowlit
uv tool install --force -e "./backend[mcp]"   # 고친 코드가 바로 반영되는 설치
snowlit                                       # 브라우저에서 열림 (기본 http://localhost:8765)
```

- 원본 데스크톱 앱과 설정 폴더·라이브러리 폴더를 같이 씁니다. 원본 앱이 켜져 있으면 그 서버가 8765 포트를
  쓰고 있으니, 원본 앱을 끄고 `snowlit`을 실행하세요.
- 화면(`frontend/src`)을 고쳤다면 `cd frontend && npm install && npm run build`로 다시 빌드하세요.

## MCP 연결 (Claude Code 예시)

```bash
claude mcp add snowlit -- "$(which snowlit)" mcp     # Snowlit이 켜져 있어야 함
```

Windows PowerShell에서는 `$(which snowlit)` 대신 `(Get-Command snowlit).Source`.
"이 논문에 내가 단 하이라이트랑 노트 보여줘", "#polyp 태그 논문들 메모 정리해줘"처럼 부르면 됩니다.

## 데스크톱 앱으로 쓰고 싶다면

Rust, Node, Python이 필요합니다: `cd desktop && npm install && npm run sidecar && npm run build`.
직접 빌드한 앱은 서명되지 않았습니다. 자동 업데이트까지 쓰려면 `tauri signer generate`로 키를 만들고
`desktop/src-tauri/tauri.conf.json`의 `pubkey`를 내 키로 바꾼 뒤, 이 저장소에 `latest.json`이 든 릴리스를 올려야 합니다.

## 원본 업데이트 받아오기

```bash
git remote add upstream https://github.com/jaein4722/snowlit.git   # 한 번만
git fetch upstream && git merge upstream/main
cd frontend && npm run build    # 충돌을 풀었다면 화면을 다시 빌드
```

원본이 노트·태그를 따로 만들면(로드맵 17, 18번) 충돌이 날 수 있습니다. 그때는 원본 쪽을 기준으로 맞추는 게 편합니다.
